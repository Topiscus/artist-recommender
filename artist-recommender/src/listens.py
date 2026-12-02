"""Getting listening data.

Training data: MLHD+ (MetaBrainz), real listening histories, one file per user.
  Each archive is ~15 GB, but it is an uncompressed tar of small per-user files,
  so it is STREAMED: we read users one by one, keep only artist play counts,
  and stop after `max_users`. Only the part actually read is downloaded.
  Each user file: zstd-compressed lines of
      timestamp <TAB> artist_mbid[,artist_mbid...] <TAB> release_mbid <TAB> recording_mbid

Artist names, tags and links are fetched later from the ListenBrainz API
(see src/sources/listenbrainz.py and the `enrich` step).
"""
from __future__ import annotations

import gzip
import io
import json
import sys
import tarfile
import time
from collections import Counter
from pathlib import Path
from typing import Iterator

import requests

MLHD_URL = "https://data.metabrainz.org/pub/musicbrainz/listenbrainz/mlhd/mlhdplus-complete-0.tar"


def _zstd():
    try:
        import zstandard
    except ImportError:
        sys.exit("The 'zstandard' package is missing. Run: pip install -r requirements.txt")
    return zstandard


# ---------------------------------------------------------------- MLHD+ stream
class _Counting(io.RawIOBase):
    """Wraps a stream and counts bytes read (for progress output)."""
    def __init__(self, raw):
        self.raw, self.n = raw, 0

    def readable(self):
        return True

    def readinto(self, b):
        data = self.raw.read(len(b))
        n = len(data)
        b[:n] = data
        self.n += n
        return n


def _open_source(source: str):
    """An HTTP URL is streamed; a local path is opened directly (used by the demo)."""
    if source.startswith("http"):
        r = requests.get(source, stream=True, timeout=60)
        r.raise_for_status()
        r.raw.decode_content = True
        return r, _Counting(r.raw)
    fh = open(source, "rb")
    return fh, _Counting(fh)


def _user_artists(name: str, data: bytes) -> Counter:
    if name.endswith(".zst"):
        data = _zstd().ZstdDecompressor().stream_reader(io.BytesIO(data)).read()
    counts = Counter()
    for line in data.decode("utf-8", errors="replace").splitlines():
        parts = line.split("\t")
        if len(parts) < 2 or not parts[1]:
            continue
        for mbid in {m.strip() for m in parts[1].split(",") if m.strip()}:
            counts[mbid] += 1
    return counts


def stream_mlhd(source: str, out: Path, max_users: int) -> int:
    """Read up to max_users listening histories; write {user: {artist_mbid: plays}} as gzipped JSON lines."""
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".part")
    resp, counted = _open_source(source)
    n_users, t0, last = 0, time.time(), 0.0
    print(f"Streaming listening histories from {source.rsplit('/', 1)[-1]}")
    print(f"Reading up to {max_users:,} users. Ctrl+C stops early and keeps what was read.")
    try:
        with gzip.open(tmp, "wt", encoding="utf-8") as fout, \
                tarfile.open(fileobj=io.BufferedReader(counted, 1 << 20), mode="r|") as tf:
            for m in tf:
                if not m.isfile():
                    continue
                f = tf.extractfile(m)
                if f is None:
                    continue
                counts = _user_artists(m.name, f.read())
                if len(counts) < 3:
                    continue
                user = m.name.rsplit("/", 1)[-1].split(".")[0]
                fout.write(json.dumps({"u": user, "a": counts}) + "\n")
                n_users += 1
                if time.time() - last > 3:
                    print(f"  {n_users:,} users  ({counted.n / 1e6:,.0f} MB read, "
                          f"{time.time() - t0:.0f} s)", flush=True)
                    last = time.time()
                if n_users >= max_users:
                    break
    except KeyboardInterrupt:
        print("\nStopped early; keeping the users read so far.")
    finally:
        resp.close()
    if n_users == 0:
        tmp.unlink(missing_ok=True)
        sys.exit("No listening histories were read.")
    tmp.replace(out)
    print(f"Saved {n_users:,} users to {out.name} ({counted.n / 1e6:,.0f} MB streamed).")
    return n_users


def iter_user_counts(path: Path) -> Iterator[tuple[str, dict[str, int]]]:
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            yield rec["u"], rec["a"]
