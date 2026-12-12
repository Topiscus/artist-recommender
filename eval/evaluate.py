"""How good are the recommendations?  Tested on users the model never saw.

For each held-out user: pick 5 of their artists as "likes", hide the rest,
and check how many hidden artists appear in the top 20 recommendations.

  python eval/evaluate.py                 # your real catalogue
  python eval/evaluate.py --demo          # the demo catalogue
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
from src.recommend import score_catalogue  # noqa: E402


def top_k(scores: np.ndarray, exclude: set[int], k: int) -> list[int]:
    out = []
    for i in np.argsort(-scores):
        if int(i) not in exclude:
            out.append(int(i))
            if len(out) == k:
                break
    return out


def recall(recs: list[int], targets: set[int], k: int) -> float:
    return len(set(recs) & targets) / min(k, len(targets))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--k", type=int, default=20)
    a = ap.parse_args()

    db = DATA / ("demo.sqlite" if a.demo else "artists.sqlite")
    held = DATA / ("demo-heldout.json" if a.demo else "heldout.json")
    if not db.exists() or not held.exists():
        sys.exit("Build the catalogue first (see README).")
    cat = load(db)
    idx = {m: i for i, m in enumerate(cat.mbids)}
    users = json.loads(held.read_text())

    res = {"model": [], "popularity": [], "random": []}
    pop_order = np.argsort(-cat.popularity)
    for u, arts in users.items():
        items = [idx[m] for m in arts if m in idx]
        if len(items) < a.seeds + 3:
            continue
        rng = random.Random(zlib.crc32(u.encode()))
        seeds = rng.sample(items, a.seeds)
        targets = set(items) - set(seeds)
        model = top_k(score_catalogue(cat.M, seeds, []), set(seeds), a.k)
        pop = [int(i) for i in pop_order if int(i) not in seeds][: a.k]
        res["model"].append(recall(model, targets, a.k))
        res["popularity"].append(recall(pop, targets, a.k))
        # expected recall of a random top-k list
        res["random"].append(min(1.0, a.k * len(targets) / (cat.size - a.seeds) / min(a.k, len(targets))))

    n = len(res["model"])
    if n == 0:
        sys.exit("No held-out users with enough artists to evaluate.")
    print(f"\nRecall@{a.k} on {n} held-out users ({a.seeds} liked artists given, the rest hidden)")
    print("Share of each user's hidden artists that appear in the top", a.k, "\n")
    for name in ("model", "popularity", "random"):
        print(f"  {name:<12} {np.mean(res[name]):6.1%}")
    print("\nThe model should clearly beat 'popularity' and 'random'.")


if __name__ == "__main__":
    main()
