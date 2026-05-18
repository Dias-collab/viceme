"""
ViceMe MCP Client

Calls the viceme-weather MCP server via stdio transport.
Falls back to direct HTTP clients if the server is unavailable.
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import sys
from pathlib import Path

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

_SERVER_SCRIPT = Path(__file__).parent.parent.parent / "mcp_weather_server.py"


async def _call_tool_async(tool_name: str, arguments: dict) -> object:
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(_SERVER_SCRIPT)],
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(tool_name, arguments)
            if result.content:
                import json
                raw = result.content[0].text
                try:
                    return json.loads(raw)
                except (json.JSONDecodeError, AttributeError):
                    return raw
    return {}


def _run_in_thread(tool_name: str, arguments: dict) -> object:
    """Run async MCP call in an isolated thread to avoid event-loop conflicts."""
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(asyncio.run, _call_tool_async(tool_name, arguments))
        return future.result(timeout=20)


def get_weather_via_mcp(city: str, date: str | None = None) -> dict:
    """
    Fetch weather via MCP server tool.
    Falls back to direct weather_client if MCP server is unavailable.
    """
    try:
        args: dict = {"city": city}
        if date:
            args["date"] = date
        result = _run_in_thread("get_weather", args)
        if isinstance(result, dict) and "city" in result:
            result["mcp_transport"] = "stdio"
            return result
    except Exception:
        pass

    from app.mcp.weather_client import get_weather
    return get_weather(city, target_date=date)


def get_city_activities_via_mcp(city: str, goal: str, weather: dict) -> list:
    """
    Fetch city activities via MCP server tool.
    Falls back to direct web_search_client if MCP server is unavailable.
    """
    try:
        result = _run_in_thread("get_city_activities", {
            "city": city,
            "goal": goal,
            "condition": str(weather.get("condition", "clear")),
            "temperature_c": int(weather.get("temperature_c", 20)),
            "wind_kph": int(weather.get("wind_kph", 10)),
        })
        if isinstance(result, list):
            return result
    except Exception:
        pass

    from app.mcp.web_search_client import search_city_activities
    return search_city_activities(city=city, goal=goal, weather=weather, limit=5)
