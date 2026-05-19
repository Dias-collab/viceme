from __future__ import annotations

import html
from typing import Any

import streamlit as st

from app.db.repository import load_latest_plan
from app.db.session import SessionLocal, init_db
from app.ui.auth import current_user_id
from app.ui.theme import app_language, apply_theme, metric_card, page_header, pills


st.set_page_config(page_title="ViceMe Generated Plan", page_icon="VM", layout="wide")
apply_theme()


def _t(en: str, ru: str) -> str:
    return ru if app_language() == "RU" else en


def _render_html(markup: str) -> None:
    cleaned = "\n".join(line.strip() for line in markup.splitlines() if line.strip())
    st.markdown(cleaned, unsafe_allow_html=True)


def _load_latest_payload() -> tuple[Any | None, dict[str, Any] | None]:
    user_id = current_user_id() or "streamlit-demo-user"
    init_db()
    db = SessionLocal()
    try:
        latest = load_latest_plan(db, user_id)
        if latest is None:
            return None, None
        payload = latest.payload if isinstance(latest.payload, dict) else {}
        backend_result = payload.get("backend_result")
        return latest, backend_result if isinstance(backend_result, dict) else None
    finally:
        db.close()


def _daily_plan(planning: dict[str, Any]) -> dict[str, list[str]]:
    daily = planning.get("daily_plan", {})
    if not isinstance(daily, dict):
        return {"minimum": [], "normal": [], "overachievement": []}
    return {
        "minimum": [str(item) for item in daily.get("minimum", [])],
        "normal": [str(item) for item in daily.get("normal", [])],
        "overachievement": [str(item) for item in daily.get("overachievement", [])],
    }


def _feasibility(result: dict[str, Any]) -> dict[str, Any]:
    payload = (result.get("feasibility") or {}).get("feasibility", {})
    score = payload.get("feasibility_score", 0.0)
    try:
        score = round(float(score) * 100) if float(score) <= 1 else round(float(score))
    except (TypeError, ValueError):
        score = 0
    return {
        "score": score,
        "risk": str(payload.get("overload_risk", "unknown")).title(),
        "recommendation": str(payload.get("recommendation", "Review plan capacity before execution.")),
        "reasoning": str(payload.get("reasoning", "")),
    }


def _citations(result: dict[str, Any]) -> list[dict[str, Any]]:
    citations = (result.get("knowledge") or {}).get("citations", [])
    return citations if isinstance(citations, list) else []


def _warnings(result: dict[str, Any]) -> list[str]:
    planning = result.get("planning") or {}
    values = [
        *result.get("warnings", []),
        *(result.get("feasibility") or {}).get("warnings", []),
        *planning.get("risks", []),
    ]
    return list(dict.fromkeys(str(item) for item in values if item))


def _llm_summary(result: dict[str, Any]) -> tuple[int, list[str]]:
    traces = result.get("agent_traces", [])
    if not isinstance(traces, list):
        return 0, []
    llm_traces = [trace for trace in traces if trace.get("llm_used")]
    labels = []
    for trace in llm_traces[:4]:
        agent = trace.get("name") or trace.get("agent_name") or "agent"
        provider = trace.get("llm_provider") or "provider"
        model = trace.get("llm_model") or "model"
        labels.append(f"{agent}: {provider}/{model}")
    return len(llm_traces), labels


def _render_tier(title: str, items: list[str], accent: str) -> None:
    if not items:
        items = [_t("No item generated for this tier.", "Для этого уровня пункт не создан.")]
    rows = "".join(
        f"""
        <div class="vm-plan-step" style="border-left:4px solid {accent};">
            <strong>{index:02d}</strong>
            <span>{html.escape(item)}</span>
        </div>
        """
        for index, item in enumerate(items, start=1)
    )
    _render_html(
        f"""
        <div class="vm-soft-panel">
            <div class="vm-card-title">{html.escape(title)}</div>
            {rows}
        </div>
        """
    )


def _render_proposals(result: dict[str, Any]) -> None:
    proposals = result.get("schedule_change_proposals") or []
    if not proposals:
        st.info(_t("No schedule proposals were created for this plan.", "Для этого плана нет предложений по расписанию."))
        return
    for index, proposal in enumerate(proposals[:5], start=1):
        change_type = proposal.get("change_type", "proposal")
        status = proposal.get("status", "proposed")
        risk = proposal.get("risk_level", "unknown")
        reason = proposal.get("reason", "")
        _render_html(
            f"""
            <div class="vm-soft-panel">
                <div class="vm-card-title">Proposal {index}: {html.escape(str(change_type))}</div>
                <div class="vm-card-note">Risk: {html.escape(str(risk)).title()} | Status: {html.escape(str(status))}</div>
                <div class="vm-card-note">{html.escape(str(reason))}</div>
            </div>
            """
        )


def _render_main_result(daily: dict[str, list[str]], planning: dict[str, Any], warnings: list[str]) -> None:
    next_action = daily["minimum"][0] if daily["minimum"] else _t(
        "Complete one short focused session today.",
        "Сделать одну короткую фокус-сессию сегодня.",
    )
    why = str(planning.get("why_this_plan") or planning.get("summary") or "")
    _render_html(
        f"""
        <div class="vm-recommendation">
            <div class="vm-card-title">{_t("Generated result", "Сгенерированный результат")}</div>
            <div class="vm-card-value" style="font-size:1.32rem;">{html.escape(next_action)}</div>
            <div class="vm-card-note">{html.escape(why[:320])}{"..." if len(why) > 320 else ""}</div>
        </div>
        """
    )

    st.subheader(_t("Plan for execution", "План для выполнения"))
    col_min, col_normal, col_over = st.columns(3)
    with col_min:
        st.markdown("### Minimum")
        for item in daily["minimum"] or [_t("No minimum item generated.", "Минимальный пункт не создан.")]:
            st.success(item)
    with col_normal:
        st.markdown("### Normal")
        for item in daily["normal"] or [_t("No normal item generated.", "Пункт нормы не создан.")]:
            st.info(item)
    with col_over:
        st.markdown("### Overachievement")
        for item in daily["overachievement"] or [_t("No overachievement item generated.", "Пункт перевыполнения не создан.")]:
            st.warning(item)

    if warnings:
        with st.expander(_t("Warnings that affected this plan", "Предупреждения, которые повлияли на план"), expanded=False):
            for warning in warnings:
                st.warning(warning)


page_header(
    _t("Demo result screen", "Экран результата для демо"),
    _t("Generated Plan", "Generated Plan"),
    _t(
        "One focused page for the video demo: feasibility, plan tiers, RAG sources, proposals, and LLM traces.",
        "Одна страница для видео: реализуемость, уровни плана, RAG-источники, proposals и LLM traces.",
    ),
)

latest_plan, result = _load_latest_payload()
if not result:
    st.info(_t("No generated plan found yet. Generate a plan first, then return to this page.", "Сначала сгенерируй план, потом вернись на эту страницу."))
    st.page_link("pages/3_goal_planning.py", label=_t("Open Goal Planning", "Открыть Goal Planning"), use_container_width=True)
    st.stop()

planning = result.get("planning") or {}
goal_payload = result.get("goal") or {}
goal_title = ""
if isinstance(goal_payload, dict):
    goal_title = str(goal_payload.get("title") or "")
goal_title = goal_title or getattr(latest_plan, "title", "") or _t("Generated goal plan", "Сгенерированный план цели")
daily = _daily_plan(planning)
feasibility = _feasibility(result)
warnings = _warnings(result)
citations = _citations(result)
llm_count, llm_labels = _llm_summary(result)

_render_html(
    f"""
    <div class="vm-recommendation">
        <div class="vm-card-title">{_t("Goal", "Цель")}</div>
        <div class="vm-card-value" style="font-size:1.45rem;">{html.escape(goal_title)}</div>
        <div class="vm-card-note">{html.escape(str(planning.get("why_this_plan") or feasibility["recommendation"]))}</div>
    </div>
    """
)

metric_cols = st.columns(5)
with metric_cols[0]:
    metric_card(_t("Feasibility", "Реализуемость"), f'{feasibility["score"]}%', f'Risk: {feasibility["risk"]}')
with metric_cols[1]:
    metric_card("LLM calls", str(llm_count), "Provider trace")
with metric_cols[2]:
    metric_card("Sources", str(len(citations)), "RAG citations")
with metric_cols[3]:
    metric_card("Warnings", str(len(warnings)), "Safety signals")
with metric_cols[4]:
    metric_card("Proposals", str(len(result.get("schedule_change_proposals") or [])), "Governance")

if llm_labels:
    pills(llm_labels)

_render_main_result(daily, planning, warnings)

st.divider()

tab_plan, tab_sources, tab_governance, tab_trace = st.tabs(
    [
        _t("Plan", "План"),
        _t("RAG Sources", "RAG источники"),
        _t("Proposals", "Proposals"),
        _t("Trace", "Trace"),
    ]
)

with tab_plan:
    tier_cols = st.columns(3)
    with tier_cols[0]:
        _render_tier(_t("Minimum", "Минимум"), daily["minimum"], "#35b779")
    with tier_cols[1]:
        _render_tier(_t("Normal", "Норма"), daily["normal"], "#2563eb")
    with tier_cols[2]:
        _render_tier(_t("Overachievement", "Перевыполнение"), daily["overachievement"], "#7c5cfc")

    st.subheader(_t("Weekly / Monthly structure", "Недельная / месячная структура"))
    col_week, col_month = st.columns(2)
    with col_week:
        st.markdown("**Weekly plan**")
        for item in planning.get("weekly_plan", []):
            st.markdown(f"- {item}")
    with col_month:
        st.markdown("**Monthly plan**")
        for item in planning.get("monthly_plan", []):
            st.markdown(f"- {item}")

    if warnings:
        st.subheader(_t("Warnings", "Предупреждения"))
        for warning in warnings:
            st.warning(warning)

with tab_sources:
    if not citations:
        st.info(_t("No RAG citations found in this result.", "В этом результате нет RAG citations."))
    for citation in citations:
        st.markdown(f"- **{citation.get('source', 'source')}** | score: `{citation.get('score', '-')}`")
    with st.expander(_t("Knowledge payload", "Knowledge payload")):
        st.json(result.get("knowledge", {}))

with tab_governance:
    st.caption(_t("Agents propose schedule changes. The orchestrator validates and records decisions.", "Агенты предлагают изменения расписания. Orchestrator валидирует и записывает решения."))
    _render_proposals(result)

with tab_trace:
    traces = result.get("agent_traces", [])
    if traces:
        st.dataframe(
            [
                {
                    "agent": trace.get("name") or trace.get("agent_name"),
                    "status": trace.get("status", "success"),
                    "llm_used": trace.get("llm_used", False),
                    "provider": trace.get("llm_provider"),
                    "model": trace.get("llm_model"),
                    "fallback": trace.get("llm_fallback_used", False),
                    "latency_ms": trace.get("llm_latency_ms") or trace.get("latency_ms"),
                }
                for trace in traces
            ],
            use_container_width=True,
            hide_index=True,
        )
    with st.expander(_t("Full backend result", "Полный backend result")):
        st.json(result)
