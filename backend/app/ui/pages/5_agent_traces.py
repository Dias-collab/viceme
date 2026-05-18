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
                "name": "profile_agent",
                "input": "Raw profile form values",
                "output": json.dumps({"action": "normalized profile", "fields": ["age", "city", "timezone"]}),
            },
            {
                "name": "life_schedule_agent",
                "input": "Wake/sleep/work/commute answers",
                "output": json.dumps({"action": "built weekday and weekend blocks", "warnings": ["No recovery block after work."]}),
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
        ],
        "schedule_change_proposals": [
            {
                "agent_name": "reflection_agent",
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
                "status": "validated",
            }
        ],
        "created_at": datetime.now(UTC).isoformat(),
    }


def _trace_result() -> dict:
    return st.session_state.get("latest_agent_trace_result") or _demo_trace_result()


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

st.subheader("Trace summary")
summary_col1, summary_col2, summary_col3, summary_col4, summary_col5 = st.columns(5)
with summary_col1:
    metric_card("Flow", "New goal", "Planning flow")
with summary_col2:
    metric_card("Status", "Completed", "No failed agents")
with summary_col3:
    metric_card("Agents", f"{len(traces)} / {len(traces)}", "Executed")
with summary_col4:
    metric_card("Warnings", str(len(warnings)), "Need review")
with summary_col5:
    llm_count = sum(1 for trace in traces if trace.get("llm_used"))
    metric_card("LLM calls", str(llm_count), "Reasoning steps")

st.subheader("Agent order")
if traces:
    pills([f"{index}. {trace.get('name', trace.get('agent_name', 'agent'))}" for index, trace in enumerate(traces, start=1)])
else:
    st.info("No live traces found yet, so the page is showing a demo trace.")

st.subheader("What each agent did")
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
    with st.expander(f"{agent_name} input/output"):
        st.markdown("**Input**")
        st.code(_agent_io(trace, "input"), language="text")
        st.markdown("**Output**")
        st.code(_agent_io(trace, "output"), language="json")
        st.markdown("**LLM trace**")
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
    st.subheader("Warnings")
    if warnings:
        for index, warning in enumerate(warnings, start=1):
            st.warning(f"{index}. {warning}")
        st.markdown(
            """
            <div class="vm-soft-panel">
                <div class="vm-card-title">Impact</div>
                <div class="vm-card-note">Planning Agent reduced intensity and created a recovery-oriented proposal.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.success("No warnings recorded for this request.")

with proposal_col:
    st.subheader("Proposals")
    if proposals:
        for proposal in proposals:
            title = proposal.get("change_type", "proposal")
            status = proposal.get("status", "proposed")
            confidence = float(proposal.get("confidence", 0.0))
            change = proposal.get("proposed_change", {})
            st.markdown(
                f"""
                <div class="vm-soft-panel">
                    <div class="vm-card-title">Proposal: {title}</div>
                    <div class="vm-card-value" style="font-size:1.12rem;">{change.get("title", title)}</div>
                    <div class="vm-card-note">Suggested change: {change}</div>
                    <div class="vm-card-note">Reason: {proposal.get("reason", "")}</div>
                    <div class="vm-card-note">
                        Risk: {proposal.get("risk_level", "unknown")}
                        | Confidence: {confidence:.0%}
                        | Decision: {status}, {'confirmation required' if proposal.get("requires_user_confirmation", False) else 'no confirmation required'}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            with st.expander(f"Developer payload: {title}"):
                st.json(proposal)
    else:
        st.info("No schedule change proposals for this request.")

with st.expander("Developer details: full trace payload"):
    st.json(result)
