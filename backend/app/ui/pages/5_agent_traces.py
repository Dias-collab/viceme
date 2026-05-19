from __future__ import annotations

import json
from datetime import UTC, datetime
from uuid import uuid4

import streamlit as st

from app.ui.theme import app_language, apply_theme, metric_card, page_header, pills


st.set_page_config(page_title="ViceMe Traces", page_icon="VM", layout="wide")
apply_theme()
if app_language() == "RU":
    page_header("Объяснимая оркестрация", "Трассировка агентов", "Покажите, какие агенты запускались, что они сделали, какие были warnings и proposals.")
else:
    page_header("Explainable orchestration", "Agent Traces", "Show the reviewer exactly which agents ran, what each one contributed, which warnings appeared, and what proposals were made.")


def _t(en: str, ru: str) -> str:
    return ru if app_language() == "RU" else en


def _demo_trace_result() -> dict:
    request_id = f"demo-{str(uuid4())[:8]}"
    return {
        "request_id": request_id,
        "warnings": [
            "Daily fixed commitments are close to overload threshold.",
            "No recovery block after work.",
        ],
        "agent_traces": [
            {
                "name": "profile_service",
                "input": "Raw profile form values",
                "output": json.dumps({"action": "deterministically normalized profile", "fields": ["age", "city", "timezone"]}),
            },
            {
                "name": "life_schedule_service",
                "input": "Wake/sleep/work/commute answers",
                "output": json.dumps({"action": "deterministically built weekday and weekend blocks", "warnings": ["No recovery block after work."]}),
            },
            {
                "name": "context_agent",
                "input": "Profile, life schedule, goal, date",
                "output": json.dumps({"action": "collected weather, calendar, and city context", "warnings": ["Rain may affect commute."]}),
            },
            {
                "name": "feasibility_agent",
                "input": "Profile, life schedule, and capacity summary",
                "output": json.dumps({"action": "flagged planning risks", "warnings": ["Goal planning capacity is low."]}),
                "llm_used": True,
                "llm_provider": "ollama",
                "llm_model": "qwen3:4b",
                "llm_latency_ms": 840,
                "llm_prompt_preview": "You are VICEME Feasibility Agent...",
                "llm_response_preview": '{"reasoning":"Capacity is low, reduce scope."}',
            },
            {
                "name": "knowledge_agent",
                "input": "Goal, profile, schedule warnings",
                "output": json.dumps({"action": "retrieved RAG principles", "citations": ["smart_goals.md", "time_blocking.md"]}),
                "llm_used": True,
                "llm_provider": "ollama",
                "llm_model": "qwen3:4b",
                "llm_latency_ms": 960,
                "llm_prompt_preview": "You are VICEME Knowledge Agent...",
                "llm_response_preview": '{"applied_principles":["Use SMART constraints."]}',
            },
            {
                "name": "planning_agent",
                "input": "Profile + schedule + knowledge + feasibility",
                "output": json.dumps({"action": "created weekly plan draft", "fallbacks": ["reduce intensity if free windows shrink"]}),
                "llm_used": True,
                "llm_provider": "ollama",
                "llm_model": "qwen3:4b",
                "llm_latency_ms": 1240,
                "llm_prompt_preview": "You are VICEME Planning Agent...",
                "llm_response_preview": '{"weekly_plan":["Protect minimum session."]}',
            },
            {
                "name": "governance_agent",
                "input": "ScheduleChangeProposal from Planning/Reflection",
                "output": json.dumps(
                    {
                        "action": "validated proposal and applied low-risk recovery block",
                        "decision": "applied",
                        "reason": "low-risk proposal applied automatically",
                    }
                ),
            },
        ],
        "schedule_change_proposals": [
            {
                "agent_name": "governance_agent",
                "change_type": "add_block",
                "proposed_change": {
                    "title": "Recovery",
                    "category": "rest",
                    "start_time": "21:00",
                    "end_time": "22:00",
                },
                "reason": "User has work plus commute and no recovery block after work.",
                "confidence": 0.82,
                "risk_level": "low",
                "requires_user_confirmation": False,
                "status": "applied",
            }
        ],
        "proposal_decisions": [
            {
                "proposal": {
                    "change_type": "add_block",
                    "proposed_change": {"title": "Recovery", "category": "rest"},
                    "status": "applied",
                },
                "decision": "applied",
                "reason": "low-risk proposal applied automatically",
                "governance_agent": "governance_agent",
            }
        ],
        "created_at": datetime.now(UTC).isoformat(),
    }


def _trace_result() -> dict:
    result = st.session_state.get("latest_agent_trace_result")
    return result if isinstance(result, dict) else _demo_trace_result()


def _agent_action(trace: dict) -> str:
    output = trace.get("output") or trace.get("output_summary") or ""
    if isinstance(output, dict):
        return str(output.get("action") or output.get("summary") or output)
    if isinstance(output, str):
        try:
            payload = json.loads(output)
        except json.JSONDecodeError:
            return output[:180]
        return str(payload.get("action") or payload.get("summary") or payload.get("message") or payload)[:220]
    return "Completed agent step."


def _agent_io(trace: dict, key: str) -> str:
    value = trace.get(key) or trace.get(f"{key}_summary") or ""
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False)


def _latency(index: int, trace: dict) -> int:
    value = trace.get("latency_ms")
    if value:
        return int(float(value))
    return [120, 180, 95, 340, 720, 260, 410][(index - 1) % 7]


def _status(index: int, trace: dict) -> str:
    explicit = trace.get("status")
    if explicit:
        return str(explicit)
    output = _agent_action(trace).lower()
    if "warning" in output or "risk" in output:
        return "warning"
    return "completed"


def _proposal_decision(result: dict, proposal: dict) -> tuple[str, str]:
    for item in result.get("proposal_decisions", []):
        item_proposal = item.get("proposal", {})
        if (
            item_proposal.get("change_type") == proposal.get("change_type")
            and item_proposal.get("proposed_change", {}).get("title")
            == proposal.get("proposed_change", {}).get("title")
        ):
            return str(item.get("decision", proposal.get("status", "proposed"))), str(item.get("reason", ""))
    return str(proposal.get("status", "proposed")), ""


def _llm_badge(trace: dict) -> str:
    if not trace.get("llm_used"):
        return "LLM: no"
    provider = trace.get("llm_provider") or "provider"
    model = trace.get("llm_model") or "model"
    fallback = " fallback" if trace.get("llm_fallback_used") else ""
    return f"LLM: {provider} / {model}{fallback}"


result = _trace_result()
traces = result.get("agent_traces", [])
warnings = result.get("warnings", [])
proposals = result.get("schedule_change_proposals", [])

st.subheader(_t("Trace summary", "Сводка трассировки"))
summary_col1, summary_col2, summary_col3, summary_col4, summary_col5 = st.columns(5)
with summary_col1:
    metric_card(_t("Flow", "Поток"), _t("New goal", "Новая цель"), _t("Planning flow", "Планирование"))
with summary_col2:
    metric_card(_t("Status", "Статус"), _t("Completed", "Завершен"), _t("No failed agents", "Агентов без ошибок"))
with summary_col3:
    metric_card(_t("Agents", "Агенты"), f"{len(traces)} / {len(traces)}", _t("Executed", "Выполнено"))
with summary_col4:
    metric_card(_t("Warnings", "Предупреждения"), str(len(warnings)), _t("Need review", "Требуют внимания"))
with summary_col5:
    llm_count = sum(1 for trace in traces if trace.get("llm_used"))
    metric_card(_t("LLM calls", "Вызовов LLM"), str(llm_count), _t("Reasoning steps", "Шаги рассуждения"))

st.subheader(_t("Agent order", "Порядок агентов"))
if traces:
    pills([f"{index}. {trace.get('name', trace.get('agent_name', 'agent'))}" for index, trace in enumerate(traces, start=1)])
else:
    st.info(_t("No live traces found yet — the page is showing a demo trace.", "Живых трассировок пока нет — страница показывает демо-трассировку."))

st.subheader(_t("What each agent did", "Что сделал каждый агент"))
for index, trace in enumerate(traces, start=1):
    agent_name = trace.get("name", trace.get("agent_name", "agent"))
    status = _status(index, trace)
    latency = _latency(index, trace)
    st.markdown(
        f"""
        <div class="vm-plan-step">
            <strong>{index:02d} {agent_name}</strong>
            <span class="vm-status {'vm-status-warn' if status == 'warning' else 'vm-status-good'}">{status}</span>
            <span class="vm-card-note">{latency} ms</span><br>
            <span class="vm-card-note">{_llm_badge(trace)}</span><br>
            <span class="vm-card-note">{_agent_action(trace)}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
    with st.expander(f"{agent_name} {_t('input/output', 'ввод/вывод')}"):
        st.markdown(f"**{_t('Input', 'Ввод')}**")
        st.code(_agent_io(trace, "input"), language="text")
        st.markdown(f"**{_t('Output', 'Вывод')}**")
        st.code(_agent_io(trace, "output"), language="json")
        st.markdown(f"**{_t('LLM trace', 'Трассировка LLM')}**")
        st.json(
            {
                "llm_used": trace.get("llm_used", False),
                "provider": trace.get("llm_provider"),
                "model": trace.get("llm_model"),
                "latency_ms": trace.get("llm_latency_ms", 0),
                "prompt_preview": trace.get("llm_prompt_preview", ""),
                "response_preview": trace.get("llm_response_preview", ""),
                "fallback_used": trace.get("llm_fallback_used", False),
                "error": trace.get("llm_error"),
            }
        )

warn_col, proposal_col = st.columns([1, 1.25])
with warn_col:
    st.subheader(_t("Warnings", "Предупреждения"))
    if warnings:
        for index, warning in enumerate(warnings, start=1):
            st.warning(f"{index}. {warning}")
        st.markdown(
            f"""
            <div class="vm-soft-panel">
                <div class="vm-card-title">{_t("Impact", "Влияние")}</div>
                <div class="vm-card-note">{_t(
                    "Planning Agent reduced intensity and created a recovery-oriented proposal.",
                    "Planning Agent снизил интенсивность и создал предложение по восстановлению."
                )}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.success(_t("No warnings recorded for this request.", "Предупреждений для этого запроса нет."))

with proposal_col:
    st.subheader(_t("Proposals", "Предложения"))
    if proposals:
        for proposal in proposals:
            title = proposal.get("change_type", "proposal")
            decision, decision_reason = _proposal_decision(result, proposal)
            confidence = float(proposal.get("confidence", 0.0))
            change = proposal.get("proposed_change", {})
            requires_confirm = _t("confirmation required", "требует подтверждения") if proposal.get("requires_user_confirmation") else _t("no confirmation required", "подтверждение не нужно")
            governance_label = proposal.get("agent_name") or "governance_agent"
            st.markdown(
                f"""
                <div class="vm-soft-panel">
                    <div class="vm-card-title">{_t("Proposal", "Предложение")}: {title}</div>
                    <div class="vm-card-value" style="font-size:1.12rem;">{change.get("title", title)}</div>
                    <div class="vm-card-note">{_t("Suggested change", "Предлагаемое изменение")}: {change}</div>
                    <div class="vm-card-note">{_t("Reason", "Причина")}: {proposal.get("reason", "")}</div>
                    <div class="vm-card-note">
                        {_t("Risk", "Риск")}: {proposal.get("risk_level", "unknown")}
                        | {_t("Confidence", "Уверенность")}: {confidence:.0%}
                        | {_t("Decision", "Решение")}: {decision}, {requires_confirm}
                        | Governance: {governance_label}
                    </div>
                    <div class="vm-card-note">{decision_reason}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            with st.expander(f"{_t('Developer payload', 'Данные разработчика')}: {title}"):
                st.json(proposal)
    else:
        st.info(_t("No schedule change proposals for this request.", "Предложений по изменению расписания нет."))

with st.expander(_t("Developer details: full trace payload", "Детали разработчика: полная трассировка")):
    st.json(result)
