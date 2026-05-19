import os
import requests

from app.config import Settings, get_settings
from app.llm.base import LLMProvider
from app.llm.mock_provider import MockProvider
from app.llm.ollama_provider import OllamaProvider
from app.llm.openai_provider import OpenAIProvider


class OpenAICompatibleProvider(OpenAIProvider):
    def __init__(
        self,
        provider_name: str,
        api_key: str | None,
        model: str,
        base_url: str,
    ):
        super().__init__(api_key=api_key, model=model, base_url=base_url)
        self.provider_name = provider_name


class ClaudeProvider(OpenAIProvider):
    provider_name = "claude"

    def __init__(self, api_key: str | None, model: str):
        if not api_key:
            raise ValueError("CLAUDE_API_KEY is required for this LLM provider")
        self.api_key = api_key
        self.model_name = model
        self.base_url = "https://api.anthropic.com/v1"
        self.timeout_seconds = 60

    def complete(self, prompt: str) -> str:
        response = requests.post(
            f"{self.base_url}/messages",
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            },
            json={
                "model": self.model_name,
                "max_tokens": 1024,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()

        # Track real token usage (Claude returns input_tokens + output_tokens)
        usage = payload.get("usage") or {}
        total_tokens = int(usage.get("input_tokens") or 0) + int(usage.get("output_tokens") or 0)
        if total_tokens:
            from app.observability.quota import quota_tracker
            quota_tracker.record(
                provider="claude",
                model=self.model_name,
                tokens=total_tokens,
            )

        content = payload.get("content", [])
        if content and isinstance(content, list):
            return str(content[0].get("text", "")).strip()
        return ""


def get_llm_provider(settings: Settings | None = None) -> LLMProvider:
    if settings is None and os.getenv("PYTEST_CURRENT_TEST"):
        return MockProvider()
    settings = settings or get_settings()
    provider = settings.llm_provider.strip().lower()

    if provider == "ollama":
        return OllamaProvider(
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
        )
    if provider == "openai":
        return OpenAIProvider(
            api_key=settings.openai_api_key,
            model=settings.openai_model,
        )
    if provider == "deepseek":
        return OpenAICompatibleProvider(
            provider_name="deepseek",
            api_key=settings.deepseek_api_key,
            model=settings.deepseek_model,
            base_url="https://api.deepseek.com/v1",
        )
    if provider == "claude":
        return ClaudeProvider(
            api_key=settings.claude_api_key,
            model=settings.claude_model,
        )
    if provider == "gemini":
        return OpenAICompatibleProvider(
            provider_name="gemini",
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        )
    if provider == "mock":
        return MockProvider()

    raise ValueError(
        "Unsupported LLM_PROVIDER. Use one of: ollama, openai, deepseek, claude, gemini, mock."
    )
