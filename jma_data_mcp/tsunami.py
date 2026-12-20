"""Tsunami warnings, advisories and forecasts from JMA's bosai tsunami bulletins."""

import asyncio
import re
from datetime import datetime, timezone
from typing import Any

from .bosai import TTL_BULLETIN, TTL_LIST, fetch_bosai_json, num, parse_coordinate, tidy

TSUNAMI_LIST_PATH = "tsunami/data/list.json"
SOURCE_URL = "https://www.jma.go.jp/bosai/map.html#contents=tsunami"
BULLETIN_FILE = re.compile(r"^[0-9A-Za-z_]+\.json$")

# Category codes (津波警報・注意報・予報の種類) as used in the bulletins.
_LEVEL_BY_CODE = {
    "52": "major_warning",  # 大津波警報
    "53": "major_warning",
    "51": "warning",  # 津波警報
    "62": "advisory",  # 津波注意報
    "71": "forecast",  # 津波予報
    "72": "forecast",
    "73": "forecast",
}
LEVEL_RANK = {"none": 0, "forecast": 1, "advisory": 2, "warning": 3, "major_warning": 4}


def tsunami_level(code: str | None) -> str:
    return _LEVEL_BY_CODE.get(code or "", "none")


def _first(items: Any) -> dict:
    if isinstance(items, list):
        return items[0] if items else {}
    return items or {}


def _height(raw: dict | None, *keys: str) -> str | None:
    for key in keys:
        value = tidy((raw or {}).get(key))
        if value:
            return value
    return None


def parse_tsunami_detail(detail: dict, now: datetime) -> dict[str, Any]:
    head = detail.get("Head", {})
    body = detail.get("Body", {})
    valid_until = head.get("ValidDateTime")
    expired = valid_until is not None and datetime.fromisoformat(valid_until) <= now

    groups: dict[str, dict] = {}
    highest = "none"
    for item in body.get("Tsunami", {}).get("Forecast", {}).get("Item", []):
        kind = item.get("Category", {}).get("Kind", {})
        name = kind.get("Name") or "不明"
        level = tsunami_level(kind.get("Code"))
        if LEVEL_RANK[level] > LEVEL_RANK[highest]:
            highest = level
        group = groups.setdefault(
            name, {"category": name, "category_en": kind.get("enName"), "level": level, "areas": []}
        )
        area = item.get("Area", {})
        group["areas"].append(
            {
                "code": area.get("Code"),
                "name": area.get("Name"),
                "name_en": area.get("enName"),
                # Expected maximum height, e.g. "<0.2" (metres) or "巨大" (huge).
                "max_height": _height(item.get("MaxHeight"), "TsunamiHeight", "Condition"),
                # First-wave arrival time, or a condition such as 第１波の到達を確認.
                "first_wave": _height(item.get("FirstHeight"), "ArrivalTime", "Condition"),
            }
        )

    observations = []
    for item in body.get("Tsunami", {}).get("Observation", {}).get("Item", []):
        for station in item.get("Station", []):
            observations.append(
                {
                    "station": station.get("Name"),
                    "max_height": _height(station.get("MaxHeight"), "TsunamiHeight", "Condition"),
                    "observed_at": (station.get("MaxHeight") or {}).get("DateTime"),
                    "first_wave": _height(station.get("FirstHeight"), "ArrivalTime", "Condition", "Initial"),
                }
            )

    quake = _first(body.get("Earthquake"))
    area = quake.get("Hypocenter", {}).get("Area", {})
    warning_comment = body.get("Comments", {}).get("WarningComment")
    coordinate = parse_coordinate(area.get("Coordinate"))
    return {
        "event_id": head.get("EventID"),
        "title": head.get("Title"),
        "report_datetime": head.get("ReportDateTime"),
        # Forecast-only bulletins expire at this time; warnings stay until lifted.
        "valid_until": valid_until,
        "in_effect": highest != "none" and not expired,
        "highest_level": highest,
        "headline": tidy(head.get("Headline", {}).get("Text")),
        "earthquake": {
            "origin_time": quake.get("OriginTime"),
            "epicenter": tidy(area.get("Name")),
            "epicenter_en": tidy(area.get("enName")),
            "latitude": coordinate["latitude"],
            "longitude": coordinate["longitude"],
            "depth_km": coordinate["depth_km"],
            "magnitude": num(quake.get("Magnitude")),
        }
        if quake
        else None,
        "comment": {"ja": tidy(warning_comment.get("Text")), "en": tidy(warning_comment.get("enText"))}
        if warning_comment
        else None,
        "categories": sorted(groups.values(), key=lambda g: LEVEL_RANK[g["level"]], reverse=True),
        "observations": observations,
    }


async def fetch_tsunami_info(limit: int = 3, *, now: datetime | None = None) -> dict[str, Any]:
    if not 1 <= limit <= 10:
        raise ValueError("Limit must be between 1 and 10")
    now = now or datetime.now(timezone.utc)
    entries = await fetch_bosai_json(TSUNAMI_LIST_PATH, TTL_LIST)

    # The newest bulletin of an event supersedes the earlier ones.
    latest: dict[str, dict] = {}
    for entry in entries if isinstance(entries, list) else []:
        previous = latest.get(entry["eid"])
        if previous is None or entry.get("ctt", "") > previous.get("ctt", ""):
            latest[entry["eid"]] = entry
    recent = sorted(
        (e for e in latest.values() if BULLETIN_FILE.match(e.get("json", ""))),
        key=lambda e: e.get("ctt", ""),
        reverse=True,
    )[:limit]

    details = await asyncio.gather(
        *(fetch_bosai_json(f"tsunami/data/{e['json']}", TTL_BULLETIN) for e in recent)
    )
    bulletins = [parse_tsunami_detail(detail, now) for detail in details]
    return {
        "any_warning_in_effect": any(
            b["in_effect"] and LEVEL_RANK[b["highest_level"]] >= LEVEL_RANK["advisory"] for b in bulletins
        ),
        "any_in_effect": any(b["in_effect"] for b in bulletins),
        "bulletins": bulletins,
        "source_url": SOURCE_URL,
    }
