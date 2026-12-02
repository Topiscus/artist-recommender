"""Learning artist vectors.

Listening embeddings (the core model)
  1. Binary user x artist matrix X (did this user play this artist?)
  2. Co-occurrence C = X^T X: how many users play both artist i and artist j
  3. PPMI: keep only pairs that co-occur MORE than their popularity alone
     would predict (stops every artist looking similar to the biggest stars)
  4. Truncated SVD compresses the PPMI matrix to `dim` numbers per artist
This is the classic count-based counterpart of word2vec: artists are "words",
a user's listening history is the "context".

Tag embeddings: TF-IDF over MusicBrainz community tags, compressed with SVD.
Hybrid: both combined, so artists with little listening data still get a
sensible position from their tags.
"""
from __future__ import annotations

import numpy as np
from scipy import sparse

from .catalogue import normalise


def ppmi_svd(X: sparse.csr_matrix, dim: int = 128, alpha: float = 0.75, seed: int = 0) -> np.ndarray:
    from sklearn.utils.extmath import randomized_svd

    X = X.astype(np.float64)
    C = (X.T @ X).tocsr()
    C.setdiag(0)
    C.eliminate_zeros()
    row = np.asarray(C.sum(axis=1)).ravel()
    col = np.asarray(C.sum(axis=0)).ravel() ** alpha     # context smoothing
    col_p = col / col.sum()
    C = C.tocoo()
    # PMI(i,j) = log P(j|i) - log P_alpha(j)
    pmi = np.log(C.data) - np.log(row[C.row]) - np.log(col_p[C.col])
    keep = pmi > 0
    P = sparse.csr_matrix((pmi[keep], (C.row[keep], C.col[keep])), shape=C.shape)

    k = max(2, min(dim, P.shape[0] - 2))
    U, S, _ = randomized_svd(P, n_components=k, n_iter=7, random_state=seed)
    return normalise(U * np.sqrt(S))


def tag_vectors(tag_lists: list[list[str]], dim: int = 64) -> np.ndarray:
    """TF-IDF + SVD over tags. Artists without tags get a zero row."""
    from sklearn.decomposition import TruncatedSVD
    from sklearn.feature_extraction.text import TfidfVectorizer

    n = len(tag_lists)
    if sum(bool(t) for t in tag_lists) < 10:
        return np.zeros((n, 0), dtype=np.float32)
    try:
        T = TfidfVectorizer(analyzer=_identity, min_df=2).fit_transform(tag_lists)
    except ValueError:                       # empty vocabulary
        return np.zeros((n, 0), dtype=np.float32)
    k = min(dim, T.shape[1] - 1)
    if k < 2:
        return np.zeros((n, 0), dtype=np.float32)
    Z = TruncatedSVD(n_components=k, random_state=0).fit_transform(T)
    Z[np.asarray(T.sum(axis=1)).ravel() == 0] = 0
    return normalise(Z) * (np.linalg.norm(Z, axis=1, keepdims=True) > 0)


def _identity(x):
    return x


def hybrid(listen: np.ndarray, tags: np.ndarray, listeners: np.ndarray,
           strong: int = 20, w_strong: float = 0.8, w_weak: float = 0.5) -> np.ndarray:
    """Concatenate weighted parts; cosine of the result = w*cos_listen + (1-w)*cos_tags.

    Artists with few listeners in the data lean more on their tags.
    """
    if tags.shape[1] == 0:
        return normalise(listen)
    w = np.where(listeners >= strong, w_strong, w_weak).astype(np.float32)[:, None]
    has_tags = (np.linalg.norm(tags, axis=1, keepdims=True) > 0)
    w = np.where(has_tags, w, 1.0)
    return normalise(np.hstack([np.sqrt(w) * listen, np.sqrt(1 - w) * tags]))
