"""Earthquake, tsunami, volcano and active-warning tools, against fixtures shaped like JMA's files."""

from datetime import datetime, timedelta, timezone

import httpx
import pytest

from jma_data_mcp import api, bosai, cli
from jma_data_mcp.active_warnings import collect_warnings, latest_per_type
from jma_data_mcp.earthquakes import fetch_earthquakes
from jma_data_mcp.tsunami import fetch_tsunami_info

JST = timezone(timedelta(hours=9))
NOW = datetime(2026, 10, 27, 12, 0, tzinfo=JST)

QUAKE_LIST = [
    # One event, three bulletins: the newest carries the intensities, an older one the epicenter.
    {"ctt": "20261027092912", "eid": "E1", "rdt": "2026-10-27T09:29:00+09:00", "ttl": "震源・震度情報", "ift": "発表",
     "at": "2026-10-27T09:25:00+09:00", "anm": "福島県沖", "cod": "+37.4+141.5-60000/", "mag": "4.6", "maxi": "3",
     "int": [{"code": "04", "maxi": "3", "city": [{"code": "0421100", "maxi": "3"}]}], "json": "q_E1_full.json",
     "en_ttl": "Earthquake and Seismic Intensity Information", "en_anm": "Off Fukushima"},
    {"ctt": "20261027092630", "eid": "E1", "rdt": "2026-10-27T09:26:00+09:00", "ttl": "震源に関する情報", "ift": "発表",
     "at": "2026-10-27T09:25:00+09:00", "anm": "福島県沖", "cod": "+37.4+141.5-60000/", "mag": "4.4", "maxi": "", "int": [],
     "json": "q_E1_hypo.json"},
    {"ctt": "20261027092540", "eid": "E1", "rdt": "2026-10-27T09:25:00+09:00", "ttl": "震度速報", "ift": "発表",
     "at": "2026-10-27T09:25:00+09:00", "anm": "", "cod": "", "mag": "", "maxi": "3",
     "int": [{"code": "04", "maxi": "3", "city": []}], "json": "q_E1_fast.json"},
    {"ctt": "20261026010101", "eid": "E2", "rdt": "2026-10-26T01:01:00+09:00", "ttl": "震源・震度情報", "ift": "発表",
     "at": "2026-10-26T00:58:00+09:00", "anm": "千葉県東方沖", "cod": "+35.5+140.9-30000/", "mag": "5.1", "maxi": "5-",
     "int": [{"code": "12", "maxi": "5-", "city": []}], "json": "q_E2_full.json"},
    {"ctt": "20261001000000", "eid": "E3", "rdt": "2026-10-01T00:00:00+09:00", "ttl": "震源・震度情報", "ift": "発表",
     "at": "2026-09-30T23:55:00+09:00", "anm": "宮城県沖", "cod": "+38.0+142.0-50000/", "mag": "3.0", "maxi": "2",
     "int": [{"code": "04", "maxi": "2", "city": []}], "json": "q_E3_full.json"},
]

QUAKE_DETAIL = {
    "Head": {"Title": "震源・震度情報", "ReportDateTime": "2026-10-27T09:29:00+09:00", "EventID": "E1",
             "Headline": {"Text": "２７日０９時２５分ころ、地震がありました。"}},
    "Body": {
        "Earthquake": {"OriginTime": "2026-10-27T09:25:00+09:00", "Magnitude": "4.6",
                       "Hypocenter": {"Area": {"Name": "福島県沖", "enName": "Off Fukushima", "Coordinate": "+37.4+141.5-60000/"}}},
        "Intensity": {"Observation": {"MaxInt": "3", "Pref": [{
            "Name": "宮城県", "Code": "04", "MaxInt": "3", "Area": [{
                "Name": "宮城県南部", "Code": "362", "MaxInt": "3", "City": [
                    {"Name": "白石市", "Code": "0420600", "MaxInt": "2",
                     "IntensityStation": [{"Name": "白石市亘理", "Int": "2", "latlon": {"lat": 38.0, "lon": 140.6}}]},
                    {"Name": "亘理町", "Code": "0421100", "MaxInt": "3",
                     "IntensityStation": [{"Name": "亘理町下茂", "Int": "3", "latlon": {"lat": 38.0, "lon": 140.8}}]},
                ]}]}]}},
        "Comments": {"ForecastComment": {"Text": "この地震による津波の心配はありません。", "enText": "No tsunami risk.\n"},
                     "VarComment": {"Text": "＊印は気象庁以外の観測点です。"}},
    },
}

TSUNAMI_LIST = [
    {"ctt": "20261010033742", "eid": "T1", "json": "t_T1_b.json"},
    {"ctt": "20261010030000", "eid": "T1", "json": "t_T1_a.json"},
    {"ctt": "20261026120000", "eid": "T2", "json": "t_T2.json"},
]


def tsunami_detail(event_id, title, code, kind, valid_until):
    return {
        "Head": {"Title": title, "ReportDateTime": "2026-10-26T12:00:00+09:00", "ValidDateTime": valid_until,
                 "EventID": event_id, "Headline": {"Text": f"{kind}を発表しました。"}},
        "Body": {
            "Earthquake": [{"OriginTime": "2026-10-26T11:50:00+09:00", "Magnitude": "7.2",
                            "Hypocenter": {"Area": {"Name": "北海道東方沖", "enName": "East of Hokkaido", "Coordinate": "+43.7+147.0-40000/"}}}],
            "Tsunami": {"Forecast": {"Item": [
                {"Area": {"Code": "100", "Name": "北海道太平洋沿岸東部", "enName": "EAST HOKKAIDO"},
                 "Category": {"Kind": {"Name": kind, "Code": code, "enName": "Tsunami"}},
                 "MaxHeight": {"TsunamiHeight": "1"}, "FirstHeight": {"ArrivalTime": "2026-10-26T12:30:00+09:00"}},
                {"Area": {"Code": "101", "Name": "北海道太平洋沿岸中部"},
                 "Category": {"Kind": {"Name": "津波予報（若干の海面変動）", "Code": "71"}},
                 "MaxHeight": {"Condition": "高い"}},
            ]}, "Observation": {"Item": [{"Station": [
                {"Name": "根室花咲", "MaxHeight": {"DateTime": "2026-10-26T12:20:00+09:00", "TsunamiHeight": "0.3"},
                 "FirstHeight": {"Initial": "押し"}}]}]}},
            "Comments": {"WarningComment": {"Text": "津波に注意してください。", "enText": "Beware of tsunami."}},
        },
    }


VOLCANO_LIST = [
    {"code": "506", "latlon": ["31.58", "130.65"], "name_jp": "桜島", "name_en": "Sakurajima"},
    {"code": "509", "latlon": ["31.9", "130.86"], "name_jp": "霧島山（新燃岳）", "name_en": "Kirishimayama (Shinmoedake)"},
    {"code": "900", "name_jp": "その他", "name_en": "Others"},
]
VOLCANO_WARNING = [
    {"reportDatetime": "2026-10-16T10:00:00+09:00", "eventId": "506", "areas": ["4620300"], "volcanoInfos": [
        {"type": "噴火警報・予報（対象火山）", "items": [
            {"name": "レベル３（入山規制）", "code": "13", "condition": "引下げ", "areas": [{"name": "桜島", "code": "506"}]}]},
        {"type": "噴火警報・予報（対象市町村等）", "items": [
            {"name": "火口周辺警報", "areas": [{"name": "鹿児島県鹿児島市", "code": "4620100"}]}]},
        {"type": "噴火警報・予報（対象市町村の防災対応等）", "items": [{"name": "入山規制", "areas": []}]},
    ]},
    {"reportDatetime": "2026-10-20T10:00:00+09:00", "eventId": "509", "areas": [], "volcanoInfos": [
        {"type": "噴火警報・予報（対象火山）", "items": [
            {"name": "レベル１（活火山であることに留意）", "condition": "引下げ", "areas": [{"name": "霧島山（新燃岳）", "code": "509"}]}]},
        {"type": "噴火警報・予報（対象市町村等）", "items": [
            {"name": "噴火予報", "areas": [{"name": "宮崎県高原町", "code": "4540100"}]}]},
    ]},
    {"reportDatetime": "2026-10-21T10:00:00+09:00", "eventId": "x", "volcanoInfos": [{"type": "その他", "items": []}]},
]

AREA = {
    "offices": {
        "130000": {"name": "東京都", "enName": "Tokyo", "officeName": "気象庁"},
        "016000": {"name": "石狩・空知・後志地方", "enName": "Ishikari Sorachi Shiribeshi", "officeName": "札幌管区気象台"},
        "017000": {"name": "渡島・檜山地方", "enName": "Oshima Hiyama", "officeName": "函館地方気象台"},
        "270000": {"name": "大阪府", "enName": "Osaka", "officeName": "大阪管区気象台"},
    },
    "class10s": {"130010": {"name": "東京地方", "enName": "Tokyo"}, "130020": {"name": "伊豆諸島北部", "enName": "Northern Izu"}},
    "class20s": {"1310100": {"name": "千代田区", "enName": "Chiyoda"}},
}


def r8(code, when, headline, class10, class20=(), data_type="VPWW54"):
    return {"dataTypeCode": data_type, "reportDatetime": when, "headlineText": headline,
            "warning": {"class10Items": [{"areaCode": a, "kinds": k} for a, k in class10],
                        "class20Items": [{"areaCode": a, "kinds": k} for a, k in class20]}}


R8_TOKYO = [
    # Superseded: the same bulletin type, older, still lists a heavy rain warning.
    r8("130000", "2026-10-27T08:00:00+09:00", "大雨に警戒", [("130010", [{"code": "03", "status": "発表"}])]),
    r8("130000", "2026-10-27T10:00:00+09:00", "強風と波浪に注意", [
        ("130010", [{"code": "15", "status": "継続"}, {"code": "03", "status": "解除"}, {"status": "発表警報・注意報はなし"}]),
        ("130020", [{"code": "07", "status": "発表", "additions": ["うねり"]}, {"code": "99", "status": "継続"}]),
    ], [("1310100", [{"code": "15", "status": "継続"}])]),
    r8("130000", "2026-10-27T09:00:00+09:00", "雷に注意", [("130010", [{"code": "14", "status": "発表"}])], data_type="VPWW61"),
]

FILES = {
    "quake/data/list.json": QUAKE_LIST,
    "quake/data/q_E1_full.json": QUAKE_DETAIL,
    "tsunami/data/list.json": TSUNAMI_LIST,
    "tsunami/data/t_T1_b.json": tsunami_detail("T1", "津波予報", "71", "津波予報（若干の海面変動）", "2026-10-11T20:00:00+09:00"),
    "tsunami/data/t_T2.json": tsunami_detail("T2", "津波警報", "51", "津波警報", None),
    "volcano/data/warning.json": VOLCANO_WARNING,
    "volcano/const/volcano_list.json": VOLCANO_LIST,
    "common/const/area.json": AREA,
    "warning/data/r8/130000.json": R8_TOKYO,
}


@pytest.fixture
def upstream(monkeypatch):
    requests = []
    bosai.clear_cache()

    def handler(request):
        assert request.url.host == "www.jma.go.jp"
        path = request.url.path.removeprefix("/bosai/")
        requests.append((path, request.headers.get("user-agent")))
        if path not in FILES:
            return httpx.Response(404)
        return httpx.Response(200, json=FILES[path])

    factory = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: factory(transport=httpx.MockTransport(handler), **kwargs))
    yield requests
    bosai.clear_cache()


async def test_earthquake_bulletins_merge_into_one_event(upstream):
    result = await fetch_earthquakes(now=NOW)
    assert [e["event_id"] for e in result["earthquakes"]] == ["E1", "E2", "E3"]
    first = result["earthquakes"][0]
    # Magnitude and epicenter come from the newest bulletin that has them; the title from the newest.
    assert first["magnitude"] == 4.6
    assert first["epicenter"] == {"name": "福島県沖", "name_en": "Off Fukushima", "latitude": 37.4, "longitude": 141.5, "depth_km": 60.0}
    assert first["latest_report"]["title"] == "震源・震度情報"
    assert first["max_intensity"] == {"value": "3", "ja": "震度3", "en": "3"}
    assert first["prefectures"][0]["name"] == "宮城県"
    assert first["detail_id"] == "q_E1_full.json"
    assert result["matched"] == 3 and result["list_covers_from"] == "2026-09-30T23:55:00+09:00"
    assert upstream == [("quake/data/list.json", bosai.USER_AGENT)]


async def test_earthquake_filters_and_validation(upstream):
    strong = await fetch_earthquakes(min_intensity="5-", now=NOW)
    assert [e["event_id"] for e in strong["earthquakes"]] == ["E2"]
    big = await fetch_earthquakes(min_magnitude=4.6, now=NOW)
    assert [e["event_id"] for e in big["earthquakes"]] == ["E1", "E2"]
    last_day = await fetch_earthquakes(since_hours=24, now=NOW)
    assert [e["event_id"] for e in last_day["earthquakes"]] == ["E1"]
    last_two_days = await fetch_earthquakes(since_hours=48, now=NOW)
    assert [e["event_id"] for e in last_two_days["earthquakes"]] == ["E1", "E2"]
    limited = await fetch_earthquakes(limit=1, now=NOW)
    assert len(limited["earthquakes"]) == 1 and limited["matched"] == 3
    for kwargs in ({"limit": 0}, {"limit": 51}, {"min_intensity": "5"}, {"since_hours": 0}, {"since_hours": 2000}):
        with pytest.raises(ValueError):
            await fetch_earthquakes(**kwargs)


async def test_earthquake_detail_by_event_and_stations(upstream):
    detail = await api.get_earthquake(event_id="E1")
    assert detail["detail_id"] == "q_E1_full.json"
    assert detail["headline"] == "27日09時25分ころ、地震がありました。"
    assert detail["tsunami_comment"] == {"ja": "この地震による津波の心配はありません。", "en": "No tsunami risk."}
    cities = detail["intensity_by_prefecture"][0]["areas"][0]["cities"]
    assert [c["name"] for c in cities] == ["亘理町", "白石市"]  # strongest first
    assert "stations" not in cities[0]
    assert detail["other_comments"] == [{"ja": "*印は気象庁以外の観測点です。", "en": None}]  # NFKC: full-width ＊ becomes *
    with_stations = await api.get_earthquake(detail_id="q_E1_full.json", include_stations=True)
    assert with_stations["intensity_by_prefecture"][0]["areas"][0]["cities"][0]["stations"][0] == {
        "name": "亘理町下茂", "name_en": None, "intensity": {"value": "3", "ja": "震度3", "en": "3"},
        "latitude": 38.0, "longitude": 140.8,
    }


async def test_earthquake_detail_rejects_bad_ids(upstream):
    with pytest.raises(ValueError, match="event_id or detail_id"):
        await api.get_earthquake()
    with pytest.raises(ValueError, match="not in JMA's recent list"):
        await api.get_earthquake(event_id="nope")
    for bad in ("../x.json", "a/b.json", "x.xml", "x.json?y=1"):
        with pytest.raises(ValueError, match="detail_id must look like"):
            await api.get_earthquake(detail_id=bad)
    assert not [p for p, _ in upstream if p.startswith("quake/data/") and p != "quake/data/list.json"]


async def test_tsunami_levels_expiry_and_latest_bulletin(upstream):
    result = await fetch_tsunami_info(limit=3, now=datetime(2026, 10, 26, 13, 0, tzinfo=JST))
    by_event = {b["event_id"]: b for b in result["bulletins"]}
    assert [b["event_id"] for b in result["bulletins"]] == ["T2", "T1"]  # newest first
    warning = by_event["T2"]
    assert warning["in_effect"] and warning["highest_level"] == "warning" and warning["valid_until"] is None
    assert [c["level"] for c in warning["categories"]] == ["warning", "forecast"]
    assert warning["categories"][0]["areas"][0] == {
        "code": "100", "name": "北海道太平洋沿岸東部", "name_en": "EAST HOKKAIDO", "max_height": "1",
        "first_wave": "2026-10-26T12:30:00+09:00",
    }
    assert warning["categories"][1]["areas"][0]["max_height"] == "高い"
    assert warning["observations"] == [{"station": "根室花咲", "max_height": "0.3", "observed_at": "2026-10-26T12:20:00+09:00", "first_wave": "押し"}]
    assert warning["earthquake"]["magnitude"] == 7.2 and warning["earthquake"]["depth_km"] == 40.0
    assert warning["comment"] == {"ja": "津波に注意してください。", "en": "Beware of tsunami."}
    # The forecast-only bulletin of T1 expired on 10-11, and only the newest T1 bulletin was read.
    assert by_event["T1"]["in_effect"] is False and by_event["T1"]["highest_level"] == "forecast"
    assert result["any_warning_in_effect"] is True
    assert "tsunami/data/t_T1_a.json" not in [p for p, _ in upstream]
    with pytest.raises(ValueError):
        await fetch_tsunami_info(limit=0)


async def test_tsunami_with_nothing_in_effect(upstream, monkeypatch):
    # Only the expired forecast-only event remains: nothing is in effect.
    monkeypatch.setitem(FILES, "tsunami/data/list.json", [e for e in TSUNAMI_LIST if e["eid"] == "T1"])
    result = await fetch_tsunami_info(limit=3, now=datetime(2026, 11, 20, tzinfo=JST))
    assert result["any_in_effect"] is False and result["any_warning_in_effect"] is False


async def test_volcano_levels_ordering_and_name_matching(upstream):
    result = await api.get_volcano_warnings()
    names = [(v["name"], v["alert_level"], v["warning_in_effect"]) for v in result["volcanoes"]]
    # An eruption forecast (噴火予報) means no warning now: it sorts after the in-effect warning.
    assert names == [("桜島", 3, True), ("霧島山（新燃岳）", 1, False)]
    sakura = result["volcanoes"][0]
    assert sakura["status"] == "レベル3(入山規制)" and sakura["change"] == "引下げ"
    assert sakura["municipalities"] == [{"warning": "火口周辺警報", "names": ["鹿児島県鹿児島市"]}]
    assert sakura["actions"] == ["入山規制"] and sakura["latitude"] == 31.58
    for query in ("桜島", "Sakurajima", "sakurajima", "SAKURAJIMA", "506"):
        found = await api.get_volcano_warnings(volcano=query)
        assert [v["volcano_code"] for v in found["volcanoes"]] == ["506"], query
    none = await api.get_volcano_warnings(volcano="Fuji")
    assert none["volcanoes"] == [] and none["query_matches_without_warning"] == []
    # '900' is a pseudo-entry, never reported as a volcano.
    others = await api.get_volcano_warnings(volcano="900")
    assert others["query_matches_without_warning"] == []


def test_latest_bulletin_of_each_type_supersedes_older_ones():
    current = latest_per_type(R8_TOKYO)
    assert [r["reportDatetime"] for r in current] == ["2026-10-27T10:00:00+09:00", "2026-10-27T09:00:00+09:00"]


async def test_active_warnings_decode_codes_and_skip_inactive(upstream):
    result = await api.get_active_warnings("東京都")
    assert result["office"] == {"code": "130000", "name": "東京都", "name_en": "Tokyo"}
    assert result["latest_report_datetime"] == "2026-10-27T10:00:00+09:00"
    in_effect = {w["code"]: w for w in result["in_effect"]}
    # 03 was cancelled (解除) in the newest bulletin, and its older heavy-rain bulletin was superseded.
    assert set(in_effect) == {"07", "15", "14", "99"}
    assert in_effect["07"]["name"] == "波浪警報" and in_effect["07"]["severity"] == "warning"
    assert in_effect["15"]["name_en"] == "Gale Advisory" and in_effect["15"]["region_count"] == 1
    assert in_effect["15"]["municipality_count"] == 1
    assert in_effect["99"]["severity"] == "unknown" and in_effect["99"]["name"] == "不明なコード 99"
    assert [w["code"] for w in result["in_effect"]][0] == "07"  # most severe first
    assert [a["name"] for a in result["areas"]] == ["東京地方", "伊豆諸島北部"]
    assert result["areas"][1]["warnings"][0]["additions"] == ["うねり"]
    assert result["headlines"][0]["text"] == "強風と波浪に注意"
    assert result["areas_checked"] == 3
    with_municipalities = await api.get_active_warnings("130000", include_municipalities=True)
    assert [a["level"] for a in with_municipalities["areas"]] == ["class10", "class10", "class20"]
    assert with_municipalities["areas"][2]["name"] == "千代田区"


async def test_active_warnings_office_resolution(upstream):
    for query in ("130000", "東京都", "tokyo", " Tokyo "):
        assert (await api.get_active_warnings(query))["office"]["code"] == "130000", query
    with pytest.raises(ValueError, match="Unknown office 'nowhere'.*130000 東京都"):
        await api.get_active_warnings("nowhere")
    with pytest.raises(ValueError, match="Ambiguous office '地方'"):
        await api.get_active_warnings("地方")
    with pytest.raises(ValueError, match="must not be empty"):
        await api.get_active_warnings(" ")


def test_collect_warnings_with_no_active_items():
    clear = [r8("130000", "2026-10-27T10:00:00+09:00", "解除", [("130010", [{"status": "発表警報・注意報はなし"}])])]
    assert collect_warnings(clear, AREA, False) == {"in_effect": [], "headlines": [], "areas": [], "areas_checked": 1}


async def test_cache_is_bounded_expires_and_maps_http_errors(upstream, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(bosai, "monotonic", lambda: clock[0])
    monkeypatch.setattr(bosai, "CACHE_MAX_ENTRIES", 3)
    for name in ("a", "b", "c", "d", "e"):
        FILES[f"x/{name}.json"] = {"n": name}
    try:
        for name in ("a", "b", "c", "d", "e"):
            await bosai.fetch_bosai_json(f"x/{name}.json", 60)
        assert len(bosai._cache) == 3
        before = len(upstream)
        await bosai.fetch_bosai_json("x/e.json", 60)  # newest entry is still cached
        assert len(upstream) == before
        clock[0] += 61
        await bosai.fetch_bosai_json("x/a.json", 60)  # expired entries are dropped on insert
        assert len(bosai._cache) == 1
        with pytest.raises(ValueError, match="HTTP 404 for x/missing.json"):
            await bosai.fetch_bosai_json("x/missing.json", 60)
    finally:
        for name in ("a", "b", "c", "d", "e"):
            del FILES[f"x/{name}.json"]


def test_cli_commands_print_json(upstream, capsys):
    import json

    assert cli.main(["quake", "list", "--limit", "1", "--min-intensity", "5-"]) == 0
    assert json.loads(capsys.readouterr().out)["earthquakes"][0]["event_id"] == "E2"
    assert cli.main(["volcano", "--name", "桜島"]) == 0
    assert json.loads(capsys.readouterr().out)["volcanoes"][0]["volcano_code"] == "506"
    assert cli.main(["warnings", "active", "--office", "東京都"]) == 0
    assert json.loads(capsys.readouterr().out)["office"]["code"] == "130000"
    assert cli.main(["quake", "list", "--min-intensity", "9"]) == 2
    assert "min_intensity" in json.loads(capsys.readouterr().out)["error"]
