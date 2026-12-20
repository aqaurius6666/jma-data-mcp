"""Warnings and advisories in effect now, from JMA's current (2026-05-28 onward) warning feed.

JMA's older ``warning/data/warning/*.json`` files stopped updating when the warning system changed;
the live data is under ``warning/data/r8/``. Each office file is a list of bulletins, one stream per
bulletin type (``dataTypeCode``); only the newest bulletin of each type reflects the current state.
"""

import unicodedata
from typing import Any

from .bosai import TTL_CONSTANT, TTL_WARNING, fetch_bosai_json, tidy
from .bosai_codes import SEVERITY_RANK, WARNING_CODES

AREA_PATH = "common/const/area.json"
# Statuses that mean the item is no longer in effect.
INACTIVE_STATUS = frozenset({"解除", "発表警報・注意報はなし"})


def _norm(text: str) -> str:
    return unicodedata.normalize("NFKC", text).strip().lower()


def resolve_office(area: dict, query: str) -> tuple[str, dict]:
    """Find a forecast office by its 6-digit code, Japanese name or English name."""
    offices = area.get("offices", {})
    q = _norm(query)
    if not q:
        raise ValueError("office must not be empty")
    if q in offices:
        return q, offices[q]
    exact = [(c, o) for c, o in offices.items() if q in (_norm(o.get("name", "")), _norm(o.get("enName", "")))]
    loose = [
        (c, o)
        for c, o in offices.items()
        if q in _norm(o.get("name", "")) or q in _norm(o.get("enName", "")) or q in _norm(o.get("officeName", ""))
    ]
    matches = exact or loose
    if len(matches) == 1:
        return matches[0]
    shown = ", ".join(f"{c} {o.get('name')}" for c, o in (matches or list(offices.items()))[:12])
    raise ValueError(
        f"{'Ambiguous' if matches else 'Unknown'} office '{query}'. Use a 6-digit office code or name, e.g. {shown}"
    )


def latest_per_type(reports: list[dict]) -> list[dict]:
    latest: dict[str, dict] = {}
    for report in reports:
        key = report.get("dataTypeCode") or "unknown"
        if key not in latest or report["reportDatetime"] > latest[key]["reportDatetime"]:
            latest[key] = report
    return sorted(latest.values(), key=lambda r: r["reportDatetime"], reverse=True)


def _describe(code: str) -> dict[str, Any]:
    info = WARNING_CODES.get(code)
    if info is None:
        return {"name": f"不明なコード {code}", "name_en": f"Unknown code {code}", "severity": "unknown", "alert_level": None}
    return {k: info[k] for k in ("severity", "alert_level")} | {"name": info["ja"], "name_en": info["en"]}


def collect_warnings(reports: list[dict], area: dict, include_municipalities: bool) -> dict[str, Any]:
    names = {"class10": area.get("class10s", {}), "class20": area.get("class20s", {})}
    by_area: dict[tuple[str, str], dict] = {}
    checked: set[tuple[str, str]] = set()
    headlines = []

    for report in latest_per_type(reports):
        has_active = False
        warning = report.get("warning") or {}
        for level, items in (("class10", warning.get("class10Items")), ("class20", warning.get("class20Items"))):
            for item in items or []:
                checked.add((level, item["areaCode"]))
                for kind in item.get("kinds", []):
                    if not kind.get("code") or kind.get("status") in INACTIVE_STATUS:
                        continue
                    has_active = True
                    entry = by_area.setdefault(
                        (level, item["areaCode"]),
                        {
                            "code": item["areaCode"],
                            "level": level,
                            "name": names[level].get(item["areaCode"], {}).get("name", item["areaCode"]),
                            "name_en": names[level].get(item["areaCode"], {}).get("enName"),
                            "warnings": [],
                        },
                    )
                    if any(w["code"] == kind["code"] for w in entry["warnings"]):
                        continue
                    entry["warnings"].append(
                        {
                            "code": kind["code"],
                            **_describe(kind["code"]),
                            # 発表 (issued), 継続 (continuing), 警報から注意報 (downgraded) ...
                            "status": kind.get("status"),
                            # Extra phenomena JMA attaches, e.g. 竜巻 (tornado), ひょう (hail).
                            "additions": kind.get("additions", []),
                            "issued_in_report": report["reportDatetime"],
                        }
                    )
        text = tidy(report.get("headlineText"))
        if has_active and text:
            headlines.append({"report_datetime": report["reportDatetime"], "text": text})

    def rank(w: dict) -> int:
        return SEVERITY_RANK.get(w["severity"], 0)

    areas = []
    for entry in by_area.values():
        entry["warnings"].sort(key=lambda w: (-rank(w), w["code"]))
        areas.append(entry)
    areas.sort(key=lambda a: (a["level"] != "class10", a["code"]))

    distinct: dict[str, dict] = {}
    for entry in areas:
        for w in entry["warnings"]:
            d = distinct.setdefault(
                w["code"],
                {k: w[k] for k in ("code", "name", "name_en", "severity", "alert_level")}
                | {"region_count": 0, "municipality_count": 0},
            )
            d["region_count" if entry["level"] == "class10" else "municipality_count"] += 1

    return {
        "in_effect": sorted(distinct.values(), key=lambda d: (-rank(d), d["code"])),
        "headlines": headlines,
        "areas": [a for a in areas if include_municipalities or a["level"] == "class10"],
        "areas_checked": len(checked),
    }


async def fetch_active_warnings(office: str, include_municipalities: bool = False) -> dict[str, Any]:
    area = await fetch_bosai_json(AREA_PATH, TTL_CONSTANT)
    code, info = resolve_office(area, office)
    reports = await fetch_bosai_json(f"warning/data/r8/{code}.json", TTL_WARNING)
    reports = reports if isinstance(reports, list) else []
    return {
        "office": {"code": code, "name": info.get("name"), "name_en": info.get("enName")},
        "latest_report_datetime": max((r["reportDatetime"] for r in reports), default=None),
        **collect_warnings(reports, area, include_municipalities),
        "source_url": f"https://www.jma.go.jp/bosai/warning/#area_type=offices&area_code={code}",
    }
