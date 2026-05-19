from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta
from pathlib import Path

_SESSION_FILE = Path(__file__).resolve().parents[3] / "data" / "sessions.json"
_SESSION_TTL_HOURS = 24 * 7  # 7 days


def _load() -> dict:
    try:
        return json.loads(_SESSION_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save(data: dict) -> None:
    _SESSION_FILE.parent.mkdir(parents=True, exist_ok=True)
    _SESSION_FILE.write_text(json.dumps(data), encoding="utf-8")


def create_session(user_id: str, email: str) -> str:
    token = str(uuid.uuid4())
    data = _load()
    # Remove expired sessions on each write
    now = datetime.now()
    data = {k: v for k, v in data.items()
            if datetime.fromisoformat(v["expires"]) > now}
    data[token] = {
        "user_id": user_id,
        "email": email,
        "expires": (now + timedelta(hours=_SESSION_TTL_HOURS)).isoformat(),
    }
    _save(data)
    return token


def get_session(token: str) -> dict | None:
    if not token:
        return None
    data = _load()
    session = data.get(token)
    if not session:
        return None
    if datetime.fromisoformat(session["expires"]) < datetime.now():
        del data[token]
        _save(data)
        return None
    return session


def delete_session(token: str) -> None:
    if not token:
        return
    data = _load()
    data.pop(token, None)
    _save(data)
