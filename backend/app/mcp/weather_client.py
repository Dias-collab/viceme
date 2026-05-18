from datetime import date

import requests

from app.observability.ttl_cache import TTLCache, stable_cache_key


GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
_WEATHER_CACHE = TTLCache[dict](ttl_seconds=20 * 60, max_size=128)
_LAST_WEATHER_CACHE_STATE = {"cache_hit": False, "cache_miss": False}


def get_weather(location: str, target_date: date | str | None = None) -> dict:
    city = _normalize_city(location)
    weather_date = target_date.isoformat() if isinstance(target_date, date) else target_date
    weather_date = weather_date or date.today().isoformat()
    cache_key = stable_cache_key("weather", {"city": city, "date": weather_date, "transport": id(requests.get)})
    cached = _WEATHER_CACHE.get_or_set(cache_key, lambda: _get_weather_uncached(city, weather_date))
    _LAST_WEATHER_CACHE_STATE.update({"cache_hit": cached.cache_hit, "cache_miss": not cached.cache_hit})
    return cached.value


def get_weather_cache_state() -> dict:
    return dict(_LAST_WEATHER_CACHE_STATE)


def _get_weather_uncached(city: str, weather_date: str) -> dict:
    try:
        coordinates = _geocode_city(city)
        payload = _fetch_open_meteo_weather(coordinates, weather_date)
        return {
            "city": city,
            "date": weather_date,
            "condition": _weather_code_to_condition(payload["weather_code"]),
            "temperature_c": round(float(payload["temperature_c"])),
            "wind_kph": round(float(payload["wind_kph"])),
            "recommendation": _recommendation(
                condition=_weather_code_to_condition(payload["weather_code"]),
                wind_kph=float(payload["wind_kph"]),
                temperature_c=float(payload["temperature_c"]),
            ),
            "source": "open_meteo",
        }
    except (requests.RequestException, KeyError, IndexError, ValueError):
        return _fallback_weather(city, weather_date)


def _geocode_city(city: str) -> dict:
    response = requests.get(
        GEOCODING_URL,
        params={"name": city, "count": 1, "language": "en", "format": "json"},
        timeout=10,
    )
    response.raise_for_status()
    result = response.json()["results"][0]
    return {"latitude": result["latitude"], "longitude": result["longitude"]}


def _fetch_open_meteo_weather(coordinates: dict, weather_date: str) -> dict:
    url = ARCHIVE_URL if date.fromisoformat(weather_date) < date.today() else FORECAST_URL
    response = requests.get(
        url,
        params={
            "latitude": coordinates["latitude"],
            "longitude": coordinates["longitude"],
            "start_date": weather_date,
            "end_date": weather_date,
            "daily": "weather_code,temperature_2m_max,wind_speed_10m_max",
            "timezone": "auto",
        },
        timeout=10,
    )
    response.raise_for_status()
    daily = response.json()["daily"]
    return {
        "weather_code": daily["weather_code"][0],
        "temperature_c": daily["temperature_2m_max"][0],
        "wind_kph": daily["wind_speed_10m_max"][0],
    }


def _weather_code_to_condition(code: int) -> str:
    if code == 0:
        return "clear"
    if code in {1, 2, 3}:
        return "cloudy"
    if code in {45, 48}:
        return "fog"
    if code in {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82}:
        return "rain"
    if code in {71, 73, 75, 77, 85, 86}:
        return "snow"
    if code in {95, 96, 99}:
        return "storm"
    return "unknown"


def _recommendation(condition: str, wind_kph: float, temperature_c: float) -> str:
    if condition in {"rain", "snow", "storm"}:
        return "Prefer indoor recovery or commute buffer."
    if wind_kph >= 35:
        return "Add commute buffer and avoid wind-sensitive outdoor plans."
    if temperature_c <= -10 or temperature_c >= 35:
        return "Prefer indoor blocks and protect recovery."
    return "Weather is suitable for the normal plan."


def _fallback_weather(city: str, weather_date: str) -> dict:
    return {
        "city": city,
        "date": weather_date,
        "condition": "rain",
        "temperature_c": 14,
        "wind_kph": 12,
        "recommendation": "Prefer indoor recovery or commute buffer.",
        "source": "fallback_weather",
    }


def _normalize_city(location: str) -> str:
    cleaned = location.strip()
    if not cleaned:
        return "Almaty"
    return cleaned.split(",")[0].strip().title()
