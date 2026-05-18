from functools import lru_cache

from app.rag.chroma_store import ChromaStore


PERSONAL_MEMORY_COLLECTION = "viceme_personal_memory"


@lru_cache
def get_personal_memory_store() -> ChromaStore:
    return ChromaStore(collection_name=PERSONAL_MEMORY_COLLECTION)
