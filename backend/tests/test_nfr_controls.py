from datetime import UTC, datetime

from app.db.repository import load_latest_consents, save_consent
from app.db.session import SessionLocal, init_db
from app.mcp.weather_client import get_weather, get_weather_cache_state
from app.observability.quota import DailyQuotaTracker
from app.observability.ttl_cache import TTLCache, stable_cache_key
from app.rag.chroma_store import ChromaStore
from app.rag.retriever import Retriever
from app.schemas.consent import Consent


def test_ttl_cache_reports_hit_and_miss():
    cache = TTLCache[int](ttl_seconds=60)
    key = stable_cache_key("test", {"x": 1})

    first = cache.get_or_set(key, lambda: 7)
    second = cache.get_or_set(key, lambda: 8)

    assert first.value == 7
    assert not first.cache_hit
    assert second.value == 7
    assert second.cache_hit


def test_rag_retriever_sets_cache_flags():
    store = ChromaStore(collection_name="nfr_cache_test")
    store.add_document("smart", "SMART goals are specific measurable goals.", {"source": "smart_goals.md"})
    retriever = Retriever(store)

    retriever.retrieve("specific measurable goal", top_k=1)
    assert retriever.last_cache_miss
    retriever.retrieve("specific measurable goal", top_k=1)
    assert retriever.last_cache_hit


def test_weather_cache_returns_cache_metadata():
    get_weather("Almaty", "2026-05-18")
    get_weather("Almaty", "2026-05-18")
    state = get_weather_cache_state()

    assert "cache_hit" in state
    assert state["cache_hit"]


def test_daily_quota_tracker_marks_ollama_as_local_compute():
    tracker = DailyQuotaTracker()

    snapshot = tracker.record(provider="ollama", model="qwen3:4b", tokens=1000, local_compute_used=True)

    assert snapshot["local_compute_used"]
    assert snapshot["quota"] == "not_applicable"
    assert snapshot["estimated_cost_today"] == 0


def test_consent_saved_to_sqlite():
    init_db()
    db = SessionLocal()
    try:
        save_consent(
            db,
            Consent(
                user_id="nfr-user",
                consent_type="local_profile_schedule_goal_storage",
                granted=True,
                timestamp=datetime.now(UTC),
            ),
        )
        consents = load_latest_consents(db, "nfr-user")
    finally:
        db.close()

    assert consents["local_profile_schedule_goal_storage"].granted
