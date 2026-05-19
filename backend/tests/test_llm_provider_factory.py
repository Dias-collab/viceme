import pytest

from app.config import Settings
from app.llm.mock_provider import MockProvider
from app.llm.ollama_provider import OllamaProvider
from app.llm.openai_provider import OpenAIProvider
from app.llm.provider_factory import get_llm_provider


def test_default_llm_provider_is_ollama(monkeypatch):
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    provider = get_llm_provider(Settings())

    assert isinstance(provider, OllamaProvider)
    assert provider.base_url == "http://localhost:11434"
    assert provider.model_name == "qwen3:0.6b"


def test_mock_provider_can_be_selected():
    provider = get_llm_provider(Settings(llm_provider="mock"))

    assert isinstance(provider, MockProvider)
    assert "Mock insight" in provider.complete("hello")


def test_openai_provider_can_be_selected_with_api_key():
    provider = get_llm_provider(
        Settings(
            llm_provider="openai",
            openai_api_key="test-key",
            openai_model="gpt-5-mini",
        )
    )

    assert isinstance(provider, OpenAIProvider)
    assert provider.model_name == "gpt-5-mini"


def test_openai_provider_requires_api_key():
    with pytest.raises(ValueError):
        get_llm_provider(Settings(llm_provider="openai", openai_api_key=None))


def test_unknown_llm_provider_is_rejected():
    with pytest.raises(ValueError):
        get_llm_provider(Settings(llm_provider="unknown"))
