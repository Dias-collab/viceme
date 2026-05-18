from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.rag.chroma_store import ChromaStore
from app.rag.ingest import ingest_markdown_folder
from app.rag.retriever import Retriever

router = APIRouter(prefix="/rag", tags=["rag"])


class RetrievalRequest(BaseModel):
    query: str = Field(min_length=1)
    top_k: int = Field(default=3, ge=1, le=10)


class RetrievalResponse(BaseModel):
    results: list[dict]
    fallback: bool


@router.post("/retrieve", response_model=RetrievalResponse)
def retrieve_context(request: RetrievalRequest) -> dict:
    try:
        results = Retriever(_knowledge_store()).retrieve(request.query, top_k=request.top_k)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"results": results, "fallback": bool(results and results[0]["source"] == "fallback")}


@lru_cache
def _knowledge_store() -> ChromaStore:
    store = ChromaStore(collection_name="viceme_knowledge")
    knowledge_dir = Path(__file__).resolve().parents[3] / "data" / "knowledge"
    if knowledge_dir.exists():
        ingest_markdown_folder(knowledge_dir, store)
    return store
