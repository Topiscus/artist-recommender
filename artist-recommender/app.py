"""Artist recommender UI.  Start with:  streamlit run app.py"""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import quote_plus

import numpy as np
import streamlit as st

from src import features as F
from src.catalogue import DATA, load
from src.explain import Explainer
from src.theme import MAP_COLORS, banner, css

st.set_page_config(page_title="Artist recommender", page_icon="🎧", layout="wide")
ss = st.session_state
PROFILE = DATA / "profile.json"


# ================================================================== data ====
@st.cache_resource(show_spinner="Loading artists...")
def get_catalogue(path: str):
    cat = load(path)
    order = sorted(range(cat.size), key=lambda i: -cat.popularity[i])        # popular first in pickers
    return (cat, Explainer(cat.tags, cat.names, cat.M), [cat.labels[i] for i in order],
            {l: i for i, l in enumerate(cat.labels)}, F.common_tags(cat), F.areas_by_count(cat),
            F.decades_present(cat))


@st.cache_resource(show_spinner=False)
def get_starting_points(path: str):
    return F.starting_points(get_catalogue(path)[0])


def map_file(path: str) -> Path:
    return Path(path).with_suffix(".map.json")


@st.cache_resource(show_spinner=False)
def get_map(path: str, version: float):
    f = map_file(path)
    return json.loads(f.read_text()) if f.exists() else None


dbs = sorted(DATA.glob("*.sqlite"), key=lambda p: (p.name != "artists.sqlite", p.name))
if not dbs:
    st.title("🎧 Artist recommender")
    st.warning("No artist catalogue found yet. In the terminal, run either\n\n"
               "`python scripts/build.py demo` (instant test data)\n\n"
               "or follow the README to build the real one.")
    st.stop()

THEMES = ["Vaporwave", "Terminal", "Plain"]


def saved_theme() -> str:
    try:
        t = json.loads(PROFILE.read_text()).get("_settings", {}).get("theme")
    except (OSError, ValueError):
        t = None
    return t if t in THEMES else "Vaporwave"


with st.sidebar:
    theme = st.radio("Look", THEMES, index=THEMES.index(saved_theme()), horizontal=True)
    db = st.selectbox("Catalogue", dbs, format_func=lambda p: p.name)
DB = str(db)
if css(theme):
    st.markdown(css(theme), unsafe_allow_html=True)
cat, explainer, options, by_label, tag_vocab, area_list, decade_list = get_catalogue(DB)
if cat.size == 0:
    st.title("🎧 Artist recommender")
    st.warning("The artists in this catalogue have no names yet. In the terminal, run\n\n"
               "`python scripts/build.py enrich`\n\nthen restart the app.")
    st.stop()


# ================================================================== saved picks
def read_profiles() -> dict:
    try:
        return json.loads(PROFILE.read_text())
    except (OSError, ValueError):
        return {}


def save_picks() -> None:
    profiles = read_profiles()
    profiles[Path(DB).name] = {k: [cat.mbids[by_label[l]] for l in ss[k] if l in by_label]
                               for k in ("likes", "dislikes")}
    profiles["_settings"] = {"theme": theme}
    try:
        PROFILE.write_text(json.dumps(profiles, indent=1))
    except OSError:
        pass


if ss.get("db") != DB:                                   # first run, or catalogue switched
    saved = read_profiles().get(Path(DB).name, {})
    idx = {m: i for i, m in enumerate(cat.mbids)}
    ss.db = DB
    ss.likes = [cat.labels[idx[m]] for m in saved.get("likes", []) if m in idx]
    ss.dislikes = [cat.labels[idx[m]] for m in saved.get("dislikes", []) if m in idx]


def add(key: str, label: str) -> None:
    other = "dislikes" if key == "likes" else "likes"
    if label not in ss[key]:
        ss[key] = ss[key] + [label]
    if label in ss[other]:
        ss[other] = [x for x in ss[other] if x != label]


def add_many(labels: list[str]) -> None:
    for l in labels:
        add("likes", l)


def surprise() -> None:
    rng = np.random.default_rng()
    ss.likes = [cat.labels[i] for i in F.surprise_seeds(cat, rng)]
    ss.dislikes = []


def clear() -> None:
    ss.likes, ss.dislikes = [], []


def import_listenbrainz() -> None:
    from src.sources import listenbrainz
    user = ss.get("lb_user", "").strip()
    if not user:
        return
    try:
        top = listenbrainz.user_top_artists(user, 50)
    except Exception as e:
        ss.import_msg = f"Import failed: {e}"
        return
    by_mbid = {m: i for i, m in enumerate(cat.mbids)}
    by_name = {}
    for i, n in enumerate(cat.names):
        by_name.setdefault(n.lower(), i)
    found = 0
    for name, mbid in top:
        i = by_mbid.get(mbid) if mbid else None
        i = by_name.get(name.lower()) if i is None else i
        if i is not None:
            add("likes", cat.labels[i])
            found += 1
    ss.import_msg = (f"Imported {found} of your top {len(top)} artists." if top
                     else "No statistics found for that user yet.")


# ================================================================== helpers ==
def fmt_listeners(i: int) -> str:
    n = int(cat.popularity[i])
    s = f"{n / 1e6:.1f}M" if n >= 1e6 else f"{n / 1e3:.0f}K" if n >= 1e3 else str(n)
    return f"{s} listeners"


def youtube_url(i: int) -> str:
    return cat.youtube[i] or f"https://www.youtube.com/results?search_query={quote_plus(cat.names[i])}"


def artist_card(i: int, key: str, note: str | None = None, number: int | None = None) -> None:
    left, right = st.columns([5, 2], vertical_alignment="center")
    with left:
        head = f"{number}. " if number else ""
        st.markdown(f"{head}**{cat.labels[i]}** · {F.describe(cat, i)} · {fmt_listeners(i)}")
        if cat.tags[i]:
            st.caption(" · ".join(cat.tags[i][:5]))
        if note:
            st.caption(note)
    with right:
        c1, c2, c3 = st.columns([3, 1, 1])
        c1.link_button("▶ YouTube", youtube_url(i))
        c2.button("👍", key=f"{key}_up_{i}", help="Add to likes", on_click=add, args=("likes", cat.labels[i]))
        c3.button("👎", key=f"{key}_down_{i}", help="Add to dislikes",
                  on_click=add, args=("dislikes", cat.labels[i]))


def export_text(items: list[int], liked: list[int], title: str) -> str:
    lines = [f"# {title}", ""]
    for n, i in enumerate(items, 1):
        lines.append(f"{n}. [{cat.names[i]}]({youtube_url(i)}): {F.describe(cat, i)}. "
                     f"{F.reason(cat, i, liked) if liked else ''}")
    return "\n".join(lines) + "\n"


def start_screen() -> None:
    st.markdown("#### Not sure where to start?")
    st.button("🎲 Surprise me", on_click=surprise, help="Picks a random popular artist and two close relatives")
    st.caption("Or pick a few well-known artists from these corners of the catalogue:")
    groups = get_starting_points(DB)
    for row in range(0, len(groups), 3):
        cols = st.columns(3)
        for col, (name, members) in zip(cols, groups[row:row + 3]):
            with col.container(border=True):
                st.markdown(f"**{name}**")
                for i in members:
                    st.button(f"＋ {cat.names[i]}", key=f"start_{i}", on_click=add, args=("likes", cat.labels[i]))
                st.button("Add all four", key=f"startall_{name}_{members[0]}", type="tertiary",
                          on_click=add_many, args=([cat.labels[i] for i in members],))


# ================================================================== sidebar ==
with st.sidebar:
    st.caption(f"{cat.size:,} artists" + (" · synthetic demo data" if cat.meta.get("demo") else ""))
    st.subheader("Settings")
    niche = st.slider("Popular ↔ niche", -1.0, 1.0, 0.0, 0.1,
                      help="Left favours well-known artists, right favours lesser-known ones (Safe bets mode).")
    variety = st.slider("Similarity ↔ variety", 0.0, 0.6, 0.25, 0.05,
                        help="Higher values make the list more varied.")
    penalty = st.slider("Dislike strength", 0.0, 1.5, 0.5, 0.1,
                        help="How strongly to steer away from disliked artists.")
    n_recs = st.slider("Number of recommendations", 5, 50, 15, 5)
    with st.expander("Import from ListenBrainz"):
        st.text_input("ListenBrainz username", key="lb_user")
        st.button("Import my top artists", on_click=import_listenbrainz)
        if ss.get("import_msg"):
            st.caption(ss.import_msg)
    st.caption("Your likes and dislikes are saved automatically on this computer.")


# ================================================================== header ===
head_html = banner(theme, cat.size, bool(cat.meta.get("demo")))
if head_html:
    st.markdown(head_html, unsafe_allow_html=True)
else:
    st.title("🎧 Artist recommender")
st.caption("Tell it a few artists you love. It finds more, explains why, and links you to them on YouTube.")

c1, c2 = st.columns(2)
c1.multiselect("Artists you like", options, key="likes", placeholder="Type to search...")
c2.multiselect("Artists you dislike (optional)", options, key="dislikes", placeholder="Type to search...")
b1, b2, _ = st.columns([1, 1, 5])
b1.button("🎲 Surprise me", key="surprise_top", on_click=surprise)
b2.button("Clear", on_click=clear)

liked = [by_label[l] for l in ss.likes if l in by_label]
disliked = [by_label[l] for l in ss.dislikes if l in by_label]
save_picks()

tab_disc, tab_taste, tab_journey, tab_explore = st.tabs(
    ["🔎 Discover", "🪪 Your taste", "🧭 Journey", "🎤 Explore an artist"])

# ================================================================== discover =
with tab_disc:
    if not liked:
        start_screen()
    else:
        mode = st.radio("Mode", list(F.MODES), horizontal=True, captions=list(F.MODES.values()),
                        label_visibility="collapsed")
        s1, s2 = st.columns(2)
        more = s1.multiselect("More of", tag_vocab, placeholder="e.g. acoustic, female vocalists")
        less = s2.multiselect("Less of", tag_vocab, placeholder="e.g. electronic")
        with st.expander("Filters: country, decade, solo or band"):
            f1, f2, f3 = st.columns([2, 2, 2])
            areas = f1.multiselect("Country or area", area_list)
            decades = f2.multiselect("Started in the", decade_list, format_func=lambda d: f"{d}s")
            kind = f3.radio("Artist type", ["Any", "Solo artists", "Bands and groups"], horizontal=True)
        allowed = F.filter_mask(cat, areas, decades, kind)

        recs = F.discover(cat, liked, disliked, mode=mode, n=n_recs, penalty=penalty, niche=niche,
                          variety=variety, more=more, less=less, allowed=allowed)
        if not recs:
            st.info("Nothing matches these filters. Try removing a filter.")
        else:
            head, dl = st.columns([4, 1], vertical_alignment="bottom")
            head.subheader(f"{mode} for you")
            dl.download_button("⬇ Save list", export_text(recs, liked, f"{mode}: my recommendations"),
                               file_name="recommendations.md", mime="text/markdown")
            for n, i in enumerate(recs, 1):
                artist_card(i, "disc", F.reason(cat, i, liked), number=n)
                st.divider()

# ================================================================== taste ====
with tab_taste:
    card = F.identity(cat, liked, explainer.idf)
    if not card:
        st.info("Like at least two artists to see your taste profile.")
    else:
        with st.container(border=True):
            st.markdown("##### Your listening identity")
            st.markdown(f"## {card['title']}")
            if card["tags"]:
                st.markdown("  ".join(f"`{t}`" for t in card["tags"]))
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Mainstream", f"{card['mainstream']:.0f}/100",
                      help="How popular your artists are compared with the whole catalogue.")
            m2.metric("Eclectic", f"{card['eclectic']:.0f}/100",
                      help="How far apart your artists are in the taste space.")
            m3.metric("Favourite era", card["era"] or "–", help="Median start year of your artists.")
            if card["solo_share"] is not None:
                m4.metric("Solo artists", f"{card['solo_share'] * 100:.0f}%", help="Share of solo artists vs groups.")
            if card["places"]:
                st.caption("Mostly from " + ", ".join(card["places"]))

    st.markdown("#### Taste map")
    like_word, rec_word = {"Vaporwave": ("mint", "pink"), "Terminal": ("white", "light green")}.get(theme, ("green", "orange"))
    st.caption("Every dot is an artist; artists close together share listeners. "
               f"Your likes are {like_word}, your current recommendations {rec_word}.")
    mf = map_file(DB)
    tmap = get_map(DB, mf.stat().st_mtime if mf.exists() else 0.0)
    if tmap is None:
        if st.button("Draw the taste map (takes up to a minute, once)"):
            with st.spinner("Laying out the artists..."):
                mf.write_text(json.dumps(F.build_map(cat)))
            st.rerun()
    else:
        import altair as alt
        import pandas as pd

        idx = tmap["idx"]
        xy = np.array(tmap["xy"])
        base = pd.DataFrame({"x": xy[:, 0], "y": xy[:, 1], "artist": [cat.names[i] for i in idx]})
        c_other, c_label, c_rec, c_like = MAP_COLORS[theme]
        layers = [alt.Chart(base).mark_circle(size=18, opacity=0.3, color=c_other).encode(
            x=alt.X("x", axis=None), y=alt.Y("y", axis=None), tooltip=["artist"])]
        lab = pd.DataFrame([{"x": p[0], "y": p[1], "label": n} for n, p in tmap["clusters"] if n])
        if len(lab):
            layers.append(alt.Chart(lab).mark_text(fontWeight="bold", fontSize=13, color=c_label)
                          .encode(x="x", y="y", text="label"))
        recs_now = globals().get("recs") or []
        for items, color, size in ((recs_now, c_rec, 90), (liked, c_like, 140)):
            if items:
                p = F.place_on_map(cat, tmap, items)
                df = pd.DataFrame({"x": p[:, 0], "y": p[:, 1], "artist": [cat.names[i] for i in items]})
                layers.append(alt.Chart(df).mark_circle(size=size, color=color, opacity=0.95,
                                                        stroke="white", strokeWidth=1)
                              .encode(x="x", y="y", tooltip=["artist"]))
        st.altair_chart(alt.layer(*layers).properties(height=560).interactive())

# ================================================================== journey ==
with tab_journey:
    st.markdown("#### From one artist to another")
    st.caption("Finds a chain of artists that moves step by step from one sound to another.")
    j1, j2, j3 = st.columns([3, 3, 2])
    default_a = options.index(ss.likes[0]) if ss.likes else 0
    a_label = j1.selectbox("From", options, index=default_a, key="j_from")
    b_label = j2.selectbox("To", options, index=min(len(options) - 1, 25), key="j_to")
    steps = j3.slider("Stops on the way", 3, 10, 5)
    if a_label == b_label:
        st.info("Pick two different artists.")
    else:
        path = F.journey(cat, by_label[a_label], by_label[b_label], steps=steps)
        for n, i in enumerate(path):
            note = "Start" if n == 0 else "Destination" if n == len(path) - 1 else \
                f"Stop {n}: {float(cat.M[i] @ cat.M[path[n - 1]]) * 100:.0f}% similar to the previous artist"
            artist_card(i, f"jr{n}", note)
        st.download_button("⬇ Save this journey", export_text(path, [], f"Journey: {a_label} to {b_label}"),
                           file_name="journey.md", mime="text/markdown")

# ================================================================== explore ==
with tab_explore:
    default_e = options.index(ss.likes[-1]) if ss.likes else 0
    e_label = st.selectbox("Artist", options, index=default_e, key="explore")
    e = by_label[e_label]
    with st.container(border=True):
        st.markdown(f"## {cat.names[e]}")
        st.markdown(f"{F.describe(cat, e)} · {fmt_listeners(e)}")
        if cat.tags[e]:
            st.markdown("  ".join(f"`{t}`" for t in cat.tags[e]))
        a1, a2, a3, _ = st.columns([2, 2, 2, 4])
        a1.link_button("▶ YouTube", youtube_url(e))
        a2.button("👍 I like this", key="ex_like", on_click=add, args=("likes", e_label))
        a3.button("👎 Not for me", key="ex_dislike", on_click=add, args=("dislikes", e_label))
    sims = cat.M @ cat.M[e]
    sims[e] = -1
    near = [int(i) for i in np.argsort(-sims)[:40]]
    pct = F.popularity_percentile(cat)
    gems = [i for i in near if pct[i] < 40][:5]
    left, right = st.columns(2)
    with left:
        st.markdown("#### Sounds like")
        for i in near[:6]:
            artist_card(i, "exn", f"{sims[i] * 100:.0f}% similar")
    with right:
        st.markdown("#### Hidden gems nearby")
        if gems:
            for i in gems:
                artist_card(i, "exg", f"{sims[i] * 100:.0f}% similar, fewer listeners")
        else:
            st.caption("No lesser-known neighbours for this artist.")
