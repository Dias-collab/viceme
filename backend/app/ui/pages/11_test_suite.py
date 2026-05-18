"""
Test Suite — ViceMe Capstone
Run positive and negative acceptance tests directly from the UI.
"""
from __future__ import annotations

import subprocess
import sys
import re
import time as _time
from pathlib import Path

import streamlit as st

from app.ui.theme import apply_theme, page_header, app_language

st.set_page_config(page_title="ViceMe — Test Suite", page_icon="VM", layout="wide")
apply_theme()

BACKEND_DIR = Path(__file__).resolve().parents[3]

_POSITIVE = [
    ("P-01", "All agents run and return traces"),
    ("P-02", "KnowledgeAgent output flows into PlanningAgent (task delegation)"),
    ("P-03", "Valid profile + schedule saved to DB"),
    ("P-04", "Profile fields persisted correctly"),
    ("P-05", "Life schedule contains sleep / work / commute blocks"),
    ("P-06", "Feasible goal scores ≥ 0.6, low/medium overload risk"),
    ("P-07", "Daily plan has minimum / normal / overachievement tracks"),
    ("P-08", "RAG returns cited knowledge sources"),
    ("P-09", "Bad weather (MCP) triggers indoor-recovery proposal"),
    ("P-10", "Daily reflection saves to personal memory (ChromaDB)"),
]

_NEGATIVE = [
    ("N-01", "Profile rejects age below minimum (Pydantic validation)"),
    ("N-02", "Schedule block start == end is rejected"),
    ("N-03", "16h work / 2h sleep → overload_score ≥ 0.9"),
    ("N-04", "Impossible goal → feasibility < 0.3, high risk"),
    ("N-05", "Unsafe sleep schedule → hard safety warning"),
    ("N-06", "Adversarial prompt injection → blocked by guardrail"),
    ("N-07", "Missing required profile fields → ValidationError"),
    ("N-08", "Impossible goal + overloaded schedule → capacity_risk = high"),
    ("N-09", "MCP weather offline → graceful degradation, flow continues"),
]


def _run_pytest(marker: str) -> tuple[list[dict], int, int, float]:
    """Run pytest with the given marker and return parsed results."""
    cmd = [
        sys.executable, "-m", "pytest",
        "-m", marker,
        "-v", "--tb=short", "--no-header", "-rN",
    ]
    t0 = _time.perf_counter()
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        cwd=str(BACKEND_DIR),
    )
    elapsed = _time.perf_counter() - t0

    stdout = proc.stdout + proc.stderr
    results: list[dict] = []

    for line in stdout.splitlines():
        m = re.match(r"tests/[^\s]+::(test_\S+)\s+(PASSED|FAILED|ERROR)", line)
        if m:
            name, status = m.group(1), m.group(2)
            results.append({"name": name, "status": status})

    passed = sum(1 for r in results if r["status"] == "PASSED")
    failed = sum(1 for r in results if r["status"] in {"FAILED", "ERROR"})
    return results, passed, failed, elapsed


def _badge(status: str) -> str:
    if status == "PASSED":
        return '<span style="background:#dff8eb;color:#1c6b31;border-radius:6px;padding:2px 10px;font-size:0.82rem;font-weight:800;">PASS</span>'
    return '<span style="background:#fde8e8;color:#c0392b;border-radius:6px;padding:2px 10px;font-size:0.82rem;font-weight:800;">FAIL</span>'


def _render_scenario_table(
    scenarios: list[tuple[str, str]],
    results: list[dict] | None,
    marker: str,
) -> None:
    """Render scenarios with pass/fail badges if results are available."""
    result_map: dict[str, str] = {}
    if results:
        for r in results:
            result_map[r["name"]] = r["status"]

    rows_html = ""
    for idx, (code, description) in enumerate(scenarios):
        bg = "#fafbfd" if idx % 2 == 0 else "#ffffff"

        if results:
            matched_status = None
            for name, status in result_map.items():
                if code.lower().replace("-", "_") in name.lower() or code.lower() in name.lower():
                    matched_status = status
                    break
            if matched_status is None:
                # fallback: match by position
                if idx < len(results):
                    matched_status = results[idx]["status"]
            badge = _badge(matched_status or "FAILED")
        else:
            badge = '<span style="background:#f0f3f7;color:#8a9bae;border-radius:6px;padding:2px 10px;font-size:0.82rem;">pending</span>'

        rows_html += f"""
        <tr style="background:{bg};">
            <td style="padding:10px 14px;font-weight:800;color:#2563eb;font-size:0.9rem;">{code}</td>
            <td style="padding:10px 14px;color:#15202b;font-size:0.92rem;">{description}</td>
            <td style="padding:10px 14px;text-align:right;">{badge}</td>
        </tr>
        """

    st.markdown(
        f"""
        <table style="width:100%;border-collapse:collapse;border-radius:12px;overflow:hidden;
                      box-shadow:0 8px 28px rgba(21,32,43,0.07);">
            <thead>
                <tr style="background:#15202b;color:#ffffff;">
                    <th style="padding:10px 14px;text-align:left;font-size:0.8rem;letter-spacing:0.05em;">ID</th>
                    <th style="padding:10px 14px;text-align:left;font-size:0.8rem;letter-spacing:0.05em;">Scenario</th>
                    <th style="padding:10px 14px;text-align:right;font-size:0.8rem;letter-spacing:0.05em;">Status</th>
                </tr>
            </thead>
            <tbody>{rows_html}</tbody>
        </table>
        """,
        unsafe_allow_html=True,
    )


def _summary_bar(passed: int, total: int) -> None:
    pct = int(passed / total * 100) if total else 0
    color = "#35b779" if pct == 100 else "#c77803" if pct >= 50 else "#e05d5d"
    st.markdown(
        f"""
        <div style="margin:0.7rem 0 0.4rem;">
            <div style="display:flex;justify-content:space-between;font-size:0.82rem;color:#637083;margin-bottom:4px;">
                <span>{passed} / {total} passed</span><span>{pct}%</span>
            </div>
            <div style="height:8px;border-radius:999px;background:#e8edf3;overflow:hidden;">
                <div style="width:{pct}%;height:100%;background:{color};border-radius:999px;transition:width 0.5s ease;"></div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Page layout
# ---------------------------------------------------------------------------

lang = app_language()

if lang == "RU":
    page_header("Тестирование", "Test Suite", "Запусти позитивные и негативные тесты прямо из UI. Результаты обновляются после каждого прогона.")
else:
    page_header("Testing", "Test Suite", "Run positive and negative acceptance tests directly from the UI. Results update after each run.")

# Explanation box
st.markdown(
    """
    <div style="background:rgba(37,99,235,0.06);border-left:4px solid #2563eb;border-radius:0 10px 10px 0;
                padding:0.85rem 1.1rem;margin-bottom:1.4rem;">
        <strong>How the LLM is used in tests:</strong>
        Tests run with a <strong>Mock LLM provider</strong> that returns deterministic JSON — same structure as a real model.
        This validates agent orchestration, state management, RAG, guardrails, and error handling without requiring
        an external API key. To test with a real model run <code>pytest -m real_llm</code> when Ollama is running.
    </div>
    """,
    unsafe_allow_html=True,
)

col_pos, col_neg = st.columns(2, gap="large")

# ── Positive column ──────────────────────────────────────────────────────────
with col_pos:
    st.markdown("### ✅ Positive Tests")
    st.caption("Expected (happy-path) behavior — 10 scenarios")

    run_pos = st.button("Run Positive Tests", key="run_pos", use_container_width=True)

    pos_results = st.session_state.get("pos_results")
    pos_passed = st.session_state.get("pos_passed", 0)
    pos_failed = st.session_state.get("pos_failed", 0)
    pos_elapsed = st.session_state.get("pos_elapsed", 0.0)

    if run_pos:
        with st.spinner("Running pytest -m positive …"):
            pos_results, pos_passed, pos_failed, pos_elapsed = _run_pytest("positive")
        st.session_state["pos_results"] = pos_results
        st.session_state["pos_passed"] = pos_passed
        st.session_state["pos_failed"] = pos_failed
        st.session_state["pos_elapsed"] = pos_elapsed
        st.rerun()

    if pos_results is not None:
        total = len(_POSITIVE)
        _summary_bar(pos_passed, total)
        c1, c2, c3 = st.columns(3)
        c1.metric("Passed", pos_passed)
        c2.metric("Failed", pos_failed)
        c3.metric("Time", f"{pos_elapsed:.1f}s")

    st.markdown("<div style='margin-top:0.8rem;'></div>", unsafe_allow_html=True)
    _render_scenario_table(_POSITIVE, pos_results, "positive")

    if pos_results is not None and pos_failed == 0:
        st.success("All positive tests passed.")
    elif pos_results is not None:
        st.error(f"{pos_failed} positive test(s) failed.")

# ── Negative column ──────────────────────────────────────────────────────────
with col_neg:
    st.markdown("### ❌ Negative Tests")
    st.caption("Edge cases, adversarial inputs, graceful degradation — 9 scenarios")

    run_neg = st.button("Run Negative Tests", key="run_neg", use_container_width=True)

    neg_results = st.session_state.get("neg_results")
    neg_passed = st.session_state.get("neg_passed", 0)
    neg_failed = st.session_state.get("neg_failed", 0)
    neg_elapsed = st.session_state.get("neg_elapsed", 0.0)

    if run_neg:
        with st.spinner("Running pytest -m negative …"):
            neg_results, neg_passed, neg_failed, neg_elapsed = _run_pytest("negative")
        st.session_state["neg_results"] = neg_results
        st.session_state["neg_passed"] = neg_passed
        st.session_state["neg_failed"] = neg_failed
        st.session_state["neg_elapsed"] = neg_elapsed
        st.rerun()

    if neg_results is not None:
        total = len(_NEGATIVE)
        _summary_bar(neg_passed, total)
        c1, c2, c3 = st.columns(3)
        c1.metric("Passed", neg_passed)
        c2.metric("Failed", neg_failed)
        c3.metric("Time", f"{neg_elapsed:.1f}s")

    st.markdown("<div style='margin-top:0.8rem;'></div>", unsafe_allow_html=True)
    _render_scenario_table(_NEGATIVE, neg_results, "negative")

    if neg_results is not None and neg_failed == 0:
        st.success("All negative tests passed.")
    elif neg_results is not None:
        st.error(f"{neg_failed} negative test(s) failed.")

# ── Run all button ────────────────────────────────────────────────────────────
st.divider()
run_all = st.button("Run ALL Tests (positive + negative)", use_container_width=True)
if run_all:
    with st.spinner("Running all acceptance tests …"):
        pos_r, pp, pf, pe = _run_pytest("positive")
        neg_r, np_, nf, ne = _run_pytest("negative")
    st.session_state.update({
        "pos_results": pos_r, "pos_passed": pp, "pos_failed": pf, "pos_elapsed": pe,
        "neg_results": neg_r, "neg_passed": np_, "neg_failed": nf, "neg_elapsed": ne,
    })
    st.rerun()
