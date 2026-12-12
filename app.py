"""Artist recommender UI.  Start with:  streamlit run app.py"""
from __future__ import annotations

import json
import os
from pathlib import Path
from urllib.parse import quote_plus

import numpy as np
import streamlit as st

from src import atlas as atlas_mod
from src import features as F
from src.catalogue import DATA, load
from src.explain import Explainer
from src.share import render as render_share
from src.theme import LABEL_COLORS, MAP_COLORS, PALETTES, banner, css

st.set_page_config(page_title="Artist recommender", page_icon="🎧", layout="wide")
ss = st.session_state
PROFILE = DATA / "profile.json"


def setting(name: str, default: str = "") -> str:
    """A setting from Streamlit secrets (hosted) or the environment / .env file (local)."""
    try:
        if name in st.secrets:
            return str(st.secrets[name])
    except Exception:                       # no secrets file: normal when running locally
        pass
    from dotenv import load_dotenv
    load_dotenv()
    return os.getenv(name, default)


# Locally, likes and the chosen look are saved to data/profile.json. On a shared, hosted
# app set SAVE_PICKS = "false": each visitor's picks then stay in their own browser session.
SAVE_PICKS = setting("SAVE_PICKS", "true").strip().lower() not in ("false", "0", "no")
THEMES = ["Vaporwave", "Terminal", "Plain"]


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
def get_atlas(path: str, mtime: float):
    f = map_file(path)
    try:
        data = json.loads(f.read_text())
    except (OSError, ValueError):
        return None
    if data.get("version") != atlas_mod.VERSION:
        return None
    return atlas_mod.Atlas(get_catalogue(path)[0], data)


def saved_theme() -> str:
    if not SAVE_PICKS:
        return ss.get("theme_choice", "Vaporwave")
    try:
        t = json.loads(PROFILE.read_text()).get("_settings", {}).get("theme")
    except (OSError, ValueError):
        t = None
    return t if t in THEMES else "Vaporwave"


dbs = sorted(DATA.glob("*.sqlite"), key=lambda p: (p.name != "artists.sqlite", p.name))
if not dbs:
    st.title("🎧 Artist recommender")
    st.warning("No artist catalogue found yet. In the terminal, run either\n\n"
               "`python scripts/build.py demo` (instant test data)\n\n"
               "or follow the README to build the real one.")
    st.stop()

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

mf = map_file(DB)
atlas = get_atlas(DB, mf.stat().st_mtime if mf.exists() else 0.0)
if atlas is None:
    with st.spinner("Laying out the taste map. This happens once and takes up to a minute..."):
        mf.write_text(json.dumps(atlas_mod.build(cat)))
    st.rerun()


# ================================================================== saved picks
def read_profiles() -> dict:
    if not SAVE_PICKS:
        return {}
    try:
        return json.loads(PROFILE.read_text())
    except (OSError, ValueError):
        return {}


def save_picks() -> None:
    ss.theme_choice = theme
    if not SAVE_PICKS:
        return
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
    ss.view = {"level": "territory"} if ss.likes else {"level": "world"}
    ss.selected = None
    ss.last_pick = None


# ================================================================== actions ==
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
    seeds = F.surprise_seeds(cat, np.random.default_rng())
    ss.likes = [cat.labels[i] for i in seeds]
    ss.dislikes = []
    ss.view = {"level": "territory"}
    ss.selected = seeds[0]


def clear() -> None:
    ss.likes, ss.dislikes = [], []
    ss.view, ss.selected = {"level": "world"}, None


def select(i: int, zoom: str = "near") -> None:
    """Open an artist in the side panel and move the map to them."""
    ss.selected = i
    if zoom == "near":
        ss.view = {"level": "near", "center": atlas.pos([i])[0].round(3).tolist(),
                   "area": atlas.area_of(i), "name": cat.names[i]}
    elif zoom == "area":
        ss.view = {"level": "area", "area": atlas.area_of(i)}


def on_search() -> None:
    label = ss.get("search")
    if label in by_label:
        select(by_label[label])
    ss.search = None


def zoom_out() -> None:
    v = ss.view
    ss.view = {"level": "area", "area": v["area"]} if v.get("level") == "near" else {"level": "world"}


def go(level: str) -> None:
    ss.view = {"level": level}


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
        c1, c2, c3, c4 = st.columns([3, 1, 1, 1])
        c1.link_button("▶ YouTube", youtube_url(i))
        c2.button("👍", key=f"{key}_up_{i}", help="Add to likes", on_click=add, args=("likes", cat.labels[i]))
        c3.button("👎", key=f"{key}_down_{i}", help="Add to dislikes",
                  on_click=add, args=("dislikes", cat.labels[i]))
        c4.button("🗺", key=f"{key}_map_{i}", help="Show on the map", on_click=select, args=(i,))


def export_text(items: list[int], liked: list[int], title: str) -> str:
    lines = [f"# {title}", ""]
    for n, i in enumerate(items, 1):
        lines.append(f"{n}. [{cat.names[i]}]({youtube_url(i)}): {F.describe(cat, i)}. "
                     f"{F.reason(cat, i, liked) if liked else ''}")
    return "\n".join(lines) + "\n"


def start_screen() -> None:
    st.markdown("#### Not sure where to start?")
    st.button("🎲 Surprise me", key="surprise_start", on_click=surprise,
              help="Picks a random popular artist and two close relatives")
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
                      help="0 is the tested default balance. Left favours well-known artists, "
                           "right favours lesser-known ones.")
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
    st.caption("Your likes, dislikes and look are saved automatically on this computer." if SAVE_PICKS
               else "Your picks are kept for this browser session only.")
    st.caption("Data: listening histories from [MLHD+](https://wiki.musicbrainz.org/MLHD%2B), artist data and "
               "tags from [MusicBrainz](https://musicbrainz.org) via [ListenBrainz](https://listenbrainz.org) "
               "(tags CC BY-NC-SA 3.0). Not affiliated with MetaBrainz.")


# ================================================================== header ===
head_html = banner(theme, cat.size, bool(cat.meta.get("demo")))
if head_html:
    st.markdown(head_html, unsafe_allow_html=True)
else:
    st.title("🎧 Artist recommender")

s1, s2 = st.columns([6, 1], vertical_alignment="bottom")
s1.selectbox("Search any artist", options, index=None, key="search", on_change=on_search,
             placeholder="🔍 Search any artist… e.g. " + (cat.names[int(np.argmax(cat.popularity))]),
             label_visibility="collapsed")
s2.button("🎲 Surprise me", key="surprise_top", on_click=surprise)
c1, c2, c3 = st.columns([3, 3, 1], vertical_alignment="bottom")
c1.multiselect("You like", options, key="likes", placeholder="Add artists you like")
c2.multiselect("You dislike (optional)", options, key="dislikes", placeholder="Add artists you don't")
c3.button("Clear", on_click=clear)

liked = [by_label[l] for l in ss.likes if l in by_label]
disliked = [by_label[l] for l in ss.dislikes if l in by_label]
save_picks()
if ss.view.get("level") == "territory" and not liked:
    ss.view = {"level": "world"}

near_you = (F.discover(cat, liked, disliked, mode="Safe bets", n=10, penalty=penalty, niche=niche,
                       variety=variety, more=[], less=[], allowed=np.ones(cat.size, bool)) if liked else [])

tab_map, tab_recs, tab_journey, tab_share = st.tabs(
    ["🗺 Map", "🔎 Recommendations", "🧭 Journey", "📤 Share your taste"])


# ================================================================== map ======
def draw_map() -> int | None:
    """Draw the taste map for the current view; returns a clicked artist, if any."""
    import altair as alt
    import pandas as pd

    view = ss.view
    dx, dy = atlas.domain(view, liked)
    c_other, c_label, c_rec, c_like = MAP_COLORS[theme]
    c_sel = PALETTES.get(theme, {}).get("text", "#ffffff")
    sel = [ss.selected] if ss.selected is not None else []

    kind = {int(i): "other" for i in atlas.idx}
    for group, name in ((near_you, "rec"), (liked, "like"), (sel, "selected")):
        for i in group:
            kind[i] = name
    order = {"other": 0, "rec": 1, "like": 2, "selected": 3}
    items = sorted(kind, key=lambda i: order[kind[i]])
    xy = atlas.pos(items)
    df = pd.DataFrame({"x": xy[:, 0], "y": xy[:, 1], "i": items, "artist": [cat.names[i] for i in items],
                       "kind": [kind[i] for i in items]})

    X = alt.X("x:Q", scale=alt.Scale(domain=dx), axis=None)
    Y = alt.Y("y:Q", scale=alt.Scale(domain=dy), axis=None)
    kinds = ["other", "rec", "like", "selected"]
    pick = alt.selection_point(name="pick", fields=["i"], on="click")
    layers = []
    if liked:                                                        # the territory: soft glow under likes
        t = df[df["kind"].isin(["like"]) | df["i"].isin(liked)]
        layers.append(alt.Chart(t).mark_circle(size=5200, opacity=0.10, color=c_like, clip=True).encode(x=X, y=Y))
        layers.append(alt.Chart(t).mark_circle(size=1800, opacity=0.12, color=c_like, clip=True).encode(x=X, y=Y))
    layers.append(alt.Chart(df).mark_circle(clip=True, stroke="#ffffff", strokeWidth=0.4).encode(
        x=X, y=Y,
        color=alt.Color("kind:N", scale=alt.Scale(domain=kinds, range=[c_other, c_rec, c_like, c_sel]), legend=None),
        size=alt.Size("kind:N", scale=alt.Scale(domain=kinds, range=[22, 110, 160, 300]), legend=None),
        opacity=alt.Opacity("kind:N", scale=alt.Scale(domain=kinds, range=[0.35, 0.95, 1.0, 1.0]), legend=None),
        tooltip=[alt.Tooltip("artist:N", title="Artist")],
    ).add_params(pick, alt.selection_interval(bind="scales", name="pan")))
    labels = atlas.labels(view, dx, dy, likes=liked, recs=near_you, selected=sel)
    lc = LABEL_COLORS[theme]
    styles = {"area": (15, "bold", "normal"), "sub": (13, "normal", "italic"), "artist": (11, "normal", "normal"),
              "rec": (12, "normal", "normal"), "like": (12, "bold", "normal"), "sel": (13, "bold", "normal")}
    for k, (size, weight, style) in styles.items():
        lab = pd.DataFrame([l for l in labels if l["kind"] == k])
        if not len(lab):
            continue
        for halo in (True, False):                                   # dark outline first, then the text
            mark = alt.Chart(lab).mark_text(fontSize=size, fontWeight=weight, fontStyle=style, clip=True,
                                            color=lc["halo"] if halo else lc[k],
                                            stroke=lc["halo"] if halo else None, strokeWidth=4 if halo else 0,
                                            strokeJoin="round", opacity=0.9 if halo else 1)
            layers.append(mark.encode(x=X, y=Y, text="text:N"))
    chart = alt.layer(*layers).properties(height=560).configure_view(strokeWidth=0)

    key = "map_" + json.dumps(view, sort_keys=True)                  # new view -> fresh click state
    event = st.altair_chart(chart, on_select="rerun", selection_mode=["pick"], key=key)
    try:
        picked = event["selection"]["pick"]
        return int(picked[0]["i"]) if picked else None
    except (KeyError, IndexError, TypeError, ValueError):
        return None


with tab_map:
    left, right = st.columns([2, 1])
    with left:
        b0, b1, b2, b3 = st.columns([4, 1.3, 1.6, 1.2], vertical_alignment="center")
        b0.caption(atlas.breadcrumb(ss.view))
        b1.button("Zoom out", on_click=zoom_out, disabled=ss.view.get("level") == "world")
        b2.button("My territory", on_click=go, args=("territory",), disabled=not liked)
        b3.button("World", on_click=go, args=("world",))
        clicked = draw_map()
        if clicked is not None and clicked != ss.last_pick:
            ss.last_pick = clicked
            select(clicked, "area" if ss.view.get("level") == "world" else "near")
            st.rerun()
        like_word, rec_word = {"Vaporwave": ("mint", "pink"), "Terminal": ("white", "light green")}.get(
            theme, ("green", "orange"))
        st.caption(f"Click any dot to open it. Your likes are {like_word} with your territory glowing around "
                   f"them; {rec_word} dots are unexplored artists next to you. Drag to pan, scroll to zoom.")
    with right:
        i = ss.selected
        with st.container(border=True):
            if i is None:
                st.caption("Search for an artist or click a dot on the map to see them here.")
            else:
                st.caption("Selected on the map")
                st.markdown(f"### {cat.names[i]}")
                st.caption(f"{F.describe(cat, i)} · {fmt_listeners(i)}")
                if cat.tags[i]:
                    st.markdown("  ".join(f"`{t}`" for t in cat.tags[i][:5]))
                if liked and i not in liked:
                    st.caption(F.reason(cat, i, liked))
                p1, p2, p3 = st.columns([2, 1, 1])
                p1.link_button("▶ YouTube", youtube_url(i))
                p2.button("👍", key="panel_up", help="Add to likes", on_click=add, args=("likes", cat.labels[i]))
                p3.button("👎", key="panel_down", help="Add to dislikes",
                          on_click=add, args=("dislikes", cat.labels[i]))
                sims = cat.M @ cat.M[i]
                sims[i] = -1
                st.caption("Sounds like")
                for j in [int(k) for k in np.argsort(-sims)[:3]]:
                    st.button(f"◎ {cat.names[j]}", key=f"sim_{j}", type="tertiary", on_click=select, args=(j,))
        if liked:
            st.markdown("#### Unexplored next to you")
            for j in near_you[:6]:
                r1, r2 = st.columns([4, 1], vertical_alignment="center")
                r1.markdown(f"**{cat.names[j]}**  \n" + (" · ".join(cat.tags[j][:2]) if cat.tags[j] else ""))
                r2.button("🗺", key=f"near_{j}", help="Show on the map", on_click=select, args=(j,))
        else:
            st.markdown("#### Start your territory")
            st.caption("Add a few artists you like above, or let the app pick a starting point.")
            st.button("🎲 Surprise me", key="surprise_panel", on_click=surprise)


# ================================================================== recommendations
with tab_recs:
    if not liked:
        start_screen()
    else:
        mode = st.radio("Mode", list(F.MODES), horizontal=True, captions=list(F.MODES.values()),
                        label_visibility="collapsed")
        g1, g2 = st.columns(2)
        more = g1.multiselect("More of", tag_vocab, placeholder="e.g. acoustic, female vocalists")
        less = g2.multiselect("Less of", tag_vocab, placeholder="e.g. electronic")
        with st.expander("Filters: country, decade, solo or band"):
            f1, f2, f3 = st.columns([2, 2, 2])
            areas = f1.multiselect("Country or area", area_list)
            decades = f2.multiselect("Started in the", decade_list, format_func=lambda d: f"{d}s")
            kind_f = f3.radio("Artist type", ["Any", "Solo artists", "Bands and groups"], horizontal=True)
        allowed = F.filter_mask(cat, areas, decades, kind_f)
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
                artist_card(i, "rec", F.reason(cat, i, liked), number=n)
                st.divider()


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


# ================================================================== share ====
with tab_share:
    card = F.identity(cat, liked, explainer.idf)
    if not card:
        st.info("Like at least two artists to create your taste profile.")
    else:
        left, right = st.columns([3, 2])
        with left:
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
                    m4.metric("Solo artists", f"{card['solo_share'] * 100:.0f}%",
                              help="Share of solo artists vs groups.")
                if card["places"]:
                    st.caption("Mostly from " + ", ".join(card["places"]))
            st.markdown("#### Share it")
            st.caption("Creates an image of your taste territory: your title, scores, tags, top artists and "
                       "where you sit on the map, with a link back to this app.")
            url = st.text_input("Link shown on the image", value=setting("APP_URL"),
                                placeholder="e.g. github.com/your-name/artist-recommender",
                                help="Set APP_URL in .env (or in the hosted app's secrets) to make this the default.")
            signature = (tuple(liked), theme, url)
            if st.button("🖼 Create my image" if ss.get("share_sig") != signature else "🔄 Refresh image",
                         type="primary"):
                with st.spinner("Drawing your taste territory..."):
                    top = sorted(liked, key=lambda k: -cat.popularity[k])
                    labels = [(a["name"], float(np.median(atlas.xy[atlas.area == n][:, 0])),
                               float(np.median(atlas.xy[atlas.area == n][:, 1]))) for n, a in enumerate(atlas.areas)]
                    ss.share_png = render_share(
                        title=card["title"],
                        scores=[("Mainstream", f"{card['mainstream']:.0f}"), ("Eclectic", f"{card['eclectic']:.0f}"),
                                ("Era", card["era"] or "–")],
                        tags=card["tags"], top_artists=[cat.names[k] for k in top],
                        map_xy=atlas.xy, liked_xy=atlas.pos(liked), area_labels=labels, look=theme,
                        url=url or None)
                    ss.share_sig = signature
        with right:
            if ss.get("share_png"):
                st.image(ss.share_png, caption="Your taste territory")
                st.download_button("⬇ Download image", ss.share_png, file_name="my-taste-territory.png",
                                   mime="image/png")
                if ss.get("share_sig") != signature:
                    st.caption("Your likes or look changed since this image was made. Refresh it to update.")
            else:
                st.caption("Your image will appear here.")
