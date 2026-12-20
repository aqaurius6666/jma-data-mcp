"""Live checks against JMA's bosai files (deselected by default: `pytest -m integration`)."""

import pytest

from jma_data_mcp import api

pytestmark = pytest.mark.integration


async def test_live_earthquakes_and_detail():
    listing = await api.list_earthquakes(limit=3)
    assert listing["earthquakes"], "JMA lists about a month of earthquakes"
    event = listing["earthquakes"][0]
    assert event["epicenter"]["latitude"] is not None
    detail = await api.get_earthquake(detail_id=event["detail_id"])
    assert detail["event_id"] == event["event_id"]


async def test_live_tsunami_volcano_and_warnings():
    tsunami = await api.get_tsunami_info(limit=1)
    assert isinstance(tsunami["any_warning_in_effect"], bool)
    volcano = await api.get_volcano_warnings(volcano="Sakurajima")
    assert [v["volcano_code"] for v in volcano["volcanoes"]] == ["506"]
    warnings = await api.get_active_warnings("Tokyo")
    assert warnings["office"]["code"] == "130000"
    assert warnings["latest_report_datetime"] >= "2026-05-28"  # the current feed, not the frozen old one
