import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import app
from app.schemas.voice import VoiceTranscript
from app.voice.mock_provider import MockSpeechToTextProvider
from app.voice.service import transcript_to_goal, transcribe


client = TestClient(app)


def test_mock_voice_provider_returns_transcript():
    transcript = MockSpeechToTextProvider().transcribe(b"audio", filename="goal.wav")

    assert transcript.text == "Mock transcript from goal.wav."
    assert transcript.provider == "mock_stt"


def test_voice_service_accepts_audio_bytes():
    transcript = transcribe(b"audio")

    assert transcript.text
    assert transcript.confidence > 0


def test_voice_transcript_schema():
    transcript = VoiceTranscript(
        text="I want to improve my English speaking in three months",
        language="en",
        confidence=0.91,
        provider="mock",
        duration_seconds=4.2,
    )

    assert transcript.language == "en"
    with pytest.raises(ValidationError):
        VoiceTranscript(text="", language="en", confidence=0.91, provider="mock", duration_seconds=1)


def test_voice_api_returns_transcript():
    response = client.post(
        "/voice/transcribe",
        files={"file": ("goal.wav", b"fake-audio", "audio/wav")},
    )

    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == {"text", "language", "confidence", "provider", "duration_seconds"}
    assert payload["provider"] == "mock"


def test_transcript_can_be_used_as_goal():
    transcript = VoiceTranscript(
        text="I want to improve my English speaking in three months",
        language="en",
        confidence=0.91,
        provider="mock",
        duration_seconds=4.2,
    )

    goal = transcript_to_goal(transcript)

    assert goal == {"title": "I want to improve my English speaking in three months"}


def test_empty_audio_rejected():
    response = client.post(
        "/voice/transcribe",
        files={"file": ("empty.wav", b"", "audio/wav")},
    )

    assert response.status_code == 400
