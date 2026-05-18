from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class LLMResponse:
    text: str
    provider: str
    model: str | None = None
    raw: dict | None = None


class LLMProvider(ABC):
    provider_name = "base"
    model_name: str | None = None

    @abstractmethod
    def complete(self, prompt: str) -> str:
        raise NotImplementedError

    def generate(self, prompt: str) -> LLMResponse:
        return LLMResponse(
            text=self.complete(prompt),
            provider=self.provider_name,
            model=self.model_name,
        )
