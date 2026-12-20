"""Recent earthquakes and per-area seismic intensity from JMA's bosai quake bulletins."""

import re
from datetime import datetime, timedelta, timezone
from typing import Any

from .bosai import TTL_BULLETIN, TTL_LIST, fetch_bosai_json, num, parse_coordinate, tidy
from .bosai_codes import INTENSITY_SCALE, PREFECTURES, intensity, intensity_rank

QUAKE_LIST_PATH = "quake/data/list.json"
SOURCE_URL = "https://www.jma.go.jp/bosai/map.html#contents=earthquake_map"
DETAIL_ID = re.compile(r"^[0-9A-Za-z_]+\.json$")
BULLETIN_TITLE_FULL = "震源・震度情報"


def _first(items: Any) -> dict:
    if isinstance(items, list):
        return items[0] if items else {}
    return items or {}


def _pick(bulletins: list[dict], key: str) -> Any:
    for bulletin in bulletins:
        value = bulletin.get(key)
        if value not in (None, "", []):
            return value
    return None


def summarize_events(entries: list[dict]) -> list[dict]:
    """Merge the list's one-row-per-bulletin entries into one summary per event (``eid``).

    An event usually has several bulletins (震度速報, 震源に関する情報, 震源・震度情報). The newest
    bulletin wins; fields it lacks are filled in from older ones.
    """
    by_event: dict[str, list[dict]] = {}
    for entry in entries:
        by_event.setdefault(entry["eid"], []).append(entry)

    events = []
    for eid, bulletins in by_event.items():
        bulletins.sort(key=lambda b: b.get("ctt", ""), reverse=True)
        latest = bulletins[0]
        with_intensity = next((b for b in bulletins if b.get("int")), None)
        detail_source = (
            next((b for b in bulletins if b.get("ttl") == BULLETIN_TITLE_FULL), None)
            or with_intensity
            or latest
        )
        events.append(
            {
                "event_id": eid,
                "origin_time": _pick(bulletins, "at"),
                "latest_report": {
                    "title": latest.get("ttl"),
                    "title_en": latest.get("en_ttl"),
                    "report_datetime": latest.get("rdt"),
                    "info_type": latest.get("ift"),
                },
                "epicenter": {
                    "name": tidy(_pick(bulletins, "anm")),
                    "name_en": tidy(_pick(bulletins, "en_anm")),
                    **parse_coordinate(_pick(bulletins, "cod")),
                },
                "magnitude": num(_pick(bulletins, "mag")),
                "max_intensity": intensity(_pick(bulletins, "maxi")),
                "prefectures": [
                    {
                        "code": pref["code"],
                        "name": PREFECTURES.get(pref["code"], (pref["code"], None))[0],
                        "name_en": PREFECTURES.get(pref["code"], (None, None))[1],
                        "max_intensity": intensity(pref.get("maxi")),
                    }
                    for pref in (with_intensity or {}).get("int", [])
                ],
                "detail_id": detail_source["json"],
            }
        )
    return sorted(events, key=lambda e: e["origin_time"] or "", reverse=True)


async def fetch_earthquakes(
    limit: int = 10,
    min_intensity: str | None = None,
    min_magnitude: float | None = None,
    since_hours: float | None = None,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    if not 1 <= limit <= 50:
        raise ValueError("Limit must be between 1 and 50")
    if min_intensity is not None and min_intensity not in INTENSITY_SCALE:
        raise ValueError(f"min_intensity must be one of {', '.join(INTENSITY_SCALE)}")
    if since_hours is not None and not 0 < since_hours <= 24 * 60:
        raise ValueError("since_hours must be between 0 and 1440")

    entries = await fetch_bosai_json(QUAKE_LIST_PATH, TTL_LIST)
    events = summarize_events(entries if isinstance(entries, list) else [])
    min_rank = intensity_rank(min_intensity)
    since = (now or datetime.now(timezone.utc)) - timedelta(hours=since_hours) if since_hours else None

    def keep(event: dict) -> bool:
        if min_rank and intensity_rank((event["max_intensity"] or {}).get("value")) < min_rank:
            return False
        if min_magnitude is not None and (event["magnitude"] is None or event["magnitude"] < min_magnitude):
            return False
        if since is not None:
            if event["origin_time"] is None or datetime.fromisoformat(event["origin_time"]) < since:
                return False
        return True

    matches = [event for event in events if keep(event)]
    return {
        "earthquakes": matches[:limit],
        "matched": len(matches),
        "list_covers_from": events[-1]["origin_time"] if events else None,
        "source_url": SOURCE_URL,
    }


def _coordinates(area: dict) -> dict[str, Any]:
    return {
        "name": tidy(area.get("Name")),
        "name_en": tidy(area.get("enName")),
        **parse_coordinate(area.get("Coordinate")),
    }


def _comment(comment: dict | None) -> dict[str, str | None] | None:
    if not comment or not (comment.get("Text") or comment.get("enText")):
        return None
    return {"ja": tidy(comment.get("Text")), "en": tidy(comment.get("enText"))}


def parse_earthquake_detail(detail: dict, detail_id: str, include_stations: bool) -> dict[str, Any]:
    head = detail.get("Head", {})
    body = detail.get("Body", {})
    quake = _first(body.get("Earthquake"))
    area = quake.get("Hypocenter", {}).get("Area")
    observation = body.get("Intensity", {}).get("Observation", {})
    comments = body.get("Comments", {})

    def city(raw: dict) -> dict[str, Any]:
        out: dict[str, Any] = {
            "code": raw.get("Code"),
            "name": raw.get("Name"),
            "max_intensity": intensity(raw.get("MaxInt")),
        }
        if include_stations:
            out["stations"] = [
                {
                    "name": station.get("Name"),
                    "name_en": station.get("enName"),
                    "intensity": intensity(station.get("Int")),
                    "latitude": (station.get("latlon") or {}).get("lat"),
                    "longitude": (station.get("latlon") or {}).get("lon"),
                }
                for station in raw.get("IntensityStation", [])
            ]
        return out

    def rank_of(item: dict) -> int:
        return intensity_rank((item["max_intensity"] or {}).get("value"))

    prefectures = [
        {
            "code": pref.get("Code"),
            "name": pref.get("Name"),
            "name_en": pref.get("enName"),
            "max_intensity": intensity(pref.get("MaxInt")),
            "areas": [
                {
                    "code": sub.get("Code"),
                    "name": sub.get("Name"),
                    "name_en": sub.get("enName"),
                    "max_intensity": intensity(sub.get("MaxInt")),
                    "cities": sorted((city(c) for c in sub.get("City", [])), key=rank_of, reverse=True),
                }
                for sub in pref.get("Area", [])
            ],
        }
        for pref in observation.get("Pref", [])
    ]
    other = _comment(comments.get("VarComment"))
    return {
        "event_id": head.get("EventID"),
        "title": head.get("Title"),
        "report_datetime": head.get("ReportDateTime"),
        "headline": tidy(head.get("Headline", {}).get("Text")),
        "origin_time": quake.get("OriginTime"),
        "epicenter": _coordinates(area) if area else None,
        "magnitude": num(quake.get("Magnitude")),
        "max_intensity": intensity(observation.get("MaxInt")),
        "tsunami_comment": _comment(comments.get("ForecastComment")),
        "other_comments": [other] if other else [],
        "intensity_by_prefecture": prefectures,
        "detail_id": detail_id,
        "source_url": SOURCE_URL,
    }


async def fetch_earthquake_detail(
    event_id: str | None = None,
    detail_id: str | None = None,
    include_stations: bool = False,
) -> dict[str, Any]:
    detail_id = (detail_id or "").strip() or None
    if detail_id is None:
        event_id = (event_id or "").strip()
        if not event_id:
            raise ValueError("Give either event_id or detail_id")
        entries = await fetch_bosai_json(QUAKE_LIST_PATH, TTL_LIST)
        summary = summarize_events([e for e in entries if e.get("eid") == event_id])
        if not summary:
            raise ValueError(
                f"Earthquake event {event_id} is not in JMA's recent list (about the last month). "
                "Use list_earthquakes to see valid event_id values."
            )
        detail_id = summary[0]["detail_id"]
    if not DETAIL_ID.match(detail_id):
        raise ValueError("detail_id must look like '20261008041755_20261008041355_VXSE5k_1.json'")
    detail = await fetch_bosai_json(f"quake/data/{detail_id}", TTL_BULLETIN)
    return parse_earthquake_detail(detail, detail_id, include_stations)
