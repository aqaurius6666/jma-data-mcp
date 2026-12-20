"""Shared access to JMA's public bosai JSON files (https://www.jma.go.jp/bosai/).

The earthquake, tsunami, volcano and active-warning tools read these files. Responses are cached
in memory for a short time per kind of file, and the cache is bounded: expired entries are dropped
on every insert and at most ``CACHE_MAX_ENTRIES`` are kept, so a long-running server cannot grow
without limit (individual bulletins are cached per file name).
"""

import json
import re
import unicodedata
from time import monotonic
from typing import Any

import httpx

from . import __version__
from .public_files import fetch_public_file

BOSAI_BASE = "https://www.jma.go.jp/bosai/"
MAX_BYTES = 8 * 1024 * 1024
CACHE_MAX_ENTRIES = 128
USER_AGENT = f"jma-data-mcp/{__version__} (+https://github.com/koizumikento/jma-data-mcp)"

# Seconds. Lists change within minutes; a published bulletin file never changes.
TTL_CONSTANT = 24 * 3600
TTL_LIST = 60
TTL_WARNING = 120
TTL_VOLCANO = 300
TTL_BULLETIN = 24 * 3600

_cache: dict[str, tuple[float, Any]] = {}


async def fetch_bosai_json(path: str, ttl: float) -> Any:
    """GET a JSON document below the bosai base URL, cached for ``ttl`` seconds."""
    url = BOSAI_BASE + path
    hit = _cache.get(url)
    if hit and hit[0] > monotonic():
        return hit[1]
    try:
        raw = await fetch_public_file(url, MAX_BYTES, {"User-Agent": USER_AGENT, "Accept": "application/json"})
    except httpx.HTTPStatusError as exc:
        raise ValueError(f"JMA returned HTTP {exc.response.status_code} for {path}") from exc
    except httpx.HTTPError as exc:
        raise ValueError(f"Could not reach JMA for {path}: {type(exc).__name__}") from exc
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise ValueError(f"JMA returned a non-JSON response for {path}") from exc
    if not isinstance(data, (dict, list)):
        raise ValueError(f"Unexpected JMA response shape for {path}")
    now = monotonic()
    for key in [key for key, (expires, _) in _cache.items() if expires <= now]:
        del _cache[key]
    while len(_cache) >= CACHE_MAX_ENTRIES:
        del _cache[next(iter(_cache))]
    _cache[url] = (now + ttl, data)
    return data


def clear_cache() -> None:
    _cache.clear()


# --- text helpers -----------------------------------------------------------------------------


def tidy(text: Any) -> str | None:
    """NFKC-normalise (full-width digits/spaces to ASCII), collapse spaces; empty becomes None."""
    if text is None:
        return None
    out = re.sub(r"[ \t]+", " ", unicodedata.normalize("NFKC", str(text))).strip()
    return out or None


def num(value: Any) -> float | None:
    """Parse a number; empty, NaN and non-numbers become None."""
    if value is None or value == "":
        return None
    try:
        out = float(unicodedata.normalize("NFKC", str(value)))
    except ValueError:
        return None
    return out if out == out and out not in (float("inf"), float("-inf")) else None


_COORDINATE = re.compile(r"^([+-]\d+(?:\.\d+)?)([+-]\d+(?:\.\d+)?)([+-]\d+(?:\.\d+)?)?/?$")


def parse_coordinate(cod: Any) -> dict[str, float | None]:
    """Parse JMA's ISO 6709 string such as ``+37.4+141.5-60000/`` (depth in metres, returned in km)."""
    match = _COORDINATE.match(str(cod or "").strip())
    if not match:
        return {"latitude": None, "longitude": None, "depth_km": None}
    depth = abs(float(match[3])) / 1000 if match[3] is not None else None
    return {"latitude": float(match[1]), "longitude": float(match[2]), "depth_km": depth}


def to_hiragana(text: str) -> str:
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in text)


def romaji_key(text: str) -> str:
    """Normalise romaji so ``Tōkyō``, ``Toukyou`` and ``TOKYO`` compare equal."""
    out = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).lower()
    out = re.sub(r"\([^)]*\)", "", out)
    out = re.sub(r"[^a-z]", "", out)
    for old, new in (("ou", "o"), ("oo", "o"), ("uu", "u"), ("aa", "a"), ("ii", "i")):
        out = out.replace(old, new)
    return re.sub(r"m(?=[bp])", "n", out)
