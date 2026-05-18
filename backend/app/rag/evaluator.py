from __future__ import annotations

from app.safety.guardrails import detect_hallucination_risk


def precision_at_k(results: list[dict], expected_sources: set[str], k: int = 3) -> float:
    if k <= 0:
        raise ValueError("k must be positive")
    top_results = results[:k]
    if not top_results:
        return 0.0
    hits = sum(1 for item in top_results if item.get("source") in expected_sources)
    return round(hits / len(top_results), 3)


def expected_source_retrieved(results: list[dict], expected_source: str, k: int = 3) -> bool:
    return any(item.get("source") == expected_source for item in results[:k])


def evaluate_retrieval(results: list[dict], expected_sources: set[str], k: int = 3) -> dict:
    return {
        "precision_at_k": precision_at_k(results, expected_sources, k=k),
        "expected_sources": sorted(expected_sources),
        "retrieved_sources": [item.get("source", "unknown") for item in results[:k]],
        "passed": any(item.get("source") in expected_sources for item in results[:k]),
    }


def evaluate_answer_grounding(answer: str, citations: list[dict] | list[str]) -> dict:
    risk = detect_hallucination_risk(answer, citations)
    return {
        "grounded": not risk["flagged"],
        "hallucination_risk": risk,
    }
