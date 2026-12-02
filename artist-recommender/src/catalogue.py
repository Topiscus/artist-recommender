"""The catalogue: one SQLite file holding every artist's metadata and vectors.

Columns
  listen_vec  embedding learned from listening data (written by `train`)
  vec         final vector the app uses: listening + tags combined (rewritten by `enrich`)
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

SCHEMA = """
CREATE TABLE IF NOT EXISTS artists (
    idx              INTEGER PRIMARY KEY,
    mbid             TEXT UNIQUE NOT NULL,
    name             TEXT NOT NULL,
    disambiguation   TEXT,
    lb_listeners     INTEGER NOT NULL DEFAULT 0,   -- distinct users in the training data
    listeners        INTEGER,                       -- all ListenBrainz users (from the API)
    tags             TEXT,                          -- JSON list (MusicBrainz community tags)
    meta_done        INTEGER NOT NULL DEFAULT 0,
    youtube          TEXT,
    listen_vec       BLOB NOT NULL,
    vec              BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""


def to_blob(v: np.ndarray) -> bytes:
    return np.asarray(v, dtype=np.float32).tobytes()


def from_blob(b: bytes) -> np.ndarray:
    return np.frombuffer(b, dtype=np.float32)


def normalise(m: np.ndarray) -> np.ndarray:
    m = np.asarray(m, dtype=np.float32)
    n = np.linalg.norm(m, axis=-1, keepdims=True)
    return m / np.clip(n, 1e-12, None)


def connect(path: Path | str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    return conn


def create_fresh(path: Path | str) -> sqlite3.Connection:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    return connect(path)


def set_meta(conn, key: str, value) -> None:
    conn.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (key, json.dumps(value)))
    conn.commit()


def get_meta(conn, key: str, default=None):
    row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return json.loads(row[0]) if row else default


@dataclass
class Catalogue:
    """Everything the app needs, loaded into memory once."""
    mbids: list[str]
    names: list[str]
    labels: list[str]            # unique display names for the pickers
    tags: list[list[str]]
    popularity: np.ndarray       # all ListenBrainz listeners if known, else listeners in the training data
    pop_is_global: np.ndarray    # True where popularity comes from the ListenBrainz API
    youtube: list[str | None]
    descriptions: list[str | None]
    kinds: list[str | None]      # "Person", "Group", ... (from the description)
    areas: list[str | None]      # country or area
    years: np.ndarray            # start year, 0 if unknown
    M: np.ndarray                # (n_artists, dim), L2-normalised
    meta: dict

    @property
    def size(self) -> int:
        return len(self.mbids)


def load(path: Path | str) -> Catalogue:
    conn = connect(path)
    rows = conn.execute(
        "SELECT mbid, name, disambiguation, lb_listeners, listeners, tags, youtube, vec "
        "FROM artists WHERE name NOT LIKE 'Unknown artist %' ORDER BY idx"
    ).fetchall()
    meta = {k: json.loads(v) for k, v in conn.execute("SELECT key, value FROM meta")}
    conn.close()

    names = [r[1] for r in rows]
    lower_counts: dict[str, int] = {}
    for n in names:
        lower_counts[n.lower()] = lower_counts.get(n.lower(), 0) + 1
    labels, seen = [], set()
    for r in rows:
        label = r[1]
        if lower_counts[r[1].lower()] > 1:
            label = f"{r[1]} ({r[2]})" if r[2] else f"{r[1]} ({r[0][:8]})"
        if label in seen:
            label = f"{label} [{r[0][:6]}]"
        seen.add(label)
        labels.append(label)

    parsed = [parse_description(r[2]) for r in rows]
    pop = np.array([r[4] if r[4] else r[3] for r in rows], dtype=np.float64)
    M = normalise(np.vstack([from_blob(r[7]) for r in rows])) if rows else np.zeros((0, 0), np.float32)
    return Catalogue(
        mbids=[r[0] for r in rows], names=names, labels=labels,
        tags=[json.loads(r[5]) if r[5] else [] for r in rows],
        popularity=pop, pop_is_global=np.array([bool(r[4]) for r in rows]),
        youtube=[r[6] for r in rows], descriptions=[r[2] for r in rows],
        kinds=[p[0] for p in parsed], areas=[p[1] for p in parsed],
        years=np.array([p[2] or 0 for p in parsed], dtype=np.int32), M=M, meta=meta,
    )


KINDS = {"person", "group", "orchestra", "choir", "character", "other"}


def parse_description(desc: str | None) -> tuple[str | None, str | None, int | None]:
    """'Group, Finland, 1999' -> ('Group', 'Finland', 1999). Parts may be missing."""
    kind = area = year = None
    if not desc:
        return kind, area, year
    for part in (p.strip() for p in desc.split(",")):
        if part.isdigit() and len(part) == 4:
            year = int(part)
        elif part.lower() in KINDS and kind is None:
            kind = part
        elif part and area is None:
            area = part
    return kind, area, year
