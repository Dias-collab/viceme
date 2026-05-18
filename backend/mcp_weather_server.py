"""
ViceMe MCP Weather Server

Exposes weather data as MCP tools via stdio transport.
Run standalone: python mcp_weather_server.py
"""
from __future__ import annotations

import sys
from pathlib import Path

# Allow importing from the backend package when run as a script
sys.path.insert(0, str(Path(__file__).parent))

from mcp.server.fastmcp import FastMCP

from app.mcp.weather_client import get_weather as _get_weather
from app.mcp.web_search_client import search_city_activities as _search_activities

mcp = FastMCP("viceme-weather")


@mcp.tool()
def get_weather(city: str, date: str | None = None) -> dict:
    """
    Get weather forecast for a city on a given date.

    Args:
        city: City name (e.g. "Almaty", "Astana")
        date: ISO date string YYYY-MM-DD, defaults to today

    Returns:
        dict with keys: city, date, condition, temperature_c, wind_kph,
        recommendation, source
    """
    return _get_weather(city, target_date=date)


@mcp.tool()
def get_city_activities(city: str, goal: str, condition: str = "clear", temperature_c: int = 20, wind_kph: int = 10) -> list:
    """
    Search for relevant city activities on sxodim.com that match a user's goal.

    Args:
        city: City name (e.g. "Almaty")
        goal: User's goal text used to filter relevant activities
        condition: Weather condition — clear, cloudy, rain, snow, storm, fog
        temperature_c: Temperature in Celsius
        wind_kph: Wind speed in km/h

    Returns:
        List of activity dicts with keys: title, type, reason, source, url
    """
    weather = {"condition": condition, "temperature_c": temperature_c, "wind_kph": wind_kph}
    return _search_activities(city=city, goal=goal, weather=weather, limit=5)


if __name__ == "__main__":
    mcp.run()
