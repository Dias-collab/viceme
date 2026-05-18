from __future__ import annotations

import json
import re
from time import perf_counter
from typing import Any

from app.llm.base import LLMProvider
from app.observability.tracing import LLMCallTrace
from app.observability.quota import quota_tracker
from app.observability.ttl_cache import TTLCache, stable_cache_key
from app.safety.pii import redact_pii


_LLM_JSON_CACHE = TTLCache[tuple[dict[str, Any], dict]](ttl_seconds=600, max_size=128)


def safe_llm_json_call(
    llm: LLMProvider,
    prompt: str,
    fallback: dict[str, Any],
) -> tuple[dict[str, Any], dict]:
    provider = getattr(llm, "provider_name", llm.__class__.__name__)
    model = getattr(llm, "model_name", None)
    cache_key = stable_cache_key(
        "llm_json",
        {
            "provider": provider,
            "model": model,
            "provider_identity": repr(llm),
            "provider_state": getattr(llm, "__dict__", {}),
            "prompt": prompt,
        },
    )
    cached = _LLM_JSON_CACHE.get_or_set(cache_key, lambda: _uncached_safe_llm_json_call(llm, prompt, fallback))
    result, trace = cached.value
    trace = {**trace, "cache_hit": cached.cache_hit, "cache_miss": not cached.cache_hit, "cache_key": cache_key}
    return result, trace


def _uncached_safe_llm_json_call(
    llm: LLMProvider,
    prompt: str,
    fallback: dict[str, Any],
) -> tuple[dict[str, Any], dict]:
    started = perf_counter()
    provider = getattr(llm, "provider_name", llm.__class__.__name__)
    model = getattr(llm, "model_name", None)
    try:
        response = llm.complete(prompt)
        latency_ms = round((perf_counter() - started) * 1000, 2)
        payload = _extract_json_object(response)
        fallback_used = payload is None
        result = payload if payload is not None else fallback
        trace = LLMCallTrace(
            llm_used=True,
            provider=provider,
            model=model,
            latency_ms=latency_ms,
            prompt_preview=redact_pii(prompt)[:500],
            response_preview=redact_pii(str(response))[:500],
            success=payload is not None,
            error=None if payload is not None else "LLM response did not contain valid JSON.",
            tokens_estimated=_estimate_tokens(prompt, str(response)),
            fallback_used=fallback_used,
        )
        trace_payload = trace.model_dump(mode="json")
        trace_payload["quota"] = quota_tracker.record(
            provider=provider,
            model=model,
            tokens=trace.tokens_estimated,
            local_compute_used=provider == "ollama",
        )
        return result, trace_payload
    except Exception as exc:
        latency_ms = round((perf_counter() - started) * 1000, 2)
        trace = LLMCallTrace(
            llm_used=True,
            provider=provider,
            model=model,
            latency_ms=latency_ms,
            prompt_preview=redact_pii(prompt)[:500],
            response_preview="",
            success=False,
            error=str(exc),
            tokens_estimated=_estimate_tokens(prompt, ""),
            fallback_used=True,
        )
        trace_payload = trace.model_dump(mode="json")
        trace_payload["quota"] = quota_tracker.record(
            provider=provider,
            model=model,
            tokens=trace.tokens_estimated,
            local_compute_used=provider == "ollama",
        )
        return fallback, trace_payload


def _extract_json_object(text: str) -> dict[str, Any] | None:
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        pass
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    if fenced:
        try:
            parsed = json.loads(fenced.group(1))
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            pass
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            parsed = json.loads(text[start : end + 1])
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            return None
    return None


def _estimate_tokens(prompt: str, response: str) -> int:
    return max(1, round((len(prompt) + len(response)) / 4))
