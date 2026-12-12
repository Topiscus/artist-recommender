"""How good are the recommendations?  Tested on listeners the model never saw.

For each held-out listener: 5 of their artists are given as "likes", the rest are hidden,
and we count how many hidden artists appear in the top 20 recommendations (recall@20).

Two tests:
  * Standard:  all hidden artists count. Test listeners are heavy users (hundreds of
               artists each), so simply listing the biggest names scores well here.
  * Discovery: only hidden artists outside the 1,000 most popular count, and
               recommendations are also drawn from outside them. This matches what the
               app is for: finding artists people would not already know.

  python eval/evaluate.py          # your catalogue (needs data/heldout.json from a rebuild)
  python eval/evaluate.py --demo   # the demo catalogue
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import zlib
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.catalogue import DATA, load  # noqa: E402
from src.recommend import POPULARITY_PRIOR, popularity_prior, score_catalogue  # noqa: E402


def top_k(scores: np.ndarray, exclude: set[int], k: int) -> list[int]:
    s = scores.copy()
    if exclude:
        s[list(exclude)] = -np.inf
    return np.argsort(-s)[:k].tolist()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--k", type=int, default=20)
    ap.add_argument("--popular", type=int, default=1000, help="size of the 'well-known' set for the discovery test")
    a = ap.parse_args()

    db = DATA / ("demo.sqlite" if a.demo else "artists.sqlite")
    held = DATA / ("demo-heldout.json" if a.demo else "heldout.json")
    if not db.exists():
        sys.exit("Build the catalogue first (see README).")
    if not held.exists():
        sys.exit(f"{held.name} not found. It is created by 'python scripts/build.py train' "
                 "and is not part of the repository.")
    cat = load(db)
    idx = {m: i for i, m in enumerate(cat.mbids)}
    users = json.loads(held.read_text())
    popular = set(np.argsort(-cat.popularity)[: min(a.popular, cat.size // 4)].tolist())
    by_pop = np.argsort(-cat.popularity)

    methods = ["model (app default)", "model, no popularity boost", "popularity only", "random"]
    std = {m: [] for m in methods}
    disc = {m: [] for m in methods}
    for u, arts in users.items():
        items = [idx[m] for m in arts if m in idx]
        if len(items) < a.seeds + 3:
            continue
        rng = random.Random(zlib.crc32(u.encode()))
        seeds = rng.sample(items, a.seeds)
        hidden = set(items) - set(seeds)
        hidden_tail = hidden - popular
        base = score_catalogue(cat.M, seeds, [])
        scored = {"model (app default)": popularity_prior(base, cat.popularity),
                  "model, no popularity boost": base}
        for m in methods:
            if m in scored:
                rec = top_k(scored[m], set(seeds), a.k)
                rec_tail = top_k(scored[m], set(seeds) | popular, a.k)
            elif m == "popularity only":
                rec = [int(i) for i in by_pop if int(i) not in seeds][: a.k]
                rec_tail = [int(i) for i in by_pop if int(i) not in seeds and int(i) not in popular][: a.k]
            else:                                   # expected value of a random list
                std[m].append(min(1.0, a.k * len(hidden) / (cat.size - a.seeds) / min(a.k, len(hidden))))
                if len(hidden_tail) >= 5:
                    pool = cat.size - len(popular) - a.seeds
                    disc[m].append(min(1.0, a.k * len(hidden_tail) / pool / min(a.k, len(hidden_tail))))
                continue
            std[m].append(len(hidden & set(rec)) / min(a.k, len(hidden)))
            if len(hidden_tail) >= 5:
                disc[m].append(len(hidden_tail & set(rec_tail)) / min(a.k, len(hidden_tail)))

    n = len(std[methods[0]])
    if n == 0:
        sys.exit("No held-out listeners with enough artists to evaluate.")
    sizes = [sum(1 for m in v if m in idx) for v in users.values()]
    print(f"\n{n} held-out listeners (median {int(np.median(sizes))} artists each); "
          f"{a.seeds} given as likes, the rest hidden. Recall@{a.k}:\n")
    print(f"  {'':28} {'standard':>9} {'discovery':>10}")
    for m in methods:
        d = f"{np.mean(disc[m]):.1%}" if disc[m] else "–"
        print(f"  {m:28} {np.mean(std[m]):9.1%} {d:>10}")
    print(f"\nDefault popularity boost: {POPULARITY_PRIOR}. 'Discovery' counts only artists outside the "
          f"{len(popular):,} most popular; it is the test that matches the app's purpose.")


if __name__ == "__main__":
    main()
