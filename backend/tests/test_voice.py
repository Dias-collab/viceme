import pytest

from app.schemas.voice import VoiceTranscript
from app.voice.mock_provider import MockSpeechToTextProvider
from app.voice.service import get_stt_provider, transcribe
from app.voice.whisper_provider import WhisperSpeechToTextProvider


def test_voice_transcript_schema_accepts_mvp_fields():
    transcript = VoiceTranscript(
        text="I completed my minimum study task.",
        language="en",
        confidence=0.92,
        provider="mock_stt",
        duration_seconds=3.4,
    )

    assert transcript.text.startswith("I completed")


def test_mock_provider_transcribes_audio_bytes():
    transcript = MockSpeechToTextProvider().transcribe(b"audio-bytes", filename="reflection.wav")

    assert transcript.text == "Mock transcript from reflection.wav."
    assert transcript.provider == "mock_stt"
    assert transcript.duration_seconds >= 1.0


def test_voice_service_transcribe_uses_mock_by_default():
    transcript = transcribe(b"audio-bytes")

    assert transcript.provider == "mock_stt"


def test_get_stt_provider_rejects_unknown_provider():
    with pytest.raises(ValueError):
        get_stt_provider("unknown")


def test_whisper_provider_requires_api_key():
    with pytest.raises(ValueError):
        WhisperSpeechToTextProvider(api_key=None)


def test_whisper_provider_transcribes_with_openai_api(monkeypatch):
    captured = {}

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "text": "I want to practice English speaking every morning.",
                "language": "english",
                "duration": 4.2,
            }

    def fake_post(url, headers, data, files, timeout):
        captured["url"] = url
        captured["headers"] = headers
        captured["data"] = data
        captured["files"] = files
        captured["timeout"] = timeout
        return Response()

    monkeypatch.setattr("app.voice.whisper_provider.requests.post", fake_post)

    provider = WhisperSpeechToTextProvider(api_key="test-key", model="whisper-1")
    transcript = provider.transcribe(b"audio-bytes", filename="goal.wav")

    assert captured["url"] == "https://api.openai.com/v1/audio/transcriptions"
    assert captured["headers"]["Authorization"] == "Bearer test-key"
    assert captured["data"]["model"] == "whisper-1"
    assert captured["data"]["response_format"] == "verbose_json"
    assert captured["files"]["file"][0] == "goal.wav"
    assert transcript.text == "I want to practice English speaking every morning."
    assert transcript.language == "english"
    assert transcript.provider == "whisper"
    assert transcript.duration_seconds == 4.2
