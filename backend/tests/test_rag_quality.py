import json

import pytest

from app.agents.knowledge_agent import KnowledgeAgent
from app.llm.mock_provider import MockProvider
from app.rag.chroma_store import ChromaStore
from app.rag.evaluator import evaluate_answer_grounding, evaluate_retrieval, expected_source_retrieved, precision_at_k
from app.rag.ingest import chunk_text, ingest_markdown_folder
from app.rag.retriever import Retriever, retrieve
from app.schemas.life_schedule import LifeSchedule
from app.schemas.profile import UserProfile


def test_store_returns_relevant_document_first():
    store = ChromaStore()
    store.add("SMART goals are specific measurable achievable relevant time-bound.")
    store.add("Sleep improves recovery.")
    assert "SMART goals" in store.query("specific measurable goal")[0]["text"]


def test_store_has_named_collection_and_count():
    store = ChromaStore(collection_name="viceme_test")
    store.add_document("doc-1", "Time blocking protects deep work.")
    assert store.collection_name == "viceme_test"
    assert store.count() == 1


def test_chunk_text_splits_with_overlap():
    text = "a" * 20
    chunks = chunk_text(text, chunk_size=10, overlap=2)
    assert chunks == ["aaaaaaaaaa", "aaaaaaaaaa", "aaaa"]


def test_ingest_markdown_folder_creates_embeddings_and_persists(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "smart_goals.md").write_text("# SMART Goals\nSpecific measurable goals.", encoding="utf-8")
    persist_path = tmp_path / "chroma.json"
    store = ChromaStore(collection_name="test_collection", persist_path=persist_path)

    count = ingest_markdown_folder(docs, store, chunk_size=80, overlap=10)

    assert count == 1
    assert store.count() == 1
    assert store.documents[0]["embedding"]
    assert store.documents[0]["metadata"]["source"] == "smart_goals.md"
    assert persist_path.exists()


def test_ingest_creates_collection(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "sleep_recovery.md").write_text("Sleep recovery improves sustainable goal planning.", encoding="utf-8")
    store = ChromaStore(collection_name="viceme_quality")

    count = ingest_markdown_folder(docs, store)

    assert count == 1
    assert store.collection_name == "viceme_quality"
    assert store.count() == 1
    assert store.uses_chromadb
    assert store.collection.name == "viceme_quality"


def test_retriever_returns_text_source_and_score():
    store = ChromaStore()
    store.add_document(
        "smart-1",
        "SMART goals are specific measurable achievable relevant and time-bound.",
        {"source": "smart_goals.md"},
    )
    store.add_document("sleep-1", "Sleep supports recovery and memory.", {"source": "sleep_recovery.md"})

    results = Retriever(store).retrieve("specific measurable goals", top_k=1)

    assert results == retrieve(store, "specific measurable goals", top_k=1)
    assert results[0]["source"] == "smart_goals.md"
    assert results[0]["score"] > 0
    assert "SMART goals" in results[0]["text"]


def test_retrieve_returns_relevant_docs():
    store = ChromaStore()
    store.add_document("smart-1", "SMART goals are specific and measurable.", {"source": "smart_goals.md"})
    store.add_document("sleep-1", "Sleep recovery protects energy.", {"source": "sleep_recovery.md"})

    results = retrieve(store, "specific measurable goal", top_k=2)

    assert results[0]["source"] == "smart_goals.md"


def test_rag_evaluator_reports_precision_at_k():
    results = [
        {"source": "smart_goals.md", "score": 0.9},
        {"source": "sleep_recovery.md", "score": 0.5},
        {"source": "habit_formation.md", "score": 0.4},
    ]

    assert precision_at_k(results, {"smart_goals.md", "habit_formation.md"}, k=3) == 0.667
    assert expected_source_retrieved(results, "smart_goals.md", k=1)
    report = evaluate_retrieval(results, {"smart_goals.md"}, k=2)
    assert report["passed"]
    assert report["retrieved_sources"] == ["smart_goals.md", "sleep_recovery.md"]


def test_answer_grounding_flags_uncited_claims():
    report = evaluate_answer_grounding("Research proves this always works.", citations=[])

    assert not report["grounded"]
    assert report["hallucination_risk"]["flagged"]


def test_knowledge_agent_returns_sources():
    store = ChromaStore()
    store.add_document("smart-1", "SMART goals are specific measurable and time-bound.", {"source": "smart_goals.md"})
    store.add_document("sleep-1", "Sleep recovery protects daily energy.", {"source": "sleep_recovery.md"})
    agent = KnowledgeAgent(MockProvider(), retriever=Retriever(store))

    result = agent.run(
        {
            "goal": {"title": "Build a measurable study habit"},
            "profile": _profile(),
            "life_schedule": _schedule(),
            "top_k": 2,
        }
    )
    payload = json.loads(result.output)

    assert payload["citations"]
    assert {citation["source"] for citation in payload["citations"]} >= {"smart_goals.md"}
    assert payload["planning_principles"]
    assert payload["confidence"] > 0
    assert "fallback_warning" in payload


def test_empty_query_rejected():
    retriever = Retriever(ChromaStore())

    with pytest.raises(ValueError):
        retriever.retrieve("   ")


def test_unknown_query_returns_graceful_fallback():
    store = ChromaStore()
    store.add_document("smart-1", "SMART goals are specific measurable and time-bound.", {"source": "smart_goals.md"})
    retriever = Retriever(store)

    results = retriever.retrieve("zzzz qqqq nonexistent", top_k=3)

    assert results == [
        {
            "text": "No closely matching knowledge document was found. Use general planning principles and ask for clarification if needed.",
            "source": "fallback",
            "score": 0.0,
        }
    ]


def _profile() -> UserProfile:
    return UserProfile(
        display_name="Aigerim",
        age=21,
        city="Almaty",
        timezone="Asia/Almaty",
        work_status="student",
        occupation="student",
    )


def _schedule() -> LifeSchedule:
    return LifeSchedule(
        user_id="user-1",
        schedule_name="Default",
        timezone="Asia/Almaty",
        total_sleep_minutes=390,
        total_free_minutes=45,
        warnings=["Sleep duration is below recommended minimum."],
    )
