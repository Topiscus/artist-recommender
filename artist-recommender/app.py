"""Artist recommender UI.  Start with:  streamlit run app.py"""
from __future__ import annotations

from pathlib import Path
from urllib.parse import quote_plus

import streamlit as st

from src.catalogue import DATA, load
from src.explain import Explainer
from src.recommend import mmr_select, popularity_adjust, score_catalogue

st.set_page_config(page_title="Artist recommender", page_icon="🎧", layout="wide")
ss = st.session_state


# ------------------------------------------------------------------ data ----
@st.cache_resource(show_spinner="Loading artists...")
def get_catalogue(path: str):
    cat = load(path)
    order = sorted(range(cat.size), key=lambda i: -cat.popularity[i])   # popular first in pickers
    return cat, Explainer(cat.tags, cat.names, cat.M), [cat.labels[i] for i in order], \
        {l: i for i, l in enumerate(cat.labels)}


dbs = sorted(DATA.glob("*.sqlite"), key=lambda p: (p.name != "artists.sqlite", p.name))
if not dbs:
    st.title("🎧 Artist recommender")
    st.warning("No artist catalogue found yet. In the terminal, run either\n\n"
               "`python scripts/build.py demo` (instant test data)\n\n"
               "or follow the README to build the real one.")
    st.stop()

with st.sidebar:
    db = st.selectbox("Catalogue", dbs, format_func=lambda p: p.name)
cat, explainer, options, by_label = get_catalogue(str(db))
if cat.size == 0:
    st.title("🎧 Artist recommender")
    st.warning("The artists in this catalogue have no names yet. In the terminal, run\n\n"
               "`python scripts/build.py enrich`\n\nthen restart the app.")
    st.stop()

if ss.get("db") != str(db):                      # new catalogue -> clear picks
    ss.db, ss.likes, ss.dislikes = str(db), [], []
ss.setdefault("likes", [])
ss.setdefault("dislikes", [])


def add(key: str, label: str) -> None:
    other = "dislikes" if key == "likes" else "likes"
    if label not in ss[key]:
        ss[key] = ss[key] + [label]
    if label in ss[other]:
        ss[other] = [x for x in ss[other] if x != label]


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


def fmt_listeners(i: int) -> str:
    n = int(cat.popularity[i])
    s = f"{n / 1e6:.1f}M" if n >= 1e6 else f"{n / 1e3:.0f}K" if n >= 1e3 else str(n)
    return f"{s} ListenBrainz listeners" if cat.pop_is_global[i] else f"{s} listeners in training data"


def youtube_url(i: int) -> str:
    return cat.youtube[i] or f"https://www.youtube.com/results?search_query={quote_plus(cat.names[i])}"


# ------------------------------------------------------------------ sidebar -
with st.sidebar:
    st.caption(f"{cat.size:,} artists" + (" · synthetic demo data" if cat.meta.get("demo") else ""))
    st.subheader("Settings")
    niche = st.slider("Popular ↔ niche", -1.0, 1.0, 0.0, 0.1,
                      help="Left favours well-known artists, right favours lesser-known ones.")
    variety = st.slider("Similarity ↔ variety", 0.0, 0.6, 0.25, 0.05,
                        help="Higher values make the list more varied.")
    penalty = st.slider("Dislike strength", 0.0, 1.5, 0.5, 0.1,
                        help="How strongly to steer away from disliked artists.")
    n_recs = st.slider("Number of recommendations", 5, 50, 20, 5)

    liked = [by_label[l] for l in ss.likes if l in by_label]
    disliked = [by_label[l] for l in ss.dislikes if l in by_label]
    st.subheader("Your taste")
    profile = explainer.profile(liked)
    if profile:
        st.write("Your likes stand out for: " + ", ".join(f"**{t}**" for t in profile))
    elif liked:
        st.caption("No tag data for these artists yet (run the enrich step).")
    else:
        st.caption("Pick some artists to see your profile.")

    with st.expander("Import from ListenBrainz"):
        st.text_input("ListenBrainz username", key="lb_user")
        st.button("Import my top artists", on_click=import_listenbrainz)
        if ss.get("import_msg"):
            st.caption(ss.import_msg)
    if st.button("Clear all picks"):
        ss.likes, ss.dislikes = [], []
        st.rerun()


# ------------------------------------------------------------------ main ----
st.title("🎧 Artist recommender")
st.caption("Pick artists you like (and optionally some you don't). Recommendations come from a model "
           "trained on open listening data, with a link to each artist on YouTube.")

st.multiselect("Artists you like", options, key="likes", placeholder="Type to search...")
st.multiselect("Artists you dislike (optional)", options, key="dislikes", placeholder="Type to search...")

if not liked:
    st.info("Pick at least one artist you like to get recommendations.")
    st.stop()

scores = score_catalogue(cat.M, liked, disliked, penalty)
scores = popularity_adjust(scores, cat.popularity, niche)
recs = mmr_select(cat.M, scores, n_recs, 1.0 - variety, exclude=set(liked) | set(disliked))

st.subheader("Recommended for you")
for i in recs:
    why = explainer.why(i, liked)
    left, right = st.columns([5, 2], vertical_alignment="center")
    with left:
        st.markdown(f"**{cat.labels[i]}** · {fmt_listeners(i)}")
        if cat.tags[i]:
            st.caption(" · ".join(cat.tags[i][:4]))
        reason = f"Closest to {why['closest']}"
        if why["shared_tags"]:
            reason += " · shared: " + ", ".join(why["shared_tags"])
        st.caption(reason)
    with right:
        c1, c2, c3 = st.columns([3, 1, 1])
        c1.link_button("▶ YouTube", youtube_url(i))
        c2.button("👍", key=f"up_{i}", help="Add to likes", on_click=add, args=("likes", cat.labels[i]))
        c3.button("👎", key=f"down_{i}", help="Add to dislikes", on_click=add, args=("dislikes", cat.labels[i]))
    st.divider()
