"""Plain-language explanations from tags and nearest neighbours."""
from __future__ import annotations

import math
from collections import Counter

import numpy as np


class Explainer:
    def __init__(self, tags: list[list[str]], names: list[str], M: np.ndarray):
        self.tags, self.names, self.M = tags, names, M
        df = Counter(t for ts in tags for t in set(ts))
        n = max(1, sum(bool(t) for t in tags))
        self.idf = {t: math.log((1 + n) / (1 + c)) + 1 for t, c in df.items()}

    def profile(self, liked: list[int], top: int = 6) -> list[str]:
        """Tags that characterise the liked artists: frequent among them, rare overall."""
        if not liked:
            return []
        counts = Counter(t for i in liked for t in self.tags[i])
        need = 2 if len(liked) >= 3 else 1
        ranked = sorted(((c * self.idf.get(t, 1.0), t) for t, c in counts.items() if c >= need),
                        reverse=True)
        return [t for _, t in ranked[:top]]

    def why(self, i: int, liked: list[int]) -> dict:
        sims = self.M[liked] @ self.M[i]
        j = liked[int(np.argmax(sims))]
        liked_tags = {t for k in liked for t in self.tags[k]}
        shared = [t for t in self.tags[i] if t in liked_tags][:3]
        return {"closest": self.names[j], "similarity": float(sims.max()), "shared_tags": shared}
