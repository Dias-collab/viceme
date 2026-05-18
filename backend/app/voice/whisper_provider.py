from io import BytesIO
from mimetypes import guess_type

import requests

from app.schemas.voice import VoiceTranscript
from app.voice.base import SpeechToTextProvider


class WhisperSpeechToTextProvider(SpeechToTextProvider):
    provider_name = "whisper"

    def __init__(
        self,
        api_key: str | None,
        model: str = "whisper-1",
        base_url: str = "https://api.openai.com/v1",
        timeout_seconds: int = 120,
    ):
        if not api_key:
            raise ValueError("OPENAI_API_KEY is required when VOICE_PROVIDER=whisper")
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def transcribe(self, audio_bytes: bytes, filename: str | None = None) -> VoiceTranscript:
        if not audio_bytes:
            raise ValueError("Audio file is empty")

        filename = filename or "audio.wav"
        content_type = guess_type(filename)[0] or "application/octet-stream"
        response = requests.post(
            f"{self.base_url}/audio/transcriptions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            data={
                "model": self.model,
                "response_format": "verbose_json",
            },
            files={
                "file": (filename, BytesIO(audio_bytes), content_type),
            },
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()
        text = str(payload.get("text", "")).strip()
        if not text:
            raise ValueError("Whisper returned an empty transcript")

        duration = payload.get("duration")
        return VoiceTranscript(
            text=text,
            language=str(payload.get("language") or "unknown"),
            confidence=_confidence_from_payload(payload),
            provider=self.provider_name,
            duration_seconds=float(duration if duration is not None else _estimate_duration(audio_bytes)),
        )


def _confidence_from_payload(payload: dict) -> float:
    if "confidence" in payload:
        return max(0.0, min(1.0, float(payload["confidence"])))
    return 0.9 if payload.get("text") else 0.0


def _estimate_duration(audio_bytes: bytes) -> float:
    return round(max(1.0, len(audio_bytes) / 16_000), 2)
