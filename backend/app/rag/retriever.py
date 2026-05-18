from app.rag.chroma_store import ChromaStore
from app.rag.embeddings import tokenize
from app.observability.ttl_cache import TTLCache, stable_cache_key


_RETRIEVAL_CACHE = TTLCache[list[dict]](ttl_seconds=600, max_size=256)


def retrieve_guidance(store: ChromaStore, query: str) -> list[str]:
    return [item["text"] for item in store.query(query)]


class Retriever:
    def __init__(self, store: ChromaStore, min_score: float = 0.01):
        self.store = store
        self.min_score = min_score
        self.last_cache_hit = False
        self.last_cache_miss = False

    def retrieve(self, query: str, top_k: int = 3) -> list[dict]:
        if not query.strip():
            raise ValueError("query must not be empty")
        cache_key = stable_cache_key(
            "rag_retrieve",
            {"collection": self.store.collection_name, "query": query, "top_k": top_k, "min_score": self.min_score},
        )
        cached = _RETRIEVAL_CACHE.get_or_set(cache_key, lambda: self._retrieve_uncached(query, top_k))
        self.last_cache_hit = cached.cache_hit
        self.last_cache_miss = not cached.cache_hit
        return cached.value

    def _retrieve_uncached(self, query: str, top_k: int = 3) -> list[dict]:
        results = []
        query_terms = set(tokenize(query))
        for item in self.store.query(query, limit=top_k):
            score = item.get("score", 0.0)
            item_terms = set(tokenize(item["text"]))
            if score < self.min_score or not query_terms.intersection(item_terms):
                continue
            metadata = item.get("metadata", {})
            results.append(
                {
                    "text": item["text"],
                    "source": metadata.get("source", metadata.get("path", "unknown")),
                    "score": score,
                    "metadata": metadata,
                }
            )
        if results:
            return results
        return [
            {
                "text": "No closely matching knowledge document was found. Use general planning principles and ask for clarification if needed.",
                "source": "fallback",
                "score": 0.0,
            }
        ]


def retrieve(store: ChromaStore, query: str, top_k: int = 3) -> list[dict]:
    return Retriever(store).retrieve(query, top_k=top_k)
