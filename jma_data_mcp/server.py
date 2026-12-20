"""MCP server for JMA data using FastMCP."""

from datetime import datetime
from typing import Optional

from fastmcp import FastMCP

from jma_typhoon_mcp.client import (
    get_best_track,
    get_typhoon_track,
    list_best_track_typhoons,
    list_typhoons,
)

from . import __version__
from .active_warnings import fetch_active_warnings
from .climate_anomalies import ClimateMetric, fetch_japan_climate_anomalies
from .earthquakes import fetch_earthquake_detail, fetch_earthquakes
from .normals import fetch_climate_normals
from .stations import (
    get_all_stations,
    get_station,
    get_stations_by_type,
    search_stations_by_location,
    search_stations_by_name,
)
from .tsunami import fetch_tsunami_info
from .volcano import fetch_volcano_warnings
from .warning_reports import fetch_weather_warning_reports
from .weather import (
    AREA_CODES,
    JST,
    fetch_amedas_data,
    fetch_forecast,
    fetch_historical_amedas_data,
    fetch_time_series_data,
)

mcp = FastMCP("jma-data-mcp", version=__version__)
READ_ONLY_ANNOTATIONS = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True}


# Station tools
@mcp.tool(annotations={**READ_ONLY_ANNOTATIONS, "openWorldHint": False})
async def get_station_info(code: str) -> dict:
    """Get AMeDAS station information by station code.

    Args:
        code: Station code (e.g., '44132' for Tokyo)

    Returns:
        Station information including name, location, and type
    """
    station = get_station(code)
    if station:
        return station
    return {"error": f"Station with code '{code}' not found."}


@mcp.tool(annotations={**READ_ONLY_ANNOTATIONS, "openWorldHint": False})
async def search_stations(name: str) -> dict:
    """Search AMeDAS stations by name (Japanese, Kana, or English).

    Args:
        name: Station name to search

    Returns:
        List of matching stations
    """
    stations = search_stations_by_name(name)
    return {"count": len(stations), "stations": stations}


@mcp.tool(annotations={**READ_ONLY_ANNOTATIONS, "openWorldHint": False})
async def search_nearby_stations(
    lat: float,
    lon: float,
    radius_km: float = 50.0,
) -> dict:
    """Search AMeDAS stations within a radius from given coordinates.

    Args:
        lat: Latitude in decimal degrees
        lon: Longitude in decimal degrees
        radius_km: Search radius in kilometers (default: 50)

    Returns:
        List of nearby stations sorted by distance
    """
    stations = search_stations_by_location(lat, lon, radius_km)
    return {
        "count": len(stations),
        "search_center": {"lat": lat, "lon": lon},
        "radius_km": radius_km,
        "stations": stations,
    }


@mcp.tool(annotations={**READ_ONLY_ANNOTATIONS, "openWorldHint": False})
async def get_stations_of_type(
    station_type: str,
) -> dict:
    """Get all AMeDAS stations of a specific type.

    Args:
        station_type: Station type - A (Staffed), B (Special Regional),
                      C (AMeDAS), D (Rain Gauge), E (Snow Depth), F (Regional Rain)

    Returns:
        List of stations of the specified type
    """
    if station_type not in ["A", "B", "C", "D", "E", "F"]:
        return {"error": f"Invalid station type: {station_type}. Must be A, B, C, D, E, or F."}
    stations = get_stations_by_type(station_type)
    return {"count": len(stations), "type": station_type, "stations": stations}


@mcp.tool(annotations={**READ_ONLY_ANNOTATIONS, "openWorldHint": False})
async def list_stations(
    limit: int = 100,
    offset: int = 0,
) -> dict:
    """List all AMeDAS stations (1286 stations) with pagination.

    Args:
        limit: Maximum number of stations to return (default: 100)
        offset: Number of stations to skip (default: 0)

    Returns:
        Paginated list of stations
    """
    all_stations = get_all_stations()
    paginated = all_stations[offset : offset + limit]
    return {
        "total": len(all_stations),
        "offset": offset,
        "limit": limit,
        "count": len(paginated),
        "stations": paginated,
    }


# Weather tools
@mcp.tool(annotations={**READ_ONLY_ANNOTATIONS, "openWorldHint": True})
async def get_current_weather(
    station_code: Optional[str] = None,
) -> dict:
    """Get current weather observation data from AMeDAS stations.

    Args:
        station_code: Station code (e.g., '44132' for Tokyo).
                      If not specified, returns data for all stations.

    Returns:
        Weather data including temperature, humidity, pressure, wind, precipitation, etc.
    """
    weather_data = await fetch_amedas_data(station_code)

    if station_code:
        station_info = get_station(station_code)
        if station_info and station_code in weather_data["stations"]:
            weather_data["station_info"] = station_info
            weather_data["weather"] = weather_data["stations"][station_code]
            del weather_data["stations"]

    return weather_data


@mcp.tool(annotations={**READ_ONLY_ANNOTATIONS, "openWorldHint": True})
async def get_weather_by_location(
    lat: float,
    lon: float,
) -> dict:
    """Get current weather from the nearest AMeDAS station to given coordinates.

    Args:
        lat: Latitude in decimal degrees
        lon: Longitude in decimal degrees

    Returns:
        Weather data from the nearest station
    """
    nearby = search_stations_by_location(lat, lon, radius_km=100)
    if not nearby:
        return {"error": "No stations found within 100km of the specified location"}

    nearest = nearby[0]
    station_code = nearest["code"]
    weather_data = await fetch_amedas_data(station_code)

    return {
        "observation_time": weather_data["observation_time"],
        "observation_time_jst": weather_data["observation_time_jst"],
        "station": nearest,
        "weather": weather_data["stations"].get(station_code, {}),
    }


@mcp.tool(annotations={**READ_ONLY_ANNOTATIONS, "openWorldHint": True})
async def get_forecast(prefecture: str) -> dict:
    """Get weather forecast for a prefecture.

    Args:
        prefecture: Prefecture name in English (e.g., 'tokyo', 'osaka', 'hokkaido_sapporo')

    Returns:
        Weather forecast data
    """
    area_code = AREA_CODES.get(prefecture)
    if not area_code:
        return {
            "error": f"Unknown prefecture: {prefecture}",
            "available": list(AREA_CODES.keys()),
        }

    forecast_data = await fetch_forecast(area_code)
    return {
        "prefecture": prefecture,
        "area_code": area_code,
        "forecast": forecast_data,
    }


@mcp.tool(annotations={**READ_ONLY_ANNOTATIONS, "openWorldHint": False})
async def list_prefectures() -> dict:
    """List all available prefecture codes for weather forecast.

    Returns:
        Dictionary of prefecture names and their codes
    """
    return {"prefectures": AREA_CODES}


# Historical data tools
@mcp.tool(annotations={**READ_ONLY_ANNOTATIONS, "openWorldHint": True})
async def get_historical_weather(
    station_code: str,
    target_datetime: str,
) -> dict:
    """Get historical weather data for a specific date and time.

    Data is available for approximately the past 1-2 weeks.

    Args:
        station_code: Station code (e.g., '44132' for Tokyo)
        target_datetime: Target datetime in ISO format (e.g., '2025-12-01T12:00:00')
                         or 'YYYY-MM-DD HH:MM' format. Time is in JST.

    Returns:
        Weather data for the specified time
    """
    try:
        if "T" in target_datetime:
            target_time = datetime.fromisoformat(target_datetime.replace("Z", "+00:00"))
        else:
            for fmt in ["%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M"]:
                try:
                    target_time = datetime.strptime(target_datetime, fmt)
                    break
                except ValueError:
                    continue
            else:
                raise ValueError(f"Could not parse datetime: {target_datetime}")

        if target_time.tzinfo is None:
            target_time = target_time.replace(tzinfo=JST)

    except Exception as e:
        return {
            "error": f"Invalid datetime format: {e}",
            "hint": "Use ISO format (e.g., '2025-12-01T12:00:00') or 'YYYY-MM-DD HH:MM'",
        }

    historical_data = await fetch_historical_amedas_data(station_code, target_time)

    station_info = get_station(station_code)
    if station_info:
        historical_data["station_info"] = station_info

    return historical_data


@mcp.tool(annotations={**READ_ONLY_ANNOTATIONS, "openWorldHint": True})
async def get_weather_time_series(
    station_code: str,
    hours: int = 24,
    interval_minutes: int = 60,
) -> dict:
    """Get time series weather data for a station.

    Useful for analyzing weather trends over hours or days.

    Args:
        station_code: Station code (e.g., '44132' for Tokyo)
        hours: Number of hours to fetch (default: 24, max: 168 for ~1 week)
        interval_minutes: Interval between data points in minutes (10, 30, or 60)

    Returns:
        Time series weather data
    """
    if interval_minutes not in [10, 30, 60]:
        return {"error": f"Invalid interval: {interval_minutes}. Must be 10, 30, or 60."}

    time_series_data = await fetch_time_series_data(
        station_code,
        hours=hours,
        interval_minutes=interval_minutes,
    )

    station_info = get_station(station_code)
    if station_info:
        time_series_data["station_info"] = station_info

    return time_series_data


@mcp.tool(annotations={**READ_ONLY_ANNOTATIONS, "openWorldHint": True})
async def get_climate_normals(station_code: str, month: int | None = None) -> dict:
    """Get JMA's monthly and annual 1991–2020 climate normals for an AMeDAS station.

    Args:
        station_code: Five-digit AMeDAS code (e.g., '44132' for Tokyo).
        month: Limit monthly results to 1–12. Annual normals are always included.
    """
    return await fetch_climate_normals(station_code, month)


@mcp.tool(annotations={**READ_ONLY_ANNOTATIONS, "openWorldHint": True})
async def get_japan_climate_anomalies(
    metric: ClimateMetric,
    start_year: int = 1898,
    end_year: int | None = None,
) -> dict:
    """Get Japan-wide annual temperature or precipitation anomalies from JMA.

    The baseline is 1991–2020. This series represents national climate statistics.

    Args:
        metric: 'temperature' for annual mean temperature or 'precipitation' for annual precipitation.
        start_year: First year to include (1898 or later).
        end_year: Last year to include. Omit to include all available years through the latest release.
    """
    return await fetch_japan_climate_anomalies(metric, start_year, end_year)


@mcp.tool(annotations={**READ_ONLY_ANNOTATIONS, "openWorldHint": True})
async def list_weather_warning_reports(
    office: str | None = None,
    bulletin_code: str | None = None,
    limit: int = 10,
) -> dict:
    """List recent JMA weather warning and advisory bulletins in the hourly Atom feed.

    Reports include publications and cancellations. For active warnings or emergency
    decisions, use the JMA warning status page returned with the results.

    Args:
        office: Optional substring of the publishing office (e.g., '松山').
        bulletin_code: Optional JMA bulletin type from VPWW53 through VPWW61.
        limit: Maximum number of reports, 1–50. Newest reports are returned first.
    """
    return await fetch_weather_warning_reports(office, bulletin_code, limit)


@mcp.tool(annotations={**READ_ONLY_ANNOTATIONS, "openWorldHint": True})
async def get_active_warnings(office: str, include_municipalities: bool = False) -> dict:
    """Get the weather warnings and advisories in effect now for one JMA forecast office.

    Reads JMA's current warning feed (the system introduced on 2026-05-28, with alert levels and the
    urgent-warning tier). Each warning has its name (ja/en), severity (advisory, warning,
    urgent_warning, emergency_warning), alert level 2-5 where JMA assigns one, and the regions
    affected. An empty in_effect list means nothing is in effect.

    Args:
        office: Forecast office as a 6-digit code (e.g. '130000'), or its name in Japanese or
            English (e.g. '東京都', 'Tokyo', '札幌'). Use list_prefectures for the common codes.
        include_municipalities: Also list per-municipality (市町村等) entries; counts are always given.
    """
    return await fetch_active_warnings(office, include_municipalities)


@mcp.tool(annotations={**READ_ONLY_ANNOTATIONS, "openWorldHint": True})
async def list_earthquakes(
    limit: int = 10,
    min_intensity: str | None = None,
    min_magnitude: float | None = None,
    since_hours: float | None = None,
) -> dict:
    """List recent earthquakes, newest first, from JMA's earthquake bulletins (about the last month).

    Each event merges JMA's several bulletins: origin time, epicenter (ja/en, lat/lon, depth km),
    magnitude (Mj), maximum seismic intensity (震度) and per-prefecture maxima. Pass detail_id to
    get_earthquake for the intensity by area and municipality.

    Args:
        limit: Maximum events, 1-50 (default 10).
        min_intensity: Only events at least this strong on the JMA scale: 1, 2, 3, 4, 5-, 5+, 6-, 6+, 7
            (5- is 5弱, 5+ is 5強).
        min_magnitude: Only events with at least this JMA magnitude.
        since_hours: Only events in the last this many hours (up to 1440).
    """
    return await fetch_earthquakes(limit, min_intensity, min_magnitude, since_hours)


@mcp.tool(annotations={**READ_ONLY_ANNOTATIONS, "openWorldHint": True})
async def get_earthquake(
    event_id: str | None = None,
    detail_id: str | None = None,
    include_stations: bool = False,
) -> dict:
    """Get one earthquake in full: hypocenter, magnitude, JMA's tsunami assessment and seismic
    intensity by prefecture, then area, then municipality (strongest first).

    Give either event_id or detail_id, both from list_earthquakes.

    Args:
        event_id: Event ID (e.g. '20261008041355'); uses the event's full bulletin.
        detail_id: Bulletin file name (e.g. '20261008041755_20261008041355_VXSE5k_1.json').
        include_stations: Also return the per-station intensity readings with coordinates.
    """
    return await fetch_earthquake_detail(event_id, detail_id, include_stations)


@mcp.tool(annotations={**READ_ONLY_ANNOTATIONS, "openWorldHint": True})
async def get_tsunami_info(limit: int = 3) -> dict:
    """Get the latest JMA tsunami bulletin for each recent event.

    Reports whether a tsunami warning is in effect now, the highest level (major_warning, warning,
    advisory, forecast), coastal areas by category with expected maximum height (m) and first-wave
    arrival, observations, and the source earthquake. An empty bulletin list means no recent event.

    Args:
        limit: Number of most recent events to include, 1-10 (default 3).
    """
    return await fetch_tsunami_info(limit)


@mcp.tool(annotations={**READ_ONLY_ANNOTATIONS, "openWorldHint": True})
async def get_volcano_warnings(volcano: str | None = None) -> dict:
    """Get volcanoes in JMA's eruption-warning feed: Volcanic Alert Level 1-5, status wording,
    whether it was raised or lowered, affected municipalities and recommended actions.

    Args:
        volcano: Optional name or code filter, e.g. '桜島', 'Sakurajima' or '506'.
    """
    return await fetch_volcano_warnings(volcano)


# Typhoon tools share the same public functions and cache as the CLI.
mcp.tool(annotations={**READ_ONLY_ANNOTATIONS, "openWorldHint": True})(list_typhoons)
mcp.tool(annotations={**READ_ONLY_ANNOTATIONS, "openWorldHint": True})(get_typhoon_track)
mcp.tool(annotations={**READ_ONLY_ANNOTATIONS, "openWorldHint": True})(list_best_track_typhoons)
mcp.tool(annotations={**READ_ONLY_ANNOTATIONS, "openWorldHint": True})(get_best_track)


def main() -> None:
    """Run the MCP server."""
    mcp.run()


if __name__ == "__main__":
    main()
