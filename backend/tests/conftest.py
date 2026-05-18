from __future__ import annotations

import pytest


UNIT_FILES = {
    "test_capacity.py",
    "test_schedule_changes.py",
    "test_llm_provider_factory.py",
    "test_guardrails.py",
    "test_agent_state.py",
    "test_profile_baseline.py",
    "test_schedule_capacity_forecast.py",
    "test_nfr_controls.py",
}

INTEGRATION_FILES = {
    "test_orchestrator_workflows.py",
    "test_memory_service.py",
    "test_memory.py",
    "test_personal_memory.py",
    "test_rag_api.py",
    "test_rag_quality.py",
    "test_calendar_api.py",
    "test_calendar_client.py",
    "test_mcp_clients.py",
    "test_api_persistence.py",
    "test_auth_persistence.py",
    "test_life_schedule.py",
    "test_life_schedule_agent.py",
    "test_phase2_orchestrator_flow.py",
    "test_agent_triggers.py",
    "test_tracing.py",
    "test_goal_creation_capstone.py",
    "test_daily_checkin_adaptation.py",
    "test_monitoring_metrics.py",
}

MOCK_FILES = {
    "test_positive_flows.py",
    "test_negative_flows.py",
    "test_voice.py",
    "test_voice_input.py",
    "test_autonomous_scheduler.py",
    "test_agent_llm_behavior.py",
    "test_llm_integration.py",
    "test_memory_and_llm_modes.py",
}

PRODUCT_EVIDENCE_FILES = {"test_product_evidence.py"}


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        filename = item.path.name
        if filename in UNIT_FILES:
            item.add_marker(pytest.mark.unit)
        if filename in INTEGRATION_FILES:
            item.add_marker(pytest.mark.integration)
        if filename in MOCK_FILES:
            item.add_marker(pytest.mark.mock)
        if filename in PRODUCT_EVIDENCE_FILES:
            item.add_marker(pytest.mark.product_evidence)
