"""Extra features built on the finished catalogue only (no retraining).

Everything here works on the artist vectors, tags, listener counts and
descriptions already stored in artists.sqlite.
"""
from __future__ import annotations

import math
from collections import Counter

import numpy as np

from .catalogue import Catalogue, normalise
from .recommend import mmr_select, popularity_adjust, score_catalogue


# ------------------------------------------------------------ helpers --------
def popularity_percentile(cat: Catalogue) -> np.ndarray:
    """0 = least listened, 100 = most listened."""
    order = np.argsort(np.argsort(cat.popularity))
    return 100.0 * order / max(1, cat.size - 1)


def tag_counts(cat: Catalogue, idx: list[int]) -> Counter:
    return Counter(t for i in idx for t in cat.tags[i])


def common_tags(cat: Catalogue, top: int = 60, min_artists: int = 5) -> list[str]:
    """Tags that enough artists share to be useful for steering and filters."""
    c = tag_counts(cat, list(range(cat.size)))
    return [t for t, n in c.most_common(top) if n >= min_artists]


# ------------------------------------------------------------ filters --------
def filter_mask(cat: Catalogue, areas: list[str], decades: list[int], kind: str) -> np.ndarray:
    """True = allowed. Empty selections mean 'no restriction'."""
    ok = np.ones(cat.size, dtype=bool)
    if areas:
        allowed = set(areas)
        ok &= np.array([a in allowed for a in cat.areas])
    if decades:
        dec = (cat.years // 10) * 10
        ok &= np.isin(dec, decades) & (cat.years > 0)
    if kind == "Solo artists":
        ok &= np.array([k == "Person" for k in cat.kinds])
    elif kind == "Bands and groups":
        ok &= np.array([k is not None and k != "Person" for k in cat.kinds])
    return ok


def areas_by_count(cat: Catalogue, min_artists: int = 3) -> list[str]:
    c = Counter(a for a in cat.areas if a)
    return [a for a, n in c.most_common() if n >= min_artists]


def decades_present(cat: Catalogue) -> list[int]:
    return sorted({int(y // 10 * 10) for y in cat.years if y > 1900})


# ------------------------------------------------------------ steering -------
def tag_direction(cat: Catalogue, tag: str) -> np.ndarray | None:
    """Direction in the vector space that points from 'average artist' toward this tag."""
    has = np.array([tag in t for t in cat.tags])
    if has.sum() < 3:
        return None
    d = cat.M[has].mean(axis=0) - cat.M.mean(axis=0)
    n = np.linalg.norm(d)
    return d / n if n > 0 else None


def steer(cat: Catalogue, scores: np.ndarray, more: list[str], less: list[str],
          strength: float = 0.15) -> np.ndarray:
    for tags, sign in ((more, 1), (less, -1)):
        for t in tags:
            d = tag_direction(cat, t)
            if d is not None:
                scores = scores + sign * strength * (cat.M @ d)
    return scores


# ------------------------------------------------------------ discovery ------
MODES = {
    "Safe bets": "Close matches to what you like",
    "Deep cuts": "Close matches that few people listen to",
    "Wildcards": "Further afield, still connected to your taste",
}


def discover(cat: Catalogue, liked: list[int], disliked: list[int], *, mode: str, n: int,
             penalty: float, niche: float, variety: float, more: list[str], less: list[str],
             allowed: np.ndarray) -> list[int]:
    scores = score_catalogue(cat.M, liked, disliked, penalty)
    scores = steer(cat, scores, more, less)
    exclude = set(liked) | set(disliked) | set(np.flatnonzero(~allowed).tolist())
    if mode == "Safe bets":
        scores = popularity_adjust(scores, cat.popularity, niche)
        return mmr_select(cat.M, scores, n, 1.0 - variety, exclude)
    if mode == "Deep cuts":
        pct = popularity_percentile(cat)
        exclude |= set(np.flatnonzero(pct > 40).tolist())        # bottom 40% by listeners only
        return mmr_select(cat.M, scores, n, 1.0 - variety, exclude)
    # Wildcards: skip the closest matches, then pick a very varied set from the next band.
    ranked = [int(i) for i in np.argsort(-scores) if int(i) not in exclude]
    near = set(ranked[: max(30, cat.size // 100)])
    return mmr_select(cat.M, scores, n, 0.6, exclude | near, pool_size=max(150, 6 * n))


def surprise_seeds(cat: Catalogue, rng: np.random.Generator, k: int = 3) -> list[int]:
    """A random popular artist plus its nearest neighbours: an instant starting point."""
    top = np.argsort(-cat.popularity)[: max(50, cat.size // 20)]
    start = int(rng.choice(top))
    sims = cat.M @ cat.M[start]
    sims[start] = -1
    return [start] + [int(i) for i in np.argsort(-sims)[: k - 1]]


def starting_points(cat: Catalogue, groups: int = 6, per_group: int = 4,
                    seed: int = 0) -> list[tuple[str, list[int]]]:
    """Popular artists from different corners of the taste space, for the start screen."""
    from sklearn.cluster import KMeans

    top = np.argsort(-cat.popularity)[: max(120, min(600, cat.size // 10))]
    labels = KMeans(n_clusters=min(groups, len(top)), n_init=4, random_state=seed).fit_predict(cat.M[top])
    df = Counter(t for i in top for t in set(cat.tags[i]))
    out = []
    for c in range(labels.max() + 1):
        members = [int(i) for i in top[labels == c]][:per_group]       # already most popular first
        cnt = Counter(t for i in top[labels == c] for t in cat.tags[i])
        name = max(cnt, key=lambda t: cnt[t] * math.log(1 + len(top) / df[t]), default="") if cnt else ""
        out.append((name or "mixed", members))
    return sorted(out, key=lambda g: -cat.popularity[g[1][0]])


# ------------------------------------------------------------ explanations ---
def describe(cat: Catalogue, i: int) -> str:
    """'Group from Finland, since 1999'"""
    kind = {"Person": "Solo artist", "Group": "Group"}.get(cat.kinds[i] or "", cat.kinds[i] or "Artist")
    bits = kind
    if cat.areas[i]:
        bits += f" from {cat.areas[i]}"
    if cat.years[i]:
        bits += f", since {cat.years[i]}"
    return bits


def reason(cat: Catalogue, i: int, liked: list[int]) -> str:
    sims = cat.M[liked] @ cat.M[i]
    j = liked[int(np.argmax(sims))]
    shared = [t for t in cat.tags[i] if t in set(cat.tags[j])][:2]
    s = f"Close to {cat.names[j]}"
    if shared:
        s += " (both " + " and ".join(shared) + ")"
    return s


# ------------------------------------------------------------ identity -------
def identity(cat: Catalogue, liked: list[int], idf: dict[str, float]) -> dict | None:
    if len(liked) < 2:
        return None
    counts = tag_counts(cat, liked)
    ranked = sorted(((c * idf.get(t, 1.0), t) for t, c in counts.items()), reverse=True)
    top_tags = [t for _, t in ranked[:5]]

    pct = popularity_percentile(cat)
    mainstream = float(np.mean(pct[liked]))                    # 0..100

    V = cat.M[liked]
    pair = (V @ V.T)[np.triu_indices(len(liked), 1)]
    rng = np.random.default_rng(0)
    rand = rng.choice(cat.size, size=(200, 2))
    baseline = float(np.mean(np.sum(cat.M[rand[:, 0]] * cat.M[rand[:, 1]], axis=1)))
    spread = float(np.clip((1 - pair.mean()) / max(1e-6, 1 - baseline), 0, 1.5)) * 100 / 1.5

    years = cat.years[liked]
    years = years[years > 0]
    era = f"{int(np.median(years) // 10 * 10)}s" if len(years) else None
    places = [a for a, _ in Counter(cat.areas[i] for i in liked if cat.areas[i]).most_common(3)]
    kinds = [cat.kinds[i] for i in liked if cat.kinds[i]]
    solo_share = (sum(k == "Person" for k in kinds) / len(kinds)) if kinds else None

    if mainstream >= 75:
        adj = "Chart-savvy"
    elif mainstream <= 35:
        adj = "Crate-digging"
    elif spread >= 60:
        adj = "Restless"
    else:
        adj = "Devoted"
    noun = "explorer" if spread >= 60 else "loyalist" if spread <= 30 else "listener"
    title = f"{adj} {top_tags[0]} {noun}" if top_tags else f"{adj} {noun}"
    return {"title": title[0].upper() + title[1:], "tags": top_tags, "mainstream": mainstream,
            "eclectic": spread, "era": era, "places": places, "solo_share": solo_share}


# ------------------------------------------------------------ journeys -------
def journey(cat: Catalogue, a: int, b: int, steps: int = 6, popular_bias: float = 0.03) -> list[int]:
    """A chain of artists that moves gradually from artist a to artist b."""
    used, path = {a, b}, [a]
    lp = np.log1p(cat.popularity)
    lp = (lp - lp.mean()) / (lp.std() + 1e-9)
    for t in np.linspace(0, 1, steps + 2)[1:-1]:
        target = normalise((1 - t) * cat.M[a] + t * cat.M[b])
        score = cat.M @ target + 0.5 * (cat.M @ cat.M[path[-1]]) + popular_bias * lp
        for i in np.argsort(-score):
            if int(i) not in used:
                path.append(int(i))
                used.add(int(i))
                break
    return path + [b]


# ------------------------------------------------------------ taste map ------
def build_map(cat: Catalogue, n_points: int = 2500, clusters: int = 12, seed: int = 0) -> dict:
    """2D layout of the most-listened artists + labelled clusters. Takes ~10-40 s once."""
    from sklearn.cluster import KMeans
    from sklearn.decomposition import PCA
    from sklearn.manifold import TSNE

    idx = np.argsort(-cat.popularity)[: min(n_points, cat.size)]
    X = cat.M[idx]
    Xp = PCA(n_components=min(50, X.shape[1], len(idx) - 1), random_state=seed).fit_transform(X)
    xy = TSNE(n_components=2, init="pca", perplexity=min(30, max(5, len(idx) // 50)),
              random_state=seed).fit_transform(Xp)
    xy = (xy - xy.mean(axis=0)) / (xy.std(axis=0) + 1e-9)
    labels = KMeans(n_clusters=min(clusters, len(idx)), n_init=4, random_state=seed).fit_predict(X)

    df = Counter(t for i in idx for t in set(cat.tags[i]))
    names = []
    for c in range(labels.max() + 1):
        members = idx[labels == c]
        cnt = Counter(t for i in members for t in cat.tags[i])
        best = max(cnt, key=lambda t: cnt[t] * math.log(len(idx) / df[t]), default=None) if cnt else None
        names.append((best or "", xy[labels == c].mean(axis=0).tolist()))
    return {"idx": idx.tolist(), "xy": xy.tolist(), "clusters": names}


def place_on_map(cat: Catalogue, m: dict, items: list[int], k: int = 5) -> np.ndarray:
    """Positions for any artists: their own if mapped, else the average of their nearest mapped ones."""
    idx = np.array(m["idx"])
    xy = np.array(m["xy"])
    pos = {int(i): p for i, p in zip(idx, xy)}
    out = []
    for i in items:
        if i in pos:
            out.append(pos[i])
        else:
            near = np.argsort(-(cat.M[idx] @ cat.M[i]))[:k]
            out.append(xy[near].mean(axis=0))
    return np.array(out).reshape(-1, 2)
