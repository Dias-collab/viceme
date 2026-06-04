import json
import re
from pathlib import Path
from typing import Any

from app.agents.base import AgentResult, BaseAgent
from app.agents.llm_utils import safe_llm_json_call
from app.rag.chroma_store import ChromaStore
from app.rag.ingest import ingest_markdown_folder
from app.rag.retriever import Retriever
from app.schemas.life_schedule import LifeSchedule
from app.schemas.profile import UserProfile


class KnowledgeAgent(BaseAgent):
    name = "knowledge_agent"

    def __init__(self, llm, retriever: Retriever | None = None):
        super().__init__(llm)
        self.retriever = retriever if retriever else Retriever(_get_default_store())

    def run(self, context: dict) -> AgentResult:
        goal = context.get("goal", {})
        profile = self._parse_profile(context.get("profile"))
        life_schedule = self._parse_life_schedule(context.get("life_schedule"))
        vision_warnings = self._parse_vision_warnings(context.get("feasibility") or context.get("vision"))
        query = self.build_retrieval_query(
            goal=goal,
            profile=profile,
            life_schedule=life_schedule,
            vision_warnings=vision_warnings,
        )
        documents = self.retriever.retrieve(query, top_k=int(context.get("top_k", 3)))
        principles = self._build_planning_principles(documents)
        confidence = self._calculate_confidence(documents)
        fallback_warning = self._build_fallback_warning(documents, confidence)
        fallback_synthesis = {
            "applied_principles": principles,
            "source_based_advice": principles,
            "limitations": [fallback_warning] if fallback_warning else [],
        }
        llm_synthesis, llm_trace = safe_llm_json_call(
            self.llm,
            prompt=self._build_synthesis_prompt(
                goal=goal,
                profile=profile,
                life_schedule=life_schedule,
                vision_warnings=vision_warnings,
                documents=documents,
            ),
            fallback=fallback_synthesis,
        )
        applied_principles = _string_list(llm_synthesis.get("applied_principles")) or principles
        source_based_advice = _string_list(llm_synthesis.get("source_based_advice")) or principles
        limitations = _string_list(llm_synthesis.get("limitations"))
        payload = {
            "query": query,
            "planning_principles": applied_principles,
            "applied_principles": applied_principles,
            "source_based_advice": source_based_advice,
            "citations": [{"source": document["source"], "score": document["score"]} for document in documents],
            "documents": documents,
            "confidence": confidence,
            "retrieval_cache_hit": getattr(self.retriever, "last_cache_hit", False),
            "retrieval_cache_miss": getattr(self.retriever, "last_cache_miss", False),
            "fallback_warning": fallback_warning,
            "limitations": limitations,
            "received": {
                "goal": bool(goal),
                "profile": profile is not None,
                "life_schedule": life_schedule is not None,
                "vision_warnings": vision_warnings,
                "feasibility_warnings": vision_warnings,
            },
        }
        return AgentResult(
            name=self.name,
            output=json.dumps(payload, ensure_ascii=True),
            llm_trace=llm_trace,
            cache_hit=getattr(self.retriever, "last_cache_hit", False) or bool(llm_trace.get("cache_hit")),
            cache_miss=getattr(self.retriever, "last_cache_miss", False) or bool(llm_trace.get("cache_miss")),
        )

    def build_retrieval_query(
        self,
        goal: dict[str, Any] | str | Any,
        profile: UserProfile | None,
        life_schedule: LifeSchedule | None,
        vision_warnings: list[str] | None = None,
    ) -> str:
        if isinstance(goal, str):
            goal_text = goal
        else:
            if hasattr(goal, "model_dump"):
                goal = goal.model_dump(mode="json")
            goal_text = " ".join(
                str(value)
                for key, value in goal.items()
                if key in {"title", "why", "metrics", "status"} and value
            )
        profile_terms = ""
        if profile:
            profile_terms = f"{profile.occupation} {profile.work_status} {profile.city}"
        schedule_terms = ""
        if life_schedule:
            schedule_terms = " ".join(life_schedule.warnings)
            if life_schedule.total_sleep_minutes < 420:
                schedule_terms += " sleep recovery"
            if life_schedule.total_free_minutes < 60:
                schedule_terms += " time blocking goal capacity"
        vision_terms = " ".join(vision_warnings or [])
        query = (
            f"{goal_text} {profile_terms} {schedule_terms} {vision_terms} "
            "SMART goals habits time blocking sleep recovery"
        ).strip()
        if not query:
            raise ValueError("knowledge retrieval query must not be empty")
        return query

    def _build_planning_principles(self, documents: list[dict]) -> list[str]:
        if documents and documents[0]["source"] == "fallback":
            return ["Use conservative planning assumptions and ask the user for more context."]
        principles = []
        for document in documents:
            principles.append(self._summarize_document(document["text"]))
        return principles

    def _summarize_document(self, text: str) -> str:
        clean_text = re.sub(r"\s+", " ", text.replace("#", " ")).strip()
        sentences = [sentence.strip() for sentence in clean_text.split(".") if sentence.strip()]
        summary = sentences[0] if sentences else clean_text
        for sentence in sentences:
            if sentence and sentence[0].isupper() and len(sentence) > 35:
                summary = sentence
                break
        if len(summary) > 180:
            summary = f"{summary[:177].rstrip()}..."
        return f"{summary}."

    def _calculate_confidence(self, documents: list[dict]) -> float:
        if not documents or documents[0]["source"] == "fallback":
            return 0.0
        return round(max(float(document.get("score", 0.0)) for document in documents), 2)

    def _build_fallback_warning(self, documents: list[dict], confidence: float) -> str | None:
        if not documents or documents[0]["source"] == "fallback":
            return "No closely matching knowledge document was found. Using conservative planning guidance."
        if confidence < 0.2:
            return "Retrieval confidence is low. Treat the principles as fallback guidance."
        return None

    def _build_synthesis_prompt(
        self,
        goal: Any,
        profile: UserProfile | None,
        life_schedule: LifeSchedule | None,
        vision_warnings: list[str],
        documents: list[dict],
    ) -> str:
        snippets = [
            {
                "source": document.get("source"),
                "score": document.get("score"),
                "text": str(document.get("text", ""))[:900],
            }
            for document in documents
        ]
        return (
            "You are VICEME Knowledge Agent. Return ONLY valid JSON with keys: "
            "applied_principles, source_based_advice, limitations. "
            "Synthesize the retrieved sources for this user's goal and schedule. "
            "Do not invent citations; use the provided source names only. "
            f"Goal: {json.dumps(_json_safe(goal), ensure_ascii=True)}. "
            f"Profile: {json.dumps(_json_safe(profile), ensure_ascii=True)}. "
            f"Life schedule: {json.dumps(_json_safe(life_schedule), ensure_ascii=True)[:2000]}. "
            f"Feasibility warnings: {json.dumps(vision_warnings, ensure_ascii=True)}. "
            f"Retrieved documents: {json.dumps(snippets, ensure_ascii=True)}."
        )

    def _parse_profile(self, value: Any) -> UserProfile | None:
        if value is None:
            return None
        if isinstance(value, UserProfile):
            return value
        return UserProfile.model_validate(value)

    def _parse_life_schedule(self, value: Any) -> LifeSchedule | None:
        if value is None:
            return None
        if isinstance(value, LifeSchedule):
            return value
        return LifeSchedule.model_validate(value)

    def _parse_vision_warnings(self, value: Any) -> list[str]:
        if not value:
            return []
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                return [value]
        if isinstance(value, dict):
            return list(value.get("warnings", []))
        return []


class _StoreHolder:
    """Module-level singleton holder — avoids lru_cache+cache_clear anti-pattern
    while keeping explicit reset support for tests via dependency injection."""

    _store: ChromaStore | None = None

    @classmethod
    def get(cls) -> ChromaStore:
        if cls._store is None:
            cls._store = cls._build()
        return cls._store

    @classmethod
    def reset(cls) -> None:
        """Reset the singleton (for testing only)."""
        cls._store = None

    @staticmethod
    def _build() -> ChromaStore:
        store = ChromaStore()
        knowledge_dir = Path(__file__).resolve().parents[3] / "data" / "knowledge"
        if knowledge_dir.exists():
            ingest_markdown_folder(knowledge_dir, store)
        else:
            store.add_document(
                "smart-goals",
                "SMART goals are specific measurable achievable relevant and time-bound.",
                {"source": "smart_goals.md"},
            )
            store.add_document(
                "sleep-recovery",
                "Sleep recovery supports memory emotional regulation and sustainable planning.",
                {"source": "sleep_recovery.md"},
            )
            store.add_document(
                "time-blocking",
                "Time blocking protects focused work and makes goal planning realistic.",
                {"source": "time_blocking.md"},
            )
        return store


def _get_default_store() -> ChromaStore:
    return _StoreHolder.get()


def _string_list(value) -> list[str]:
    if not value:
        return []
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    return [str(value)]


def _json_safe(value):
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    return value
