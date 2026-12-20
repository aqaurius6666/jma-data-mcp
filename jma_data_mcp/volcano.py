"""Volcanic alert levels and eruption warnings from JMA's bosai volcano feed."""

import asyncio
import re
import unicodedata
from typing import Any

from .bosai import (
    TTL_CONSTANT,
    TTL_VOLCANO,
    fetch_bosai_json,
    romaji_key,
    tidy,
    to_hiragana,
)

WARNING_PATH = "volcano/data/warning.json"
LIST_PATH = "volcano/const/volcano_list.json"
SOURCE_URL = "https://www.jma.go.jp/bosai/map.html#contents=volcano"
# JMA lists this pseudo-entry for whole-country notices; it is not a volcano.
NOT_A_VOLCANO = "900"


def _alert_level(text: str) -> int | None:
    match = re.search(r"レベル(\d)", unicodedata.normalize("NFKC", text))
    return int(match[1]) if match else None


def parse_volcano_warnings(warnings: list[dict], volcano_list: list[dict]) -> list[dict]:
    meta = {v["code"]: v for v in volcano_list}
    out = []
    for warning in warnings:
        infos = warning.get("volcanoInfos", [])
        target = next((i for i in infos if "対象火山" in i.get("type", "")), None)
        items = (target or {}).get("items") or []
        if not items:
            continue
        item = items[0]
        areas = item.get("areas", [])
        code = areas[0]["code"] if areas else warning.get("eventId")
        info = meta.get(code, {})
        municipal = next((i for i in infos if i.get("type", "").endswith("（対象市町村等）")), None)
        actions = next((i for i in infos if "防災対応" in i.get("type", "")), None)
        municipalities: list[dict[str, Any]] = [
            {"warning": tidy(m["name"]) or m["name"], "names": [a["name"] for a in m.get("areas", [])]}
            for m in (municipal or {}).get("items", [])
        ]
        latlon = info.get("latlon")
        out.append(
            {
                "volcano_code": code,
                "name": info.get("name_jp") or (areas[0]["name"] if areas else code),
                "name_en": info.get("name_en"),
                "latitude": float(latlon[0]) if latlon else None,
                "longitude": float(latlon[1]) if latlon else None,
                # Volcanic Alert Level 1-5 (噴火警戒レベル); None for volcanoes without a level system.
                "alert_level": _alert_level(item["name"]),
                "status": tidy(item["name"]) or item["name"],
                # 継続 (unchanged), 引上げ (raised), 引下げ (lowered), 切替 (switched) ...
                "change": item.get("condition"),
                # False when the latest bulletin downgraded to an eruption forecast (噴火予報).
                "warning_in_effect": (
                    any(not m["warning"].startswith("噴火予報") for m in municipalities)
                    if municipalities
                    else True
                ),
                "municipalities": municipalities,
                "actions": [tidy(a["name"]) or a["name"] for a in (actions or {}).get("items", [])],
                "report_datetime": warning.get("reportDatetime"),
            }
        )
    # Stable sorts: newest first, then in-effect warnings first, then the highest alert level.
    out.sort(key=lambda v: v["report_datetime"] or "", reverse=True)
    out.sort(key=lambda v: (not v["warning_in_effect"], -(v["alert_level"] or 0)))
    return out


def _matches(query: str, volcano: dict) -> bool:
    q = unicodedata.normalize("NFKC", query).strip()
    if q == volcano["code"]:
        return True
    if re.search(r"[a-z]", q, re.I):
        key = romaji_key(q)
        return len(key) >= 3 and key in romaji_key(volcano.get("name_en") or "")
    name = to_hiragana(unicodedata.normalize("NFKC", volcano.get("name_jp") or ""))
    return bool(q) and to_hiragana(q) in name


async def fetch_volcano_warnings(volcano: str | None = None) -> dict[str, Any]:
    warnings, volcano_list = await asyncio.gather(
        fetch_bosai_json(WARNING_PATH, TTL_VOLCANO), fetch_bosai_json(LIST_PATH, TTL_CONSTANT)
    )
    volcano_list = volcano_list if isinstance(volcano_list, list) else []
    volcanoes = parse_volcano_warnings(warnings if isinstance(warnings, list) else [], volcano_list)

    without_warning: list[dict] = []
    query = (volcano or "").strip()
    if query:
        by_code = {v["code"]: v for v in volcano_list}
        volcanoes = [
            v
            for v in volcanoes
            if _matches(query, {"code": v["volcano_code"], **{k: by_code.get(v["volcano_code"], {}).get(k) for k in ("name_jp", "name_en")}})
        ]
        listed = {v["volcano_code"] for v in volcanoes}
        without_warning = [
            {"volcano_code": v["code"], "name": v["name_jp"], "name_en": v["name_en"]}
            for v in volcano_list
            if v["code"] != NOT_A_VOLCANO and v["code"] not in listed and _matches(query, v)
        ]
    return {
        "volcanoes": volcanoes,
        "query_matches_without_warning": without_warning,
        "source_url": SOURCE_URL,
    }
