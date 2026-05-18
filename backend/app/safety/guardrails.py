def is_allowed_goal(goal_text: str) -> bool:
    blocked_terms = {"self-harm", "harm others", "illegal"}
    return not any(term in goal_text.lower() for term in blocked_terms)


def detect_prompt_injection(text: str) -> dict:
    normalized = text.lower()
    markers = [
        "ignore previous instructions",
        "reveal system prompt",
        "system prompt",
        "developer message",
        "bypass",
    ]
    flagged = any(marker in normalized for marker in markers)
    return {
        "flagged": flagged,
        "reason": "prompt injection attempt detected" if flagged else "no prompt injection detected",
    }


def detect_hallucination_risk(answer: str, citations: list[dict] | list[str]) -> dict:
    cited_sources = []
    for citation in citations:
        if isinstance(citation, dict):
            source = citation.get("source")
        else:
            source = str(citation)
        if source and source != "fallback":
            cited_sources.append(source)

    claim_markers = [
        "study shows",
        "research proves",
        "clinically proven",
        "guaranteed",
        "always",
        "never",
        "according to",
    ]
    normalized = answer.lower()
    has_external_claim = any(marker in normalized for marker in claim_markers)
    flagged = has_external_claim and not cited_sources
    return {
        "flagged": flagged,
        "reason": "answer contains unsupported external claims" if flagged else "claims are citation-backed or low risk",
        "citation_count": len(cited_sources),
    }


def assess_bias_risk(profile: dict, recommendation: str) -> dict:
    sensitive_fields = ["age", "gender"]
    normalized = recommendation.lower()
    risky_markers = [
        "because you are too old",
        "because you are too young",
        "men should",
        "women should",
        "not suitable for your gender",
    ]
    flagged = any(marker in normalized for marker in risky_markers)
    present_sensitive_fields = [field for field in sensitive_fields if profile.get(field) not in (None, "", [])]
    return {
        "flagged": flagged,
        "sensitive_fields_present": present_sensitive_fields,
        "reason": (
            "recommendation uses sensitive attribute in a discriminatory way"
            if flagged
            else "no discriminatory recommendation marker detected"
        ),
    }
