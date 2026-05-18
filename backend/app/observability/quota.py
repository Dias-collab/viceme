from __future__ import annotations

from datetime import date
from typing import Any


DEFAULT_DAILY_TOKEN_QUOTA = 200_000
DEFAULT_DAILY_REQUEST_QUOTA = 1_000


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
                "local_compute_used": local_compute_used,
                "quota": "not_applicable" if local_compute_used else self.token_quota,
            },
        )
        current["providers"][provider_key]["requests_today"] += requests
        current["providers"][provider_key]["tokens_today"] += tokens
        current["estimated_cost_today"] = round(_estimate_cost(current["tokens_today"], local_compute_used), 6)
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
        if provider == "ollama" or local_compute_used:
            payload["local_compute_used"] = True
            payload["quota"] = "not_applicable"
            payload["quota_remaining"] = "not_applicable"
        else:
            payload["local_compute_used"] = False
            payload["quota"] = self.token_quota
        payload["provider"] = provider
        payload["model"] = model
        return payload

    def reset(self) -> None:
        self._by_day.clear()


def _estimate_cost(tokens: int, local_compute_used: bool) -> float:
    if local_compute_used:
        return 0.0
    return (tokens / 1_000_000) * 0.15


quota_tracker = DailyQuotaTracker()
