from app.ui.components import profile_form


def test_profile_baseline_uses_profile_fields_and_changes_with_recovery(monkeypatch):
    monkeypatch.setattr(profile_form, "app_language", lambda: "EN")
    kwargs = {
        "name": "Dias",
        "primary_role": "Project manager / Developer",
        "secondary_roles": ["ML learner", "Entrepreneur"],
        "workload": "High",
        "focus_window": "Morning focus",
        "low_energy_window": "After work",
        "session_length": 35,
        "planning_style": "Balanced",
        "plan_breakers": ["Work", "Commute", "Fatigue", "Debt/stress", "Deadlines"],
    }

    medium = profile_form._baseline_summary(recovery_need="Medium", **kwargs)
    high = profile_form._baseline_summary(recovery_need="High", **kwargs)

    assert "Dias has high workload" in medium
    assert "Project manager / Developer / ML learner, Entrepreneur" in medium
    assert "Morning focus" not in medium
    assert "morning focus" in medium
    assert "avoid heavy tasks after work" in medium
    assert "35-minute blocks" in medium
    assert "Debt/stress" in medium
    assert "add recovery after demanding work" in medium
    assert "protect recovery blocks before adding extra tasks" in high
    assert medium != high
