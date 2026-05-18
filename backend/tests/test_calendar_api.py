from fastapi.testclient import TestClient

from app.api import routes_calendar
from app.config import Settings
from app.main import app


client = TestClient(app)


def test_calendar_connect_returns_google_oauth_url():
    response = client.get("/calendar/connect")

    assert response.status_code == 200
    payload = response.json()
    assert payload["provider"] == "google"
    assert "accounts.google.com" in payload["auth_url"]
    assert payload["state"]
    assert "configured" in payload


def test_calendar_callback_saves_token_and_freebusy_returns_slots(tmp_path, monkeypatch):
    token_path = tmp_path / "token.json"
    monkeypatch.setattr(routes_calendar, "TOKEN_PATH", token_path)
    monkeypatch.setattr(
        routes_calendar,
        "get_settings",
        lambda: Settings(
            google_client_id=None,
            google_client_secret=None,
            google_redirect_uri="http://localhost:8000/calendar/callback",
        ),
    )

    callback = client.get("/calendar/callback?code=test-code&state=test-state")
    assert callback.status_code == 200
    assert callback.json()["token_saved"] is True
    assert token_path.exists()

    freebusy = client.get("/calendar/freebusy?target_date=2026-05-13")
    assert freebusy.status_code == 200
    payload = freebusy.json()
    assert payload["connected"] is True
    assert payload["busy_slots"]
    assert "available_slots" in payload
    assert payload["suggestions"]


def test_calendar_freebusy_uses_google_query_when_real_token_exists(tmp_path, monkeypatch):
    token_path = tmp_path / "token.json"
    token_path.write_text('{"access_token": "real-token"}', encoding="utf-8")
    monkeypatch.setattr(routes_calendar, "TOKEN_PATH", token_path)
    monkeypatch.setattr(
        routes_calendar,
        "_query_google_freebusy",
        lambda target_date: ["10:00-11:00"],
    )

    response = client.get("/calendar/freebusy?target_date=2026-05-13")

    assert response.status_code == 200
    payload = response.json()
    assert payload["source"] == "google_freebusy"
    assert payload["busy_slots"] == ["10:00-11:00"]
    assert payload["suggestions"]


def test_calendar_callback_exchanges_code_for_real_token(tmp_path, monkeypatch):
    token_path = tmp_path / "token.json"
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def read(self):
            return (
                b'{"access_token": "real-access", "refresh_token": "real-refresh", '
                b'"expires_in": 3600, "token_type": "Bearer"}'
            )

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["data"] = request.data.decode("utf-8")
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr(routes_calendar, "TOKEN_PATH", token_path)
    monkeypatch.setattr(
        routes_calendar,
        "get_settings",
        lambda: Settings(
            google_client_id="client-id",
            google_client_secret="client-secret",
            google_redirect_uri="http://localhost:8000/calendar/callback",
        ),
    )
    monkeypatch.setattr(routes_calendar, "urlopen", fake_urlopen)

    response = routes_calendar.calendar_callback(code="real-code", state="state-1")

    assert response["connected"] is True
    assert token_path.exists()
    token = token_path.read_text(encoding="utf-8")
    assert "real-access" in token
    assert captured["url"] == routes_calendar.GOOGLE_TOKEN_URL
    assert "grant_type=authorization_code" in captured["data"]
    assert "code=real-code" in captured["data"]


def test_expired_google_token_is_refreshed(tmp_path, monkeypatch):
    token_path = tmp_path / "token.json"
    token_path.write_text(
        """
        {
          "access_token": "old-access",
          "refresh_token": "refresh-token",
          "expires_in": 1,
          "saved_at": "2020-01-01T00:00:00+00:00"
        }
        """,
        encoding="utf-8",
    )
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def read(self):
            return b'{"access_token": "new-access", "expires_in": 3600, "token_type": "Bearer"}'

    def fake_urlopen(request, timeout):
        captured["data"] = request.data.decode("utf-8")
        return FakeResponse()

    monkeypatch.setattr(routes_calendar, "TOKEN_PATH", token_path)
    monkeypatch.setattr(
        routes_calendar,
        "get_settings",
        lambda: Settings(
            google_client_id="client-id",
            google_client_secret="client-secret",
            google_redirect_uri="http://localhost:8000/calendar/callback",
        ),
    )
    monkeypatch.setattr(routes_calendar, "urlopen", fake_urlopen)

    access_token = routes_calendar._get_valid_access_token()

    assert access_token == "new-access"
    assert "grant_type=refresh_token" in captured["data"]
    assert "refresh_token=refresh-token" in captured["data"]
    assert "new-access" in token_path.read_text(encoding="utf-8")
