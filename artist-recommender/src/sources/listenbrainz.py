"""ListenBrainz API: free, no key needed.

Used for:
  * artist metadata: MusicBrainz community tags, type/area/year (to tell
    same-name artists apart), and links such as the official YouTube channel
  * artist popularity: how many ListenBrainz users listen to each artist
  * importing a ListenBrainz user's top artists into the app

ListenBrainz asks clients to make about one call per second. A personal
token (optional, LISTENBRAINZ_TOKEN in .env, from listenbrainz.org/settings)
may give higher limits.
"""
from __future__ import annotations

import os
import time

import requests
from dotenv import load_dotenv

load_dotenv()
API = "https://api.listenbrainz.org/1"
BATCH = 25
_session = requests.Session()
_session.headers["User-Agent"] = (
    f"ArtistRecommenderPrototype/0.2 ( {os.getenv('CONTACT') or 'local prototype'} )"
)
if os.getenv("LISTENBRAINZ_TOKEN"):
    _session.headers["Authorization"] = f"Token {os.getenv('LISTENBRAINZ_TOKEN')}"
_last = 0.0
MIN_INTERVAL = 1.0


def _request(method: str, path: str, **kw):
    global _last
    for attempt in range(5):
        wait = MIN_INTERVAL - (time.time() - _last)
        if wait > 0:
            time.sleep(wait)
        try:
            r = _session.request(method, API + path, timeout=30, **kw)
        except requests.RequestException:
            time.sleep(3 * (attempt + 1))
            continue
        _last = time.time()
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(float(r.headers.get("X-RateLimit-Reset-In", 3 * (attempt + 1))) + 0.5)
            continue
        if r.headers.get("X-RateLimit-Remaining") == "0":
            time.sleep(float(r.headers.get("X-RateLimit-Reset-In", 1)) + 0.2)
        r.raise_for_status()
        return r.json() if r.content else None
    raise RuntimeError(f"ListenBrainz {path} failed repeatedly")


def _norm_tag(t: str) -> str:
    return " ".join(t.lower().replace("-", " ").replace("_", " ").split())


def _entries(data):
    """The metadata endpoint may answer with a list or a dict keyed by MBID; accept both."""
    if isinstance(data, dict):
        for key, obj in data.items():
            if isinstance(obj, dict):
                yield key, obj
    elif isinstance(data, list):
        for obj in data:
            if isinstance(obj, dict):
                yield obj.get("artist_mbid") or obj.get("mbid"), obj


def parse_artist(obj: dict, key: str | None = None, max_tags: int = 8) -> tuple[str, dict] | None:
    """Normalise one artist record from the ListenBrainz metadata API.

    Returns (mbid, {"name", "tags", "description", "youtube"}).
    """
    art = obj.get("artist_data") or obj.get("artist")
    art = art if isinstance(art, dict) else obj
    mbid = obj.get("artist_mbid") or art.get("artist_mbid") or art.get("mbid") or key
    if not mbid:
        return None
    tag_src = obj.get("tag_data") or obj.get("tag") or art.get("tag") or {}
    tag_list = tag_src.get("artist") if isinstance(tag_src, dict) else tag_src
    tag_list = sorted((t for t in (tag_list or []) if isinstance(t, dict) and t.get("tag")),
                      key=lambda t: -(t.get("count") or 0))
    tags, seen = [], set()
    for t in tag_list:
        name = _norm_tag(t["tag"])
        if name and name not in seen:
            seen.add(name)
            tags.append(name)
    year = art.get("begin_year")
    bits = [art.get("type"), art.get("area"), str(year) if year else None]
    youtube = None
    for kind, url in (art.get("rels") or obj.get("rels") or {}).items():
        if isinstance(url, str) and "youtube.com" in url:
            youtube = url
            if "youtube" in kind.lower():
                break
    return mbid, {"name": art.get("name") or obj.get("name"), "tags": tags[:max_tags],
                  "description": ", ".join(b for b in bits if b) or None, "youtube": youtube}


def artist_metadata(mbids: list[str]) -> dict[str, dict]:
    """{mbid: {"name", "tags", "description", "youtube"}} for one batch, from the API."""
    data = _request("GET", "/metadata/artist/",
                    params={"artist_mbids": ",".join(mbids), "inc": "artist tag"})
    out = {}
    for key, obj in _entries(data):
        parsed = parse_artist(obj, key)
        if parsed:
            out[parsed[0]] = parsed[1]
    return out


def artist_popularity(mbids: list[str]) -> dict[str, int | None]:
    """{mbid: number of ListenBrainz users who listened to the artist}."""
    data = _request("POST", "/popularity/artist", json={"artist_mbids": mbids})
    out = {}
    for row in data or []:
        if isinstance(row, dict) and row.get("artist_mbid"):
            out[row["artist_mbid"]] = row.get("total_user_count")
    return out


def user_top_artists(user: str, count: int = 50) -> list[tuple[str, str]]:
    """[(name, mbid)] of a ListenBrainz user's all-time top artists."""
    data = _request("GET", f"/stats/user/{user}/artists", params={"range": "all_time", "count": count})
    artists = ((data or {}).get("payload") or {}).get("artists") or []
    out = []
    for a in artists:
        mbids = a.get("artist_mbids") or ([a["artist_mbid"]] if a.get("artist_mbid") else [])
        out.append((a.get("artist_name", ""), mbids[0] if mbids else ""))
    return out
