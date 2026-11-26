"""Polite, cached HTTP fetcher shared by all collection scripts.

- One request at a time, with a per-host minimum interval.
- Every response is cached on disk, so re-running a script never re-hits a site.
- A generic User-Agent (no personal contact details).
"""
from __future__ import annotations

import hashlib
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "raw" / "cache"
UA = "npb-mlb-projector/0.1 (stats research script; low-volume)"

# Minimum seconds between requests, per host.
MIN_INTERVAL = {
    "npb.jp": 6.0,
    "ja.wikipedia.org": 2.0,
    "en.wikipedia.org": 2.0,
    "www.retrosheet.org": 3.0,
}
_last: dict[str, float] = {}


def _cache_path(url: str) -> Path:
    host = urllib.parse.urlparse(url).netloc
    h = hashlib.sha1(url.encode()).hexdigest()[:16]
    tail = Path(urllib.parse.urlparse(url).path).name or "index"
    tail = tail[-60:]
    return CACHE / host / f"{h}_{tail}"


def fetch(url: str, *, binary: bool = False, refresh: bool = False, retries: int = 4):
    """Return the body of `url` (str, or bytes if binary). Cached on disk."""
    p = _cache_path(url)
    if p.exists() and not refresh:
        data = p.read_bytes()
        return data if binary else data.decode("utf-8", errors="replace")
    host = urllib.parse.urlparse(url).netloc
    wait = MIN_INTERVAL.get(host, 5.0) - (time.time() - _last.get(host, 0))
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    delay = 10.0
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
            break
        except urllib.error.HTTPError as e:
            _last[host] = time.time()
            if e.code == 404:
                raise
            if e.code in (429, 503) and attempt < retries - 1:
                time.sleep(delay)
                delay *= 2
                continue
            raise
    _last[host] = time.time()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return data if binary else data.decode("utf-8", errors="replace")


def wiki_raw(title: str, lang: str = "ja") -> str:
    q = urllib.parse.quote(title)
    return fetch(f"https://{lang}.wikipedia.org/w/index.php?title={q}&action=raw")
