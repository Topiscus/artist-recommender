# 🎧 Artist recommender

An explorable map of music artists. Tell it a few artists you like (and some
you don't): it shows where your taste sits among thousands of artists,
recommends artists next to you, explains why, and links you to them on
YouTube. You can also download a shareable image of your "taste territory".

The model is trained on open listening data: artists that the same people
listen to end up close together. No audio is used, and no account or API key
is needed.

![The taste map](docs/map.png)
![A shareable taste-territory image](docs/share.png)

**Features**
- 🗺 **Taste map** of the catalogue, with genre areas, sub-scenes, zoom levels
  and your own territory highlighted
- 🔎 **Recommendations** in three modes (safe bets, deep cuts, wildcards),
  steerable by tags and filterable by country, decade and solo/band
- 🧭 **Journeys**: a chain of artists from one sound to another
- 📤 **Your listening identity** and a shareable image of it
- 🕹 Three looks: Vaporwave, Terminal and Plain

> **Note:** the listening data was collected around 2013, so the model knows
> artists that were active then, but not newer ones.

All commands below are typed in a terminal inside the project folder (in VS
Code: **Terminal → New Terminal**).

---

## 1. Quick start (about 5 minutes)

The repository includes a finished model, so there's nothing to train.

You need **Python 3.11–3.13**.

1. Get the code: `git clone <this repository's URL>`, or on GitHub click
   **Code → Download ZIP** and unzip it. Then open the folder in VS Code
   (**File → Open Folder**).
2. Create a virtual environment and install the packages:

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

3. Start the app:
```
streamlit run app.py
```

It opens in your browser. The first start lays out the taste map if it isn't
included yet (up to a minute, once). Stop the app with **Ctrl+C** in the terminal.

**Every time after that**, activate the environment and start the app:
`.venv\Scripts\activate` (Windows) or `source .venv/bin/activate`
(macOS/Linux), then `streamlit run app.py`.

**Optional:** synthetic demo data that builds in a minute without internet:
`python scripts/build.py demo`. Choose it in the sidebar under **Catalogue**.

---

## 2. Using the app

**At the top:** the **search box** finds any artist and jumps to them on the
map. Below it, add artists you like (and optionally some you don't).
**🎲 Surprise me** picks a random popular artist and two close relatives to
start from.

**🗺 Map** (the main screen): every dot is an artist, and artists that share
listeners sit close together.
- Your likes glow as **your territory**; highlighted dots around it are
  **unexplored artists next to you**, also listed on the right.
- **Click any dot** (or search) to open that artist in the side panel, with
  YouTube, 👍 / 👎, and three closely related artists.
- **Zoom levels:** the world view shows broad genre areas; clicking takes you
  into an area with its sub-scenes, then to a neighbourhood with artist names.
  **Zoom out**, **My territory** and **World** move between levels; you can
  also drag to pan and scroll to zoom.

**🔎 Recommendations**: the full list, in three modes: **Safe bets**,
**Deep cuts** (few listeners) and **Wildcards** (further afield). Steer it
with **More of / Less of** tags, filter by country, decade or solo/band, and
**⬇ Save list** as a text file. The 🗺 button on each artist shows them on the map.

**🧭 Journey**: pick two artists and get a chain of artists that moves step
by step from one to the other.

**📤 Share your taste**: your listening identity (a title such as
"Crate-digging trip hop explorer", how mainstream and eclectic your taste
is, your era and where your artists come from) and a **shareable image**
of your taste territory (1080 × 1350 PNG, in your chosen look) with a link
back to the app. Set the link once as `APP_URL` (see Settings) or type it in
the Share tab.

**Sidebar:** the **Look** (Vaporwave, Terminal or Plain), sliders for popular
↔ niche, similarity ↔ variety, dislike strength and list length, and
**Import from ListenBrainz** (fills your likes from your ListenBrainz top
artists, if you have an account).

Running locally, your likes, dislikes and look are saved in
`data/profile.json` and are still there next time. That file is personal and
is never uploaded to GitHub.

---

## 3. Settings (optional)

Copy `.env.example` to a file named `.env` and fill in what you need:

| Setting | Purpose |
|---|---|
| `APP_URL` | The link printed on shared images, e.g. your repository or hosted app |
| `SAVE_PICKS` | `true` (default) saves picks to `data/profile.json`; use `false` when several people share one running app |
| `CONTACT` | Your email or website, sent to the ListenBrainz API so they know who is calling |
| `LISTENBRAINZ_TOKEN` | Optional free token from listenbrainz.org/settings; may speed up `enrich` |

---

## 4. Host it online (Streamlit Community Cloud)

Anyone can then use the app from a link, without installing anything.

1. Make sure the repository on GitHub is public and contains
   `data/artists.sqlite` (and ideally `data/artists.map.json`, so the map
   doesn't need laying out after every restart).
2. Go to https://share.streamlit.io, sign in with GitHub and click **Create app**.
3. Choose this repository, the branch (usually `main`) and the file `app.py`.
4. Open **Advanced settings**, pick Python **3.12**, and paste this into the
   **Secrets** field (with your own app address):
   ```toml
   SAVE_PICKS = "false"
   APP_URL = "your-app-name.streamlit.app"
   ```
   `SAVE_PICKS = "false"` is important: it keeps each visitor's picks in their
   own browser session, so visitors don't see each other's likes.
5. Click **Deploy**. Most apps are up within a few minutes.

Anything the hosted app writes to disk (such as downloaded fonts) is
temporary and disappears when it restarts; that's expected.

---

## 5. Rebuild the catalogue yourself (optional)

Only needed to train on more listeners or to change the model. No account or
API key is needed. This replaces `data/artists.sqlite`.

```
python scripts/build.py download
python scripts/build.py train
python scripts/build.py enrich
```

| Command | What it does | Time |
|---|---|---|
| `download` | Streams the listening histories of 5,000 listeners from the MLHD+ dataset (roughly 2 GB read; only artist play counts are kept, about 20 MB on disk) | 10–40 minutes, depending on your connection |
| `train` | Learns the artist model from the listening histories | A few minutes |
| `enrich` | Fetches artist names, tags, YouTube links and listener counts from the free ListenBrainz API. **Required**: artists have no names until this step. | Around 30 minutes per 10,000 artists |

Tips:
- More listeners give a better model: `python scripts/build.py download --max-users 15000`
  (about three times the download).
- **Ctrl+C** stops `download` early and keeps the listeners read so far. It
  also stops `enrich` safely; run the same command again to continue.
- After a rebuild, delete `data/artists.map.json` so the map is laid out again
  for the new model.

### Check how good the model is

A rebuild also sets aside 10% of listeners for testing (`data/heldout.json`,
kept on your computer; it isn't part of the repository). Then run:

```
python eval/evaluate.py
```

See [How good is it?](#how-good-is-it) for what the numbers mean. On the demo
data: `python eval/evaluate.py --demo`.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `streamlit` or `python` is "not recognized" | Activate the environment first, or use `python3` instead of `python` on macOS. |
| Windows: "running scripts is disabled" when activating | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, then try again. |
| The app says the artists have no names yet | Run `python scripts/build.py enrich`, then restart the app. |
| `download` stops with a connection error | Run it again; it streams from the start. Or train on what was read: Ctrl+C keeps the listeners read so far. |
| `train` says too few artists | Read more listeners (`download --max-users 10000`) or run `python scripts/build.py train --min-listeners 2` |
| `enrich` prints "batch skipped" | The ListenBrainz API was busy. Run `enrich` again later; skipped batches are retried. |
| The app shows old data after a rebuild | Stop it with Ctrl+C and start `streamlit run app.py` again. |

---

## How it works

1. **Listening data → model.** The training data is MLHD+, real listening
   histories prepared by MetaBrainz. The model counts which artists the same
   listeners play, keeps the pairs that co-occur more than their popularity
   alone would explain (PPMI), and compresses this into 128 numbers per
   artist (truncated SVD), so that similar artists point in similar directions.
2. **Tags.** MusicBrainz community tags add a second signal, which also
   places artists with little listening data.
3. **Recommending.** Each artist is scored by its similarity to your closest
   liked artist, minus its similarity to your closest disliked artist, plus a
   small boost for well-known artists (tuned on held-out listeners, see below);
   the list is then diversified (maximal marginal relevance).
4. **The map.** The most-listened artists are projected to 2D with t-SNE,
   which keeps neighbourhoods faithful (nearby dots really do share listeners)
   but not large distances. Genre areas and sub-scenes come from k-means
   clustering of the full vectors, named after their most characteristic tags.

| File | Role |
|---|---|
| `app.py` | The browser interface |
| `scripts/build.py` | Download, train, enrich, demo |
| `src/listens.py` | Streams MLHD+ listening histories |
| `src/embeddings.py` | The model: PPMI + SVD, tag vectors |
| `src/recommend.py` | Scoring, popularity slider, variety |
| `src/features.py` | Discovery modes, steering, filters, identity card, journeys |
| `src/atlas.py` | The taste map: layout, genre areas, zoom levels, labels |
| `src/share.py` | The shareable taste-territory image |
| `src/explain.py` | Tag weighting for profiles |
| `src/theme.py` | The Vaporwave and Terminal looks |
| `src/sources/listenbrainz.py` | ListenBrainz API: names, tags, links, popularity, import |
| `eval/evaluate.py` | Quality test |

## How good is it?

Tested on 495 listeners the model never saw during training. For each, 5 of
their artists are given as likes and the rest are hidden; the score is the
share of hidden artists that appear in the top 20 recommendations (recall@20).

| Method | Standard test | Discovery test |
|---|---|---|
| **Model (app default)** | 63.0% | **37.4%** |
| Model without the popularity boost | 37.8% | 26.1% |
| Most popular artists | **66.4%** | 16.3% |
| Random artists | 4.6% | 3.3% |

- **Standard test:** all hidden artists count. The test listeners are heavy
  users (a median of 724 artists each), so a list of the biggest names scores
  very well here without knowing anything about a person's taste.
- **Discovery test:** only hidden artists outside the 1,000 most popular
  count, and recommendations also come from outside them. This matches what
  the app is for, finding artists you don't already know, and here the model
  finds more than twice as many as the popularity list.
- The small default popularity boost (`POPULARITY_PRIOR` in `src/recommend.py`)
  lifts both scores; stronger values add little to discovery and make the
  lists more mainstream.

## Known limitations

- The listening data ends around 2013, so newer artists are missing.
- 5,000 listeners cover popular and moderately known artists well; niche and
  regional artists may be missing or weakly placed. The listeners lean towards
  Western rock, indie and electronic music.
- Similarity means "listened to by the same people", not "sounds alike".

---

## Licence and credits

- **Code:** MIT licence, see [`LICENSE`](LICENSE).
- **Data files** (`data/artists.sqlite`, `data/artists.map.json`):
  CC BY-NC-SA 3.0, non-commercial use with attribution. See
  [`data/LICENSE.md`](data/LICENSE.md) for what they contain and their sources.

Thanks to the [MetaBrainz Foundation](https://metabrainz.org) for
[MLHD+](https://wiki.musicbrainz.org/MLHD%2B) (based on the Music Listening
Histories Dataset by Vigliensoni and Fujinaga),
[MusicBrainz](https://musicbrainz.org) and [ListenBrainz](https://listenbrainz.org).
Artist tags are MusicBrainz community data, licensed CC BY-NC-SA 3.0. This
project is not affiliated with or endorsed by MetaBrainz. YouTube links point
to the artists' own channels or YouTube searches; no media is included.
