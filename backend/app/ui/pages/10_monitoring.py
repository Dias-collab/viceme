from __future__ import annotations

import statistics
from typing import Any

import pandas as pd
import streamlit as st

from app.observability.quota import PROVIDER_MODEL_PRICING, price_per_1m
from app.db.repository import (
    load_latest_plan,
    load_latest_run_metrics,
    load_response_feedback,
    load_run_metric_summary,
    clear_traces,
    save_response_feedback,
)
from app.db.session import SessionLocal
from app.ui.auth import require_auth
from app.ui.theme import app_language, apply_theme, metric_card, page_header


st.set_page_config(page_title="ViceMe Monitoring", page_icon="VM", layout="wide")
apply_theme()
user_id = require_auth()
if app_language() == "RU":
    page_header(
        "Операционная видимость",
        "Monitoring",
        "Последние agent runs, LLM calls, fallback counts, пользовательские оценки и ресурсный снимок.",
    )
else:
    page_header(
        "Operational visibility",
        "Monitoring",
        "Latest agent runs, LLM calls, fallback counts, user ratings, and resource snapshot.",
    )


def _run_rows(records: list[Any]) -> list[dict[str, Any]]:
    rows = []
    for record in records:
        rows.append(
            {
                "id": record.id,
                "request_id": record.request_id,
                "flow": record.flow_name,
                "status": record.status,
                "duration_ms": record.duration_ms,
                "agents": record.agent_count,
                "llm_calls": record.llm_call_count,
                "tokens": record.tokens_estimated,
                "fallbacks": record.fallback_count,
                "cache_hits": getattr(record, "cache_hit_count", 0),
                "cache_misses": getattr(record, "cache_miss_count", 0),
                "errors": record.error_count,
                "started_at": record.started_at,
            }
        )
    return rows


def _feedback_rows(records: list[Any]) -> list[dict[str, Any]]:
    return [
        {
            "request_id": record.request_id,
            "plan_id": record.plan_id,
            "rating": record.rating,
            "usefulness": record.usefulness_score,
            "realism": record.realism_score,
            "comment": record.comment,
            "created_at": record.created_at,
        }
        for record in records
    ]


db = SessionLocal()
try:
    runs = load_latest_run_metrics(db, limit=25)
    summary = load_run_metric_summary(db, limit=50)
    feedback_records = load_response_feedback(db, limit=50)
    latest_plan = load_latest_plan(db, user_id) if user_id else None
finally:
    db.close()

feedback_rows = _feedback_rows(feedback_records)
ratings = [row["rating"] for row in feedback_rows]
usefulness = [row["usefulness"] for row in feedback_rows]
realism = [row["realism"] for row in feedback_rows]
latest_snapshot = summary.get("latest_resource_snapshot") or {}
quota = latest_snapshot.get("api_quota_estimate", {})

metric_cols = st.columns(6)
with metric_cols[0]:
    metric_card("Latest runs", str(summary["run_count"]), "Last 50 records")
with metric_cols[1]:
    metric_card("Avg latency", f'{summary["average_latency_ms"]} ms', "Orchestrator duration")
with metric_cols[2]:
    metric_card("Success rate", f'{summary["success_rate"]:.0%}', "Run status")
with metric_cols[3]:
    metric_card("LLM calls", str(summary["llm_call_count"]), "Across latest runs")
with metric_cols[4]:
    metric_card("Fallbacks", str(summary["fallback_count"]), "Invalid JSON/provider fallback")
with metric_cols[5]:
    avg_rating = statistics.mean(ratings) if ratings else 0
    metric_card("User rating", f"{avg_rating:.1f}/5" if ratings else "-", "ResponseFeedback")

cache_total = summary.get("cache_hit_count", 0) + summary.get("cache_miss_count", 0)
cache_hit_rate = (summary.get("cache_hit_count", 0) / cache_total) if cache_total else 0
st.caption(
    f"Cache hit rate: {cache_hit_rate:.0%} | quota today: "
    f"{(latest_snapshot.get('daily_quota') or {}).get('quota_remaining', 'unknown')} | "
    f"errors: {sum(getattr(record, 'error_count', 0) for record in runs)}"
)

snapshot_cols = st.columns(4)
with snapshot_cols[0]:
    st.metric("CPU percent", f'{latest_snapshot.get("cpu_percent", 0):.1f}%')
with snapshot_cols[1]:
    st.metric("Memory MB", f'{latest_snapshot.get("memory_mb", 0):.1f}')
with snapshot_cols[2]:
    st.metric("Token estimate", str(latest_snapshot.get("tokens_estimated", 0)))
with snapshot_cols[3]:
    st.metric("Cost estimate", f'${quota.get("estimated_cost_usd", 0):.6f}')

daily_quota = latest_snapshot.get("daily_quota", {})
with st.expander("Daily API quota tracking"):
    st.json(daily_quota)

# ── Cost Calculator ──────────────────────────────────────────────────────────
st.subheader("API Cost Calculator")
st.caption("Estimated cost per provider/model based on real public pricing (blended input+output, USD per 1M tokens).")

AVG_TOKENS_PER_PLAN = 1_500   # one full planning run (6 agents × ~250 tokens)
calc_requests = st.slider("Simulated planning runs", min_value=1, max_value=500, value=50, step=10)

pricing_rows = []
for key, rate in sorted(PROVIDER_MODEL_PRICING.items(), key=lambda x: x[1]):
    if ":" in key:
        prov, mdl = key.split(":", 1)
    else:
        prov, mdl = key, "—"
    total_tokens = calc_requests * AVG_TOKENS_PER_PLAN
    cost = (total_tokens / 1_000_000) * rate
    pricing_rows.append({
        "Provider": prov,
        "Model": mdl,
        "Rate ($/1M tokens)": f"${rate:.2f}",
        f"Cost for {calc_requests} runs": f"${cost:.4f}" if cost >= 0.0001 else "$0.0000 (local)",
    })

st.dataframe(pd.DataFrame(pricing_rows), use_container_width=True, hide_index=True)

today_cost = daily_quota.get("estimated_cost_today", 0.0)
today_tokens = daily_quota.get("tokens_today", 0)
st.info(
    f"**Today so far:** {today_tokens:,} tokens · **${today_cost:.6f} USD**  "
    f"(tracked from live API calls — Ollama = $0)"
)

if st.button("Clear traces", use_container_width=True):
    db = SessionLocal()
    try:
        deleted = clear_traces(db)
    finally:
        db.close()
    st.success(f"Cleared {deleted} agent trace rows.")

st.subheader("Latest runs")
run_rows = _run_rows(runs)
if run_rows:
    st.dataframe(pd.DataFrame(run_rows), use_container_width=True, hide_index=True)
else:
    st.info("No run metrics saved yet. Generate a goal plan or submit a daily check-in.")

st.subheader("Rate latest response")
request_options = [row["request_id"] for row in run_rows]
default_request = request_options[0] if request_options else ""
with st.form("response_feedback_form"):
    request_id = st.selectbox("request_id", request_options or [default_request], index=0)
    plan_id_value = latest_plan.id if latest_plan is not None else None
    plan_id = st.number_input("plan_id", min_value=0, value=int(plan_id_value or 0), step=1)
    cols = st.columns(3)
    with cols[0]:
        rating = st.slider("rating", min_value=1, max_value=5, value=4)
    with cols[1]:
        usefulness_score = st.slider("usefulness_score", min_value=1, max_value=5, value=4)
    with cols[2]:
        realism_score = st.slider("realism_score", min_value=1, max_value=5, value=4)
    comment = st.text_area("comment", placeholder="What was useful or unrealistic?")
    submitted = st.form_submit_button("Save feedback", use_container_width=True)
if submitted:
    if not request_id:
        st.error("No request_id is available yet.")
    else:
        db = SessionLocal()
        try:
            save_response_feedback(
                db,
                request_id=request_id,
                plan_id=plan_id or None,
                rating=rating,
                usefulness_score=usefulness_score,
                realism_score=realism_score,
                comment=comment,
            )
        finally:
            db.close()
        st.success("ResponseFeedback saved.")
        st.rerun()

st.subheader("User ratings")
if feedback_rows:
    rating_cols = st.columns(3)
    with rating_cols[0]:
        st.metric("Average rating", f"{statistics.mean(ratings):.1f}/5")
    with rating_cols[1]:
        st.metric("Average usefulness", f"{statistics.mean(usefulness):.1f}/5")
    with rating_cols[2]:
        st.metric("Average realism", f"{statistics.mean(realism):.1f}/5")
    st.dataframe(pd.DataFrame(feedback_rows), use_container_width=True, hide_index=True)
else:
    st.info("No user ratings saved yet.")

with st.expander("Latest resource snapshot"):
    st.json(latest_snapshot)
