# 🎧 Artist recommender

Pick artists you like (and some you don't), and get a list of artists you are
likely to enjoy, each with a reason and a YouTube link. Recommendations come
from a model trained on open ListenBrainz listening data. No audio is used.

All commands below are typed in the **VS Code terminal**, inside the project
folder. Lines starting with `#` are comments; don't type those.

---

## 1. One-time setup (about 5 minutes)

You need **Python 3.11–3.13** and **VS Code** with the Python extension.

1. Unzip the project and open the folder in VS Code (**File → Open Folder**).
2. Open the terminal: **Terminal → New Terminal**.
3. Create a virtual environment and install the packages:

**Windows**
```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

**macOS / Linux**
```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

When it works, the terminal line starts with `(.venv)`.

---

## 2. Try the demo (1 minute, no internet needed)

```
python scripts/build.py demo
streamlit run app.py
```

The app opens in your browser. The demo uses 400 made-up artists in 10
genres; each artist's genre is the first of its tags. Like a few artists
from one genre and check that the recommendations come from that genre.

Stop the app with **Ctrl+C** in the terminal.

---

## 3. Build the real catalogue

No account or API key is needed. Run these three commands, one at a time:

```
python scripts/build.py download
python scripts/build.py train
python scripts/build.py enrich
```

| Command | What it does | Time |
|---|---|---|
| `download` | Streams the listening histories of 5,000 real listeners from the MLHD+ dataset (roughly 2 GB read; only artist play counts are kept, about 20 MB on disk) | 10–40 minutes, depending on your connection |
| `train` | Learns the artist model from the listening histories | A few minutes |
| `enrich` | Fetches artist names, tags, YouTube links and listener counts from the free ListenBrainz API. **Required**: artists have no names until this step. | Around 30 minutes per 10,000 artists |

Tips:
- `download` prints its progress. **Ctrl+C** stops it early and keeps the
  listeners read so far, so you can train on fewer if it takes too long.
- More listeners give a better model: `python scripts/build.py download --max-users 15000`
  (about three times the download).
- `enrich` can also be stopped with **Ctrl+C** and continued later by running
  it again. The app already works with the artists fetched so far; the rest
  stay hidden until `enrich` has named them.
- Faster first try: `python scripts/build.py enrich --limit 3000` names the
  3,000 most-listened artists first.

**Optional:** copy `.env.example` to a file named `.env` and add your email
after `CONTACT=`. ListenBrainz appreciates knowing who uses its API. A free
ListenBrainz token (from listenbrainz.org/settings) in the same file may
speed up `enrich`.

### Start the app

```
streamlit run app.py
```

If both the demo and the real catalogue exist, choose which one to use in
the sidebar under **Catalogue**.

---

## 4. Every time after that

Open the project in VS Code, open a terminal, and run:

**Windows**
```
.venv\Scripts\activate
streamlit run app.py
```

**macOS / Linux**
```
source .venv/bin/activate
streamlit run app.py
```

---

## 5. Using the app

**At the top:** the **search box** finds any artist and jumps to them on the
map. Below it, add artists you like (and optionally some you don't).
**🎲 Surprise me** picks a random popular artist and two close relatives to
start from. Your picks are saved automatically and are still there next time.

**🗺 Map** (the main screen): every dot is an artist, and artists that share
listeners sit close together.
- Your likes glow as **your territory**; highlighted dots around it are
  **unexplored artists next to you**, also listed on the right.
- **Click any dot** (or search) to open that artist in the side panel, with
  YouTube, 👍 / 👎, and three artists that sound like them.
- **Zoom levels:** the world view shows broad genre areas; clicking takes you
  into an area with its sub-scenes, then to a neighbourhood with artist names.
  **Zoom out**, **My territory** and **World** move between levels; you can
  also drag to pan and scroll to zoom.
- The map is laid out once, the first time you open the app (up to a minute),
  and then saved.

**🔎 Recommendations**: the full list, in three modes: **Safe bets**,
**Deep cuts** (few listeners) and **Wildcards** (further afield). Steer it
with **More of / Less of** tags, filter by country, decade or solo/band, and
**⬇ Save list** as a text file. The 🗺 button on each artist shows them on the map.

**🧭 Journey**: pick two artists and get a chain of artists that moves step
by step from one sound to the other.

**📤 Share your taste**: your listening identity (a title such as
"Crate-digging trip hop explorer", how mainstream and eclectic your taste
is, your era and where your artists come from) and a **shareable image**
of your taste territory (1080 × 1350 PNG, in your chosen look) with a link
back to the app. Set the link once in `.env` (`APP_URL=`) or type it in the
Share tab.

**Sidebar:** sliders for popular ↔ niche, similarity ↔ variety, dislike
strength and list length, plus **Import from ListenBrainz** (fills your likes
from your ListenBrainz top artists, if you have an account).

**Look:** at the top of the sidebar, choose **Vaporwave** (neon sunset,
pixel fonts, CRT scanlines), **Terminal** (green phosphor screen) or
**Plain**. Your choice is remembered. The retro looks are defined in
`src/theme.py`, so you can tweak their colours there. The pixel fonts load
from Google Fonts; offline, a plain monospace font is used instead.

## 6. Check how good the model is (optional)

```
python eval/evaluate.py
```

This tests the model on listeners it never saw during training. Five of
their artists are given as likes, and it checks how many of their other
artists appear in the top 20. The model should clearly beat the
*popularity* and *random* baselines.

On the demo data: `python eval/evaluate.py --demo`

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `streamlit` or `python` is "not recognized" | Activate the environment first (section 4), or use `python3` instead of `python` on macOS. |
| Windows: "running scripts is disabled" when activating | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, then try again. |
| `download` stops with a connection error | Run it again; it streams from the start. Or train on what was read: Ctrl+C keeps the listeners read so far. |
| The app says the artists have no names yet | Run `python scripts/build.py enrich`, then restart the app. |
| `train` says too few artists | Read more listeners (`download --max-users 10000`) or run `python scripts/build.py train --min-listeners 2` |
| `enrich` prints "batch skipped" | The ListenBrainz API was busy. Run `enrich` again later; skipped batches are retried. |
| The app shows old data after a rebuild | Stop it with Ctrl+C and start `streamlit run app.py` again. |

---

## How it works (short version)

1. **Listening data → model.** The training data is MLHD+, real listening
   histories cleaned up by MetaBrainz. Artists that the same people listen to end up
   close together. The model counts which artists co-occur in listeners'
   histories, keeps the pairs that co-occur more than popularity alone would
   explain (PPMI), and compresses this into 128 numbers per artist (SVD).
2. **Tags.** MusicBrainz community tags (fetched through ListenBrainz) add a
   second signal, which also places artists with little listening data.
3. **Recommending.** Each artist is scored by its closeness to your nearest
   liked artist, minus its closeness to your nearest disliked artist. The
   list is then diversified.

| File | Role |
|---|---|
| `scripts/build.py` | Download, train, enrich, demo |
| `src/listens.py` | Streams MLHD+ listening histories |
| `src/embeddings.py` | The model: PPMI + SVD, tag vectors |
| `src/recommend.py` | Scoring, popularity slider, variety |
| `src/explain.py` | Tag weighting for profiles |
| `src/features.py` | Discovery modes, steering, filters, identity card, journeys |
| `src/atlas.py` | The taste map: layout, genre areas, zoom levels, labels |
| `src/share.py` | The shareable taste-territory image |
| `src/sources/listenbrainz.py` | ListenBrainz API: tags, links, popularity, import |
| `app.py` | The browser interface |
| `src/theme.py` | The Vaporwave and Terminal looks |
| `eval/evaluate.py` | Quality test |

## Known limitation: the data ends around 2013

The listening histories were collected around 2013, so the model knows
artists that were active then, but not newer ones. Recent ListenBrainz data
could fix this in a later version.

## Data and licences

- MLHD+ listening histories: published openly by MetaBrainz for research. Its
  page states no explicit licence, so treat it as fine for personal, research
  and portfolio use, and check with MetaBrainz before anything commercial.
- ListenBrainz API and MusicBrainz core data: free to use, CC0 (public domain).
- MusicBrainz tags: CC BY-NC-SA 3.0, so non-commercial use with attribution.
- YouTube: links only.

Fine for personal and portfolio use. A commercial version would need to drop
or replace the tags. No paid service or API key is involved.
