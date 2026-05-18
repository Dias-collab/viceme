from app.schemas.voice import VoiceTranscript
from app.voice.base import SpeechToTextProvider


class MockSpeechToTextProvider(SpeechToTextProvider):
    provider_name = "mock_stt"

    def transcribe(self, audio_bytes: bytes, filename: str | None = None) -> VoiceTranscript:
        text = "Mock transcript from uploaded audio."
        if filename:
            text = f"Mock transcript from {filename}."
        return VoiceTranscript(
            text=text,
            language="en",
            confidence=0.9,
            provider=self.provider_name,
            duration_seconds=_estimate_duration(audio_bytes),
        )


def _estimate_duration(audio_bytes: bytes) -> float:
    if not audio_bytes:
        return 0.0
    return round(max(1.0, len(audio_bytes) / 16_000), 2)
