from app.llm.base import LLMProvider


class MockProvider(LLMProvider):
    provider_name = "mock"
    model_name = "mock"

    def complete(self, prompt: str) -> str:
        return f"Mock insight based on: {prompt[:180]}"
