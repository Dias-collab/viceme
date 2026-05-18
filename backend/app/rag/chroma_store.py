from pathlib import Path

import chromadb

from app.rag.embeddings import cosine_similarity, embed_text


class ChromaStore:
    def __init__(self, collection_name: str = "viceme_knowledge", persist_path: Path | str | None = None) -> None:
        self.collection_name = collection_name
        self.persist_path = Path(persist_path) if persist_path else None
        self.client = self._create_client()
        if not self.persist_path:
            try:
                self.client.delete_collection(name=collection_name)
            except Exception:
                pass
        self.collection = self.client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
        )
        self.documents: list[dict] = []
        self.load()

    @property
    def uses_chromadb(self) -> bool:
        return True

    def add(self, text: str, metadata: dict | None = None) -> None:
        self.add_document(document_id=f"doc-{len(self.documents) + 1}", text=text, metadata=metadata)

    def add_document(self, document_id: str, text: str, metadata: dict | None = None) -> None:
        embedding = embed_text(text)
        clean_metadata = metadata or {"source": "unknown"}
        self.collection.upsert(
            ids=[document_id],
            documents=[text],
            embeddings=[embedding],
            metadatas=[clean_metadata],
        )
        payload = {
            "id": document_id,
            "text": text,
            "metadata": clean_metadata,
            "embedding": embedding,
        }
        self.documents = [item for item in self.documents if item["id"] != document_id]
        self.documents.append(payload)

    def count(self) -> int:
        return self.collection.count()

    def query(self, query: str, limit: int = 3) -> list[dict]:
        query_embedding = embed_text(query)
        if self.count() == 0:
            return []

        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=min(limit, self.count()),
            include=["documents", "metadatas", "distances", "embeddings"],
        )
        ranked: list[dict] = []
        ids = results.get("ids", [[]])[0]
        documents = results.get("documents", [[]])[0]
        metadatas = results.get("metadatas", [[]])[0]
        distances = results.get("distances", [[]])[0]
        embeddings = results.get("embeddings", [[]])[0]
        for index, document_id in enumerate(ids):
            embedding = list(embeddings[index]) if len(embeddings) > index else []
            distance = float(distances[index]) if len(distances) > index else 1.0
            score = round(max(0.0, min(1.0, 1.0 - distance)), 4)
            if score == 0.0 and embedding:
                score = round(cosine_similarity(query_embedding, embedding), 4)
            ranked.append(
                {
                    "id": document_id,
                    "text": documents[index],
                    "metadata": metadatas[index] or {},
                    "embedding": embedding,
                    "score": score,
                }
            )
        return ranked

    def persist(self) -> None:
        self.load()

    def load(self) -> None:
        if self.collection.count() == 0:
            self.documents = []
            return
        payload = self.collection.get(include=["documents", "metadatas", "embeddings"])
        ids = payload.get("ids", [])
        documents = payload.get("documents", [])
        metadatas = payload.get("metadatas", [])
        embeddings = payload.get("embeddings", [])
        self.documents = [
            {
                "id": document_id,
                "text": documents[index],
                "metadata": metadatas[index] or {},
                "embedding": list(embeddings[index]) if len(embeddings) > index else [],
            }
            for index, document_id in enumerate(ids)
        ]

    def _create_client(self):
        if self.persist_path:
            self.persist_path.mkdir(parents=True, exist_ok=True)
            return chromadb.PersistentClient(path=str(self.persist_path))
        return chromadb.EphemeralClient()
