from abc import ABC, abstractmethod

from app.schemas.voice import VoiceTranscript


class SpeechToTextProvider(ABC):
    provider_name = "base"

    @abstractmethod
    def transcribe(self, audio_bytes: bytes, filename: str | None = None) -> VoiceTranscript:
        raise NotImplementedError
