import requests

from app.mcp.weather_client import get_weather
from app.mcp.web_search_client import search_city_activities


def test_weather_client_returns_mvp_shape():
    def fake_get(url, params, timeout):
        class Response:
            def raise_for_status(self):
                return None

            def json(self):
                if "geocoding" in url:
                    return {"results": [{"latitude": 43.25, "longitude": 76.95}]}
                return {
                    "daily": {
                        "weather_code": [3],
                        "temperature_2m_max": [22.4],
                        "wind_speed_10m_max": [18.2],
                    }
                }

        return Response()

    from app.mcp import weather_client

    original_get = weather_client.requests.get
    weather_client.requests.get = fake_get
    try:
        weather = get_weather("Almaty", target_date="2026-05-12")
    finally:
        weather_client.requests.get = original_get

    assert weather == {
        "city": "Almaty",
        "date": "2026-05-12",
        "condition": "cloudy",
        "temperature_c": 22,
        "wind_kph": 18,
        "recommendation": "Weather is suitable for the normal plan.",
        "source": "open_meteo",
    }


def test_weather_client_falls_back_on_request_error(monkeypatch):
    def fail(*args, **kwargs):
        raise requests.RequestException("offline")

    monkeypatch.setattr("app.mcp.weather_client.requests.get", fail)

    weather = get_weather("Almaty", target_date="2026-05-12")

    assert weather == {
        "city": "Almaty",
        "date": "2026-05-12",
        "condition": "rain",
        "temperature_c": 14,
        "wind_kph": 12,
        "recommendation": "Prefer indoor recovery or commute buffer.",
        "source": "fallback_weather",
    }


def test_search_city_activities_parses_sxodim_results(monkeypatch):
    class Response:
        text = """
        <html>
          <body>
            <h2>Library study room</h2>
            <h2>Концерт Hiro</h2>
            <p>от 8500 тенге, 7 июня в 19:00</p>
          </body>
        </html>
        """

        def raise_for_status(self):
            return None

    monkeypatch.setattr("app.mcp.web_search_client.requests.get", lambda *args, **kwargs: Response())

    results = search_city_activities(
        city="Almaty",
        goal="study",
        weather={"condition": "rain"},
    )

    assert results[0] == {
        "title": "Library study room",
        "type": "indoor",
        "reason": "Fits study goal and rain weather",
        "source": "sxodim.com / Давай сходим",
        "url": "https://sxodim.com/almaty",
    }


def test_search_city_activities_fallback_on_request_error(monkeypatch):
    def fail(*args, **kwargs):
        raise requests.RequestException("offline")

    monkeypatch.setattr("app.mcp.web_search_client.requests.get", fail)

    results = search_city_activities(
        city="Almaty",
        goal="study",
        weather={"condition": "rain"},
    )

    assert results[0]["source"] == "mock_web_search"
    assert results[0]["type"] == "indoor"
