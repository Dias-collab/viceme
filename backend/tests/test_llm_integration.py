import json

from app.agents.llm_utils import safe_llm_json_call
from app.llm.base import LLMProvider


class JsonProvider(LLMProvider):
    provider_name = "test_provider"
    model_name = "test-model"

    def __init__(self, response: str):
        self.response = response
        self.calls = 0

    def complete(self, prompt: str) -> str:
        self.calls += 1
        return self.response


def test_safe_llm_json_call_parses_json_with_trace():
    provider = JsonProvider('{"summary": "ok"}')

    payload, trace = safe_llm_json_call(provider, "Return JSON", {"summary": "fallback"})

    assert payload == {"summary": "ok"}
    assert provider.calls == 1
    assert trace["llm_used"] is True
    assert trace["provider"] == "test_provider"
    assert trace["model"] == "test-model"
    assert trace["fallback_used"] is False
    assert trace["tokens_estimated"] > 0


def test_safe_llm_json_call_extracts_json_from_text():
    provider = JsonProvider('Here is the answer:\n```json\n{"summary": "wrapped"}\n```')

    payload, trace = safe_llm_json_call(provider, "Return JSON", {"summary": "fallback"})

    assert payload == {"summary": "wrapped"}
    assert trace["fallback_used"] is False


def test_safe_llm_json_call_falls_back_on_invalid_json():
    provider = JsonProvider("not json")

    payload, trace = safe_llm_json_call(provider, "Return JSON", {"summary": "fallback"})

    assert payload == {"summary": "fallback"}
    assert trace["fallback_used"] is True
    assert trace["error"]
