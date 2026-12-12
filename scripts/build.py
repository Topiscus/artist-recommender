"""Build the artist catalogue.  Run from the project folder:

  python scripts/build.py demo       # synthetic data, no internet, ~1 minute
  python scripts/build.py download   # stream listening histories (MLHD+)
  python scripts/build.py train      # learn artist embeddings
  python scripts/build.py enrich     # names, tags, YouTube links, popularity (ListenBrainz API)
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import tarfile
import time
import uuid
import zlib
from collections import Counter, defaultdict
from io import BytesIO
from pathlib import Path

import numpy as np
from scipy import sparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src import catalogue as catmod  # noqa: E402
from src.catalogue import DATA, from_blob, set_meta, to_blob  # noqa: E402
from src.embeddings import hybrid, ppmi_svd, tag_vectors  # noqa: E402
from src.listens import MLHD_URL, iter_user_counts, stream_mlhd  # noqa: E402
from src.sources.listenbrainz import _norm_tag  # noqa: E402

COUNTS = DATA / "listening-counts.jsonl.gz"     # user -> artist play counts (from MLHD+)
DB = DATA / "artists.sqlite"
HELDOUT = DATA / "heldout.json"
DEMO = {"counts": DATA / "demo-counts.jsonl.gz", "db": DATA / "demo.sqlite",
        "heldout": DATA / "demo-heldout.json", "mlhd": DATA / "demo-mlhd.tar"}
PLACEHOLDER = "Unknown artist "


# =========================================================================== train
def train(counts_path: Path, db: Path, heldout_path: Path, *,
          min_listeners: int = 5, min_user_artists: int = 3, max_artists: int = 20000,
          per_user_cap: int = 200, dim: int = 128, heldout_frac: float = 0.1) -> None:
    if not counts_path.exists():
        sys.exit(f"Listening data not found ({counts_path.name}).\nRun first:  python scripts/build.py download")
    t0 = time.time()
    print(f"[1/4] Reading listening histories from {counts_path.name} ...")
    users = dict(iter_user_counts(counts_path))
    print(f"      {len(users):,} users")

    print("[2/4] Splitting users and filtering artists ...")
    cut = int(heldout_frac * 1000)
    held = {u for u in users if zlib.crc32(u.encode()) % 1000 < cut}
    train_users = [u for u in users if u not in held]
    listeners = Counter(m for u in train_users for m in users[u])
    keep = [m for m, c in listeners.most_common() if c >= min_listeners][:max_artists]
    if len(keep) < 50:
        sys.exit(f"Only {len(keep)} artists have >= {min_listeners} listeners. Read more users "
                 f"(download --max-users) or try:  python scripts/build.py train --min-listeners 2")
    col = {m: j for j, m in enumerate(keep)}
    rows, cols, n_users = [], [], 0
    for u in train_users:
        arts = sorted(((c, m) for m, c in users[u].items() if m in col), reverse=True)
        if len(arts) < min_user_artists:
            continue
        for _, m in arts[:per_user_cap]:          # each user's most-played artists
            rows.append(n_users)
            cols.append(col[m])
        n_users += 1
    X = sparse.csr_matrix((np.ones(len(rows), np.float32), (rows, cols)), shape=(n_users, len(keep)))
    print(f"      {n_users:,} training users x {len(keep):,} artists ({len(held):,} users held out)")

    print(f"[3/4] Learning {dim}-dimensional artist embeddings (PPMI + SVD) ...")
    V = ppmi_svd(X, dim=dim)
    ok = np.linalg.norm(V, axis=1) > 0
    keep, V = [m for m, g in zip(keep, ok) if g], V[ok]

    print(f"[4/4] Writing {len(keep):,} artists to {db.name} ...")
    conn = catmod.create_fresh(db)
    conn.executemany(
        "INSERT INTO artists (idx, mbid, name, lb_listeners, listen_vec, vec) VALUES (?,?,?,?,?,?)",
        [(j, m, PLACEHOLDER + m[:8], listeners[m], to_blob(V[j]), to_blob(V[j])) for j, m in enumerate(keep)])
    conn.commit()
    set_meta(conn, "train_users", n_users)
    set_meta(conn, "built_at", time.strftime("%Y-%m-%d %H:%M"))
    in_cat = set(keep)
    heldout_path.write_text(json.dumps(
        {u: {m: c for m, c in users[u].items() if m in in_cat} for u in held}))
    rebuild_vectors(conn)
    conn.close()
    print(f"Done in {time.time() - t0:.0f} s.")


# =========================================================================== enrich
def enrich(db: Path, *, limit: int | None, skip_popularity: bool) -> None:
    """Names, tags, descriptions, YouTube links and popularity from the ListenBrainz API (no key)."""
    from src.sources import listenbrainz as lb

    conn = catmod.connect(db)
    lim = f" LIMIT {int(limit)}" if limit else ""
    try:
        todo = [r[0] for r in conn.execute(
            "SELECT mbid FROM artists WHERE meta_done=0 ORDER BY lb_listeners DESC" + lim)]
        if todo:
            print(f"Metadata for {len(todo):,} artists (about {len(todo) / lb.BATCH * 1.2 / 60:.0f} min).")
            print("Ctrl+C stops safely; run the same command again to continue.")
            _batches(conn, todo, lambda b: _store_meta(conn, b, lb.artist_metadata(b)), lb.BATCH)
        if not skip_popularity:
            todo = [r[0] for r in conn.execute(
                "SELECT mbid FROM artists WHERE listeners IS NULL ORDER BY lb_listeners DESC" + lim)]
            if todo:
                print(f"Listener counts for {len(todo):,} artists (about {len(todo) / lb.BATCH * 1.2 / 60:.0f} min).")
                _batches(conn, todo, lambda b: _store_pop(conn, b, lb.artist_popularity(b)), lb.BATCH)
    except KeyboardInterrupt:
        conn.commit()
        print("\nStopped. Progress is saved; run the same command again to continue.")
    rebuild_vectors(conn)
    left = conn.execute(f"SELECT COUNT(*) FROM artists WHERE name LIKE '{PLACEHOLDER}%'").fetchone()[0]
    if left:
        print(f"{left:,} artists still have no name and are hidden in the app until 'enrich' fetches them.")
    conn.close()


def _batches(conn, todo: list[str], fn, size: int) -> None:
    t0 = time.time()
    for n in range(0, len(todo), size):
        batch = todo[n:n + size]
        try:
            fn(batch)
        except KeyboardInterrupt:
            raise
        except Exception as e:
            print(f"  batch skipped ({e}); it will be retried on the next run")
            continue
        conn.commit()
        done = n + len(batch)
        if (n // size) % 20 == 19:
            print(f"  {done:,}/{len(todo):,}  (~{(time.time() - t0) / done * (len(todo) - done) / 60:.0f} min left)")


def _store_meta(conn, batch: list[str], meta: dict) -> None:
    for m in batch:
        info = meta.get(m, {})
        conn.execute("UPDATE artists SET name=COALESCE(?, name), tags=?, disambiguation=?, youtube=?, "
                     "meta_done=1 WHERE mbid=?",
                     (info.get("name"), json.dumps(info.get("tags", [])), info.get("description"),
                      info.get("youtube"), m))


def _store_pop(conn, batch: list[str], pop: dict) -> None:
    for m in batch:
        conn.execute("UPDATE artists SET listeners=? WHERE mbid=?", (pop.get(m) or 0, m))


def rebuild_vectors(conn) -> None:
    rows = conn.execute("SELECT idx, listen_vec, tags, lb_listeners FROM artists ORDER BY idx").fetchall()
    L = np.vstack([from_blob(r[1]) for r in rows])
    tags = [json.loads(r[2]) if r[2] else [] for r in rows]
    V = hybrid(L, tag_vectors(tags), np.array([r[3] for r in rows]))
    conn.executemany("UPDATE artists SET vec=? WHERE idx=?", [(to_blob(v), r[0]) for v, r in zip(V, rows)])
    conn.commit()
    covered = sum(bool(t) for t in tags)
    set_meta(conn, "tag_coverage", f"{covered}/{len(rows)}")
    print(f"      Vectors updated: {covered:,} of {len(rows):,} artists have tags.")


# =========================================================================== demo
DEMO_GENRES = {
    "trip-hop": ["trip-hop", "downtempo", "atmospheric"], "grunge": ["grunge", "rock", "90s"],
    "jazz": ["jazz", "saxophone", "instrumental"], "hip-hop": ["hip-hop", "rap", "boom bap"],
    "folk": ["folk", "acoustic", "singer-songwriter"], "synthpop": ["synthpop", "electronic", "80s"],
    "doom metal": ["doom metal", "metal", "heavy"], "soul": ["soul", "r&b", "female vocalists"],
    "techno": ["techno", "electronic", "dance"], "post-rock": ["post-rock", "instrumental", "atmospheric"],
}
WORDS = ("Velvet Orbit Paper Neon Hollow Glass River Static Ember Coral Atlas Midnight Silver Iron Dust "
         "Echo Lantern Copper Signal Harbor Willow Cinder Prism Satellite Marble Juniper Thunder Lotus").split()


def _add_file(tf, name: str, data: bytes) -> None:
    info = tarfile.TarInfo(name)
    info.size = len(data)
    tf.addfile(info, BytesIO(data))


def make_demo(seed: int = 7) -> dict:
    """Synthetic listening histories in the MLHD+ format; returns the artists' true metadata."""
    rng = random.Random(seed)
    artists, by_genre = {}, defaultdict(list)
    for g, gtags in DEMO_GENRES.items():
        for k in range(40):
            mbid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"demo/{g}/{k}"))
            artists[mbid] = {"name": f"{rng.choice(WORDS)} {rng.choice(WORDS)}", "genre": g,
                             "pop": 1.0 / (k + 1) ** 0.9,
                             "tags": gtags + [rng.choice(["female vocalists", "male vocalists", "experimental",
                                                          "melancholic", "energetic", "chill"])]}
            by_genre[g].append(mbid)
    genres = list(DEMO_GENRES)
    with tarfile.open(DEMO["mlhd"], "w") as tf:             # MLHD+ layout: one file per user
        for uid in range(2500):
            mine = rng.sample(genres, 1 if rng.random() < 0.7 else 2)
            pool = [m for g in mine for m in by_genre[g]]
            picks = set(rng.choices(pool, [artists[m]["pop"] ** 0.8 for m in pool], k=rng.randint(6, 25)))
            picks |= set(rng.sample(list(artists), rng.randint(0, 3)))
            lines = []
            for m in picks:
                for _ in range(1 + int(rng.expovariate(0.6))):
                    other = f",{rng.choice(by_genre[artists[m]['genre']])}" if rng.random() < 0.03 else ""
                    lines.append(f"{1_700_000_000 + rng.randint(0, 30_000_000)}\t{m}{other}\t\t")
            name = str(uuid.uuid5(uuid.NAMESPACE_URL, f"user/{uid}"))
            _add_file(tf, f"{name[:2]}/{name}.txt", "\n".join(lines).encode())
    print(f"Synthetic data: 2,500 listeners, {len(artists)} artists in 10 genres.")
    return artists


def demo() -> None:
    truth = make_demo()
    stream_mlhd(str(DEMO["mlhd"]), DEMO["counts"], max_users=100_000)
    train(DEMO["counts"], DEMO["db"], DEMO["heldout"], min_listeners=3)
    conn = catmod.connect(DEMO["db"])            # stands in for 'enrich': names, tags, popularity
    rng = random.Random(1)
    countries = ["United Kingdom", "United States", "Finland", "Sweden", "Germany", "Japan", "France", "Iceland"]
    eras = {"trip-hop": 1990, "grunge": 1987, "jazz": 1955, "hip-hop": 1988, "folk": 1965, "synthpop": 1980,
            "doom metal": 1985, "soul": 1962, "techno": 1990, "post-rock": 1995}
    for (mbid, lb) in conn.execute("SELECT mbid, lb_listeners FROM artists").fetchall():
        a = truth[mbid]
        desc = (f"{'Person' if rng.random() < 0.35 else 'Group'}, {rng.choice(countries)}, "
                f"{eras[a['genre']] + rng.randint(0, 18)}")
        conn.execute("UPDATE artists SET name=?, tags=?, disambiguation=?, listeners=?, meta_done=1 "
                     "WHERE mbid=?", (a["name"], json.dumps([_norm_tag(t) for t in a["tags"]]), desc,
                                      int(lb * 400 * rng.uniform(0.7, 1.3)), mbid))
    conn.commit()
    rebuild_vectors(conn)
    set_meta(conn, "demo", True)
    conn.close()
    DEMO["mlhd"].unlink(missing_ok=True)
    print(f"\nDemo catalogue ready. Start the app with:  streamlit run app.py")


# =========================================================================== CLI
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("demo", help="build a synthetic demo catalogue (no internet needed)")
    p = sub.add_parser("download", help="stream listening histories (MLHD+)")
    p.add_argument("--max-users", type=int, default=5000, help="how many listeners to read (default 5000)")
    p.add_argument("--url", default=MLHD_URL, help="MLHD+ archive to stream")
    p = sub.add_parser("train", help="learn artist embeddings")
    p.add_argument("--min-listeners", type=int, default=5, help="artists need at least this many listeners")
    p.add_argument("--max-artists", type=int, default=20000)
    p.add_argument("--dim", type=int, default=128)
    p = sub.add_parser("enrich", help="names, tags, YouTube links and popularity from ListenBrainz")
    p.add_argument("--limit", type=int, default=None, help="only the N most-listened artists")
    p.add_argument("--skip-popularity", action="store_true", help="skip listener counts (faster)")
    a = ap.parse_args()

    if a.cmd == "demo":
        demo()
    elif a.cmd == "download":
        stream_mlhd(a.url, COUNTS, a.max_users)
        print("Next step:  python scripts/build.py train")
    elif a.cmd == "train":
        train(COUNTS, DB, HELDOUT, min_listeners=a.min_listeners, max_artists=a.max_artists, dim=a.dim)
        print("Next step:  python scripts/build.py enrich   (required: fetches the artist names)")
    elif a.cmd == "enrich":
        if not DB.exists():
            sys.exit("No catalogue yet. Run first:  python scripts/build.py train")
        enrich(DB, limit=a.limit, skip_popularity=a.skip_popularity)
        print("Next step:  streamlit run app.py")


if __name__ == "__main__":
    main()
