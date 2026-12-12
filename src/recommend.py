"""Ranking. NumPy only. All vectors are L2-normalised (dot product = cosine)."""
from __future__ import annotations

import numpy as np


def score_catalogue(M: np.ndarray, liked: list[int], disliked: list[int],
                    dislike_penalty: float = 0.5) -> np.ndarray:
    """Similarity to the closest liked artist minus a penalty for the closest disliked one.

    Using the closest liked artist (not an average) respects varied taste:
    liking jazz and metal won't produce recommendations from halfway between.
    """
    if not liked:
        raise ValueError("Need at least one liked artist.")
    score = (M @ M[liked].T).max(axis=1)
    if disliked:
        score = score - dislike_penalty * (M @ M[disliked].T).max(axis=1)
    return score


def popularity_adjust(scores: np.ndarray, popularity: np.ndarray, niche: float) -> np.ndarray:
    """niche in [-1, 1]: -1 favours popular artists, +1 favours lesser-known ones, 0 = no change."""
    if niche == 0:
        return scores
    lp = np.log1p(popularity)
    z = (lp - lp.mean()) / (lp.std() + 1e-9)
    return scores - 0.08 * niche * z


def mmr_select(M: np.ndarray, scores: np.ndarray, n: int = 20, relevance_weight: float = 0.75,
               exclude: set[int] | None = None, pool_size: int = 300) -> list[int]:
    """Maximal Marginal Relevance: relevant AND not redundant with what's already picked."""
    exclude = exclude or set()
    order = [int(i) for i in np.argsort(-scores) if int(i) not in exclude][:pool_size]
    if not order:
        return []
    pool = np.array(order)
    s = scores[pool]
    span = s.max() - s.min()
    rel = (s - s.min()) / span if span > 0 else np.ones_like(s)
    chosen: list[int] = []
    redundancy = np.zeros(len(pool), dtype=np.float32)
    free = np.ones(len(pool), dtype=bool)
    for _ in range(min(n, len(pool))):
        mmr = relevance_weight * rel - (1 - relevance_weight) * redundancy
        mmr[~free] = -np.inf
        b = int(np.argmax(mmr))
        chosen.append(int(pool[b]))
        free[b] = False
        redundancy = np.maximum(redundancy, M[pool] @ M[pool[b]])
    return chosen
