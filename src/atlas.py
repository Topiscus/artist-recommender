"""The taste map ("atlas"): layout, genre areas, zoom levels and labels.

Built once from the finished catalogue and saved next to it as <catalogue>.map.json.
  * Layout: t-SNE of the most-listened artists (others are placed next to their neighbours)
  * Areas:  genre areas (level 1) and sub-scenes inside each area (level 2), found by
            clustering the artist vectors and named after their most characteristic tag
  * Views:  world -> area -> neighbourhood, each with its own labels
"""
from __future__ import annotations

import math
from collections import Counter

import numpy as np

from .catalogue import Catalogue

VERSION = 2


def build(cat: Catalogue, n_points: int = 2500, areas: int = 12, subs: int = 4, seed: int = 0) -> dict:
    from sklearn.cluster import KMeans
    from sklearn.decomposition import PCA
    from sklearn.manifold import TSNE

    idx = np.argsort(-cat.popularity)[: min(n_points, cat.size)]
    X = cat.M[idx]
    Xp = PCA(n_components=min(50, X.shape[1], len(idx) - 1), random_state=seed).fit_transform(X)
    xy = TSNE(n_components=2, init="pca", perplexity=min(30, max(5, len(idx) // 50)),
              random_state=seed).fit_transform(Xp)
    xy = (xy - xy.mean(axis=0)) / (xy.std(axis=0) + 1e-9)

    l1 = KMeans(n_clusters=min(areas, len(idx)), n_init=4, random_state=seed).fit_predict(X)
    l2 = np.zeros(len(idx), dtype=int)
    df = Counter(t for i in idx for t in set(cat.tags[i]))

    def name(members: np.ndarray, avoid: set[str]) -> str:
        cnt = Counter(t for i in members for t in cat.tags[i])
        ranked = sorted(cnt, key=lambda t: -cnt[t] * math.log(1 + len(idx) / df[t]))
        for t in ranked:
            if t not in avoid:
                return t
        return ranked[0] if ranked else ""

    area_info, sub_info, used = [], [], set()
    for a in range(l1.max() + 1):
        mask = l1 == a
        nm = name(idx[mask], used)
        used.add(nm)
        area_info.append({"name": nm, "xy": xy[mask].mean(axis=0).tolist()})
        k = min(subs, int(mask.sum()))
        if k >= 2:
            sl = KMeans(n_clusters=k, n_init=3, random_state=seed).fit_predict(X[mask])
        else:
            sl = np.zeros(int(mask.sum()), dtype=int)
        sub_used = {nm}
        for s in range(sl.max() + 1):
            smask = np.zeros(len(idx), dtype=bool)
            smask[np.flatnonzero(mask)[sl == s]] = True
            snm = name(idx[smask], sub_used)
            sub_used.add(snm)
            l2[smask] = len(sub_info)
            sub_info.append({"name": snm, "area": a, "xy": xy[smask].mean(axis=0).tolist()})
    return {"version": VERSION, "idx": idx.tolist(), "xy": xy.round(4).tolist(),
            "area": l1.tolist(), "sub": l2.tolist(), "areas": area_info, "subs": sub_info}


class Atlas:
    """Convenient access to a built map for one catalogue."""

    def __init__(self, cat: Catalogue, data: dict):
        self.cat = cat
        self.idx = np.array(data["idx"])
        self.xy = np.array(data["xy"])
        self.area = np.array(data["area"])
        self.sub = np.array(data["sub"])
        self.areas = data["areas"]
        self.subs = data["subs"]
        self.row = {int(i): r for r, i in enumerate(self.idx)}
        self.lo, self.hi = self.xy.min(axis=0), self.xy.max(axis=0)

    def _nearest_rows(self, i: int, k: int = 5) -> np.ndarray:
        return np.argsort(-(self.cat.M[self.idx] @ self.cat.M[i]))[:k]

    def pos(self, items: list[int]) -> np.ndarray:
        """Map position of any artists (unmapped ones sit among their nearest mapped neighbours)."""
        out = []
        for i in items:
            r = self.row.get(i)
            out.append(self.xy[r] if r is not None else self.xy[self._nearest_rows(i)].mean(axis=0))
        return np.array(out, dtype=float).reshape(-1, 2)

    def area_of(self, i: int) -> int:
        r = self.row.get(i)
        if r is not None:
            return int(self.area[r])
        return int(Counter(self.area[self._nearest_rows(i)]).most_common(1)[0][0])

    # ------------------------------------------------------------- views ----
    def domain(self, view: dict, liked: list[int]) -> tuple[list[float], list[float]]:
        """x and y ranges for a view: world, area, near (around a point) or territory."""
        level = view.get("level", "world")
        span = self.hi - self.lo
        if level == "area":
            pts = self.xy[self.area == view["area"]]
            lo, hi = pts.min(axis=0), pts.max(axis=0)
        elif level == "near":
            c = np.array(view["center"])
            r = span * 0.13
            lo, hi = c - r, c + r
        elif level == "territory" and liked:
            pts = self.pos(liked)
            lo, hi = pts.min(axis=0), pts.max(axis=0)
            pad = np.maximum(span * 0.08 - (hi - lo) / 2, 0)
            lo, hi = lo - pad, hi + pad
        else:
            lo, hi = self.lo.copy(), self.hi.copy()
        pad = (hi - lo) * 0.08 + 1e-6
        return [float(lo[0] - pad[0]), float(hi[0] + pad[0])], [float(lo[1] - pad[1]), float(hi[1] + pad[1])]

    def labels(self, view: dict, dx: list[float], dy: list[float], *, likes: list[int], recs: list[int],
               selected: list[int], width_px: int = 760, height_px: int = 560,
               max_names: int = 22) -> list[dict]:
        """Non-overlapping text labels for a view.

        kind: area | sub | sel | like | rec | artist. Labels are placed in priority order
        (selected, likes, recommendations, areas, popular artists); each tries a few positions
        around its point and is dropped if all of them would overlap a label already placed.
        """
        level = view.get("level", "world")
        sx = width_px / (dx[1] - dx[0])                 # pixels per data unit
        sy = height_px / (dy[1] - dy[0])
        inside = lambda p: dx[0] <= p[0] <= dx[1] and dy[0] <= p[1] <= dy[1]  # noqa: E731
        size = {"area": 15, "sub": 13, "sel": 13, "like": 12, "rec": 12, "artist": 11}
        placed: list[tuple[float, float, float, float]] = []
        out: list[dict] = []

        def try_place(x: float, y: float, text: str, kind: str, offsets) -> bool:
            w = len(text) * size[kind] * 0.62 + 6       # rough text box in pixels
            h = size[kind] + 4
            px, py = (x - dx[0]) * sx, (dy[1] - y) * sy
            for ox, oy in offsets:
                cx, cy = px + ox, py + oy
                box = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
                if box[0] < 0 or box[2] > width_px or box[1] < 0 or box[3] > height_px:
                    continue
                if any(not (box[2] < b[0] or box[0] > b[2] or box[3] < b[1] or box[1] > b[3]) for b in placed):
                    continue
                placed.append(box)
                out.append({"x": dx[0] + cx / sx, "y": dy[1] - cy / sy, "text": text, "kind": kind})
                return True
            return False

        near_pt = [(0, -14), (0, 14), (0, -28), (0, 28)]
        point = lambda w: near_pt + [(w, -12), (-w, -12), (w, 12), (-w, 12)]  # noqa: E731
        centre = [(0, 0), (0, -18), (0, 18)]

        artist_groups = [(selected, "sel"), (likes, "like"), (recs, "rec")] if level != "world" else \
            [(selected, "sel"), (likes, "like")]
        seen = set()
        for group, kind in artist_groups:
            for i, p in zip(group, self.pos(group)):
                if i not in seen and inside(p):
                    seen.add(i)
                    name = self.cat.names[i]
                    try_place(p[0], p[1], name, kind, point(len(name) * size[kind] * 0.35 + 10))
        if level == "world":
            for a in self.areas:
                if a["name"]:
                    try_place(a["xy"][0], a["xy"][1], a["name"].upper(), "area", centre)
            return out
        for s in self.subs:
            if s["name"] and inside(s["xy"]) and (level != "area" or s["area"] == view["area"]):
                try_place(s["xy"][0], s["xy"][1], s["name"], "sub", centre)
        if level in ("near", "territory"):
            vis = [r for r in range(len(self.idx)) if inside(self.xy[r]) and int(self.idx[r]) not in seen]
            vis.sort(key=lambda r: -self.cat.popularity[self.idx[r]])
            for r in vis[: max_names * 2]:
                name = self.cat.names[int(self.idx[r])]
                if try_place(self.xy[r][0], self.xy[r][1], name, "artist", near_pt[:2]):
                    max_names -= 1
                    if max_names <= 0:
                        break
        return out

    def breadcrumb(self, view: dict) -> str:
        level = view.get("level", "world")
        if level == "world":
            return "World"
        if level == "territory":
            return "World › Your territory"
        a = self.areas[view["area"]]["name"]
        return f"World › {a}" + (f" › {view.get('name', 'neighbourhood')}" if level == "near" else "")
