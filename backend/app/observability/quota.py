from __future__ import annotations

from datetime import date
from typing import Any


DEFAULT_DAILY_TOKEN_QUOTA = 200_000
DEFAULT_DAILY_REQUEST_QUOTA = 1_000

# Blended input+output price per 1M tokens (USD), May 2026
# Blended = (input_price * ~0.7 + output_price * ~0.3) rough ratio for planning prompts
PROVIDER_MODEL_PRICING: dict[str, float] = {
    # OpenAI
    "openai:gpt-5-mini":              0.80,
    "openai:gpt-4.1-mini":            1.00,
    "openai:gpt-4o-mini":             0.38,
    "openai:gpt-4o":                  7.50,
    "openai:gpt-4.1":                10.00,
    # Anthropic Claude
    "claude:claude-sonnet-4-6":       9.00,
    "claude:claude-3-5-sonnet-latest":9.00,
    "claude:claude-3-haiku-20240307": 0.80,
    "claude:claude-3-opus-latest":   45.00,
    # DeepSeek
    "deepseek:deepseek-chat":         0.21,
    "deepseek:deepseek-reasoner":     1.50,
    # Gemini
    "gemini:gemini-1.5-flash":        0.19,
    "gemini:gemini-1.5-pro":          3.13,
    "gemini:gemini-2.0-flash":        0.19,
    # Local / free
    "ollama":                         0.0,
    "mock":                           0.0,
}

DEFAULT_RATE_PER_1M = 0.50  # fallback for unknown models


def price_per_1m(provider: str, model: str | None) -> float:
    """Return blended USD price per 1M tokens for a given provider+model."""
    provider = (provider or "").lower().strip()
    if provider in ("ollama", "mock"):
        return 0.0
    key = f"{provider}:{(model or '').strip()}"
    if key in PROVIDER_MODEL_PRICING:
        return PROVIDER_MODEL_PRICING[key]
    # partial match on provider only
    for k, v in PROVIDER_MODEL_PRICING.items():
        if k.startswith(f"{provider}:"):
            return v
    return DEFAULT_RATE_PER_1M


class DailyQuotaTracker:
    def __init__(
        self,
        request_quota: int = DEFAULT_DAILY_REQUEST_QUOTA,
        token_quota: int = DEFAULT_DAILY_TOKEN_QUOTA,
    ):
        self.request_quota = request_quota
        self.token_quota = token_quota
        self._by_day: dict[str, dict[str, Any]] = {}

    def record(
        self,
        *,
        provider: str,
        model: str | None,
        tokens: int = 0,
        requests: int = 1,
        local_compute_used: bool = False,
    ) -> dict[str, Any]:
        today = date.today().isoformat()
        local_compute_used = local_compute_used or provider.lower() in ("ollama", "mock")
        rate = price_per_1m(provider, model)
        current = self._by_day.setdefault(
            today,
            {
                "date": today,
                "requests_today": 0,
                "tokens_today": 0,
                "estimated_cost_today": 0.0,
                "quota_remaining": self.token_quota,
                "providers": {},
            },
        )
        current["requests_today"] += requests
        current["tokens_today"] += tokens
        provider_key = f"{provider}:{model or 'default'}"
        current["providers"].setdefault(
            provider_key,
            {
                "provider": provider,
                "model": model,
                "requests_today": 0,
                "tokens_today": 0,
                "estimated_cost_usd": 0.0,
                "rate_per_1m_usd": rate,
                "local_compute_used": local_compute_used,
                "quota": "not_applicable" if local_compute_used else self.token_quota,
            },
        )
        entry = current["providers"][provider_key]
        entry["requests_today"] += requests
        entry["tokens_today"] += tokens
        entry["estimated_cost_usd"] = round(_cost(entry["tokens_today"], rate), 6)

        # Aggregate cost across all providers
        current["estimated_cost_today"] = round(
            sum(p["estimated_cost_usd"] for p in current["providers"].values()), 6
        )
        current["quota_remaining"] = (
            "not_applicable" if local_compute_used else max(self.token_quota - current["tokens_today"], 0)
        )
        return self.snapshot(provider=provider, model=model, local_compute_used=local_compute_used)

    def snapshot(
        self,
        *,
        provider: str | None = None,
        model: str | None = None,
        local_compute_used: bool = False,
    ) -> dict[str, Any]:
        today = date.today().isoformat()
        current = self._by_day.get(
            today,
            {
                "date": today,
                "requests_today": 0,
                "tokens_today": 0,
                "estimated_cost_today": 0.0,
                "quota_remaining": self.token_quota,
                "providers": {},
            },
        )
        payload = dict(current)
        payload["providers"] = list(current.get("providers", {}).values())
        is_local = local_compute_used or (provider or "").lower() in ("ollama", "mock")
        if is_local:
            payload["local_compute_used"] = True
            payload["quota"] = "not_applicable"
            payload["quota_remaining"] = "not_applicable"
        else:
            payload["local_compute_used"] = False
            payload["quota"] = self.token_quota
        payload["provider"] = provider
        payload["model"] = model
        payload["rate_per_1m_usd"] = price_per_1m(provider or "", model)
        return payload

    def reset(self) -> None:
        self._by_day.clear()


def _cost(tokens: int, rate_per_1m: float) -> float:
    return (tokens / 1_000_000) * rate_per_1m


quota_tracker = DailyQuotaTracker()
