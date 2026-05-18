from app.config import get_settings
from app.schemas.voice import VoiceTranscript
from app.voice.base import SpeechToTextProvider
from app.voice.mock_provider import MockSpeechToTextProvider
from app.voice.whisper_provider import WhisperSpeechToTextProvider


def get_stt_provider(provider: str = "mock") -> SpeechToTextProvider:
    if provider == "mock":
        return MockSpeechToTextProvider()
    if provider == "whisper":
        settings = get_settings()
        return WhisperSpeechToTextProvider(
            api_key=settings.openai_api_key,
            model=settings.whisper_model,
        )
    raise ValueError(f"Unsupported speech-to-text provider: {provider}")


def transcribe(
    audio_bytes: bytes,
    filename: str | None = None,
    provider: str = "mock",
    stt_provider: SpeechToTextProvider | None = None,
) -> VoiceTranscript:
    selected_provider = stt_provider or get_stt_provider(provider)
    return selected_provider.transcribe(audio_bytes=audio_bytes, filename=filename)


def transcript_to_goal(transcript: VoiceTranscript) -> dict:
    return {"title": transcript.text}
