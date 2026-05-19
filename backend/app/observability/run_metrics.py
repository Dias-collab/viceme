from __future__ import annotations

import os
from datetime import datetime
from time import perf_counter
from typing import Any

from sqlalchemy.orm import Session

from app.db.repository import save_run_metrics
from app.observability.quota import price_per_1m, quota_tracker


def start_timer() -> tuple[datetime, float]:
    return datetime.now(), perf_counter()


def record_run_metrics(
    db: Session | None,
    *,
    flow_name: str,
    started_at: datetime,
    timer_started_at: float,
    result: dict[str, Any],
    status: str = "success",
) -> dict[str, Any] | None:
    if db is None:
        return None
    finished_at = datetime.now()
    duration_ms = round((perf_counter() - timer_started_at) * 1000)
    traces = result.get("agent_traces", [])
    tokens_estimated = sum(_as_int(trace.get("tokens_estimated")) for trace in traces)
    fallback_count = sum(1 for trace in traces if trace.get("llm_fallback_used"))
    cache_hit_count = sum(1 for trace in traces if trace.get("cache_hit"))
    cache_miss_count = sum(1 for trace in traces if trace.get("cache_miss"))
    error_count = len(result.get("errors", [])) + sum(
        1 for trace in traces if str(trace.get("status", "success")).lower() != "success"
    )
    metrics = {
        "request_id": str(result.get("request_id") or ""),
        "flow_name": flow_name,
        "started_at": started_at,
        "finished_at": finished_at,
        "duration_ms": duration_ms,
        "status": "error" if error_count and status == "success" else status,
        "agent_count": len(traces),
        "llm_call_count": sum(1 for trace in traces if trace.get("llm_used")),
        "tokens_estimated": tokens_estimated,
        "fallback_count": fallback_count,
        "error_count": error_count,
        "cache_hit_count": cache_hit_count,
        "cache_miss_count": cache_miss_count,
        "resource_snapshot": get_resource_snapshot(tokens_estimated, traces=traces),
    }
    record = save_run_metrics(db, metrics)
    return {
        **metrics,
        "id": record.id,
        "started_at": started_at.isoformat(),
        "finished_at": finished_at.isoformat(),
    }


def get_resource_snapshot(tokens_estimated: int = 0, traces: list[dict] | None = None) -> dict[str, Any]:
    traces = traces or []
    llm_trace = next((trace for trace in reversed(traces) if trace.get("llm_used")), {})
    provider = llm_trace.get("llm_provider")
    model = llm_trace.get("llm_model")
    local_compute_used = provider == "ollama"
    return {
        "cpu_percent": _cpu_percent(),
        "memory_mb": _memory_mb(),
        "tokens_estimated": tokens_estimated,
        "cache": {
            "cache_hit_count": sum(1 for trace in traces if trace.get("cache_hit")),
            "cache_miss_count": sum(1 for trace in traces if trace.get("cache_miss")),
        },
        "daily_quota": quota_tracker.snapshot(
            provider=provider,
            model=model,
            local_compute_used=local_compute_used,
        ),
        "api_quota_estimate": {
            "tokens": tokens_estimated,
            "estimated_cost_usd": 0.0 if local_compute_used else _rough_cost_estimate(
                tokens_estimated, provider or "", model
            ),
            "rate_per_1m_usd": 0.0 if local_compute_used else price_per_1m(provider or "", model),
            "local_compute_used": local_compute_used,
            "quota": "not_applicable" if local_compute_used else "estimated",
            "note": "Real price per model. Local Ollama cost = $0.",
        },
    }


def _cpu_percent() -> float:
    try:
        import psutil  # type: ignore

        return round(float(psutil.cpu_percent(interval=0.0)), 2)
    except Exception:
        try:
            load_1m = os.getloadavg()[0]
            cpu_count = os.cpu_count() or 1
            return round(min((load_1m / cpu_count) * 100, 100), 2)
        except Exception:
            return 0.0


def _memory_mb() -> float:
    try:
        import psutil  # type: ignore

        return round(psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024), 2)
    except Exception:
        return 0.0


def _rough_cost_estimate(tokens_estimated: int, provider: str = "", model: str | None = None) -> float:
    rate = price_per_1m(provider, model)
    return round((tokens_estimated / 1_000_000) * rate, 6)


def _as_int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0
