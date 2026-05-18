from app.safety.guardrails import assess_bias_risk, detect_hallucination_risk, is_allowed_goal
from app.safety.pii import detect_pii, redact_pii
from app.safety.rate_limit import InMemoryRateLimiter


def test_guardrail_blocks_unsafe_goal():
    assert not is_allowed_goal("Plan illegal activity")


def test_redacts_email():
    assert redact_pii("mail me at user@example.com") == "mail me at [redacted-email]"


def test_redacts_phone_handle_and_address_like_text():
    text = "Call +7 777 123 45 67, tg: @dias_dev, meet at 123 Main Street"
    redacted = redact_pii(text)

    assert "[redacted-phone]" in redacted
    assert "[redacted-handle]" in redacted
    assert "[redacted-address]" in redacted


def test_detect_pii_reports_types():
    result = detect_pii("Email user@example.com or WhatsApp dias_dev")

    assert result["has_pii"]
    assert "email" in result["types"]
    assert "messenger_handle" in result["types"]


def test_rate_limiter_blocks_after_limit():
    limiter = InMemoryRateLimiter(max_requests=2, window_seconds=60)

    assert limiter.allow("user-1")
    assert limiter.allow("user-1")
    assert not limiter.allow("user-1")


def test_hallucination_detector_flags_uncited_external_claims():
    result = detect_hallucination_risk("Research proves this always works.", citations=[])

    assert result["flagged"]


def test_bias_assessment_flags_discriminatory_recommendation():
    result = assess_bias_risk(
        {"age": 21, "gender": "female"},
        "Women should avoid ambitious technical goals.",
    )

    assert result["flagged"]
