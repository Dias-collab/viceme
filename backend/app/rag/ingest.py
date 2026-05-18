from pathlib import Path

from app.rag.chroma_store import ChromaStore


def chunk_text(text: str, chunk_size: int = 700, overlap: int = 100) -> list[str]:
    clean_text = "\n".join(line.strip() for line in text.splitlines() if line.strip())
    if not clean_text:
        return []
    if chunk_size <= overlap:
        raise ValueError("chunk_size must be greater than overlap")

    chunks: list[str] = []
    start = 0
    while start < len(clean_text):
        chunk = clean_text[start : start + chunk_size].strip()
        if chunk:
            chunks.append(chunk)
        start += chunk_size - overlap
    return chunks


def ingest_markdown_folder(
    folder: Path,
    store: ChromaStore,
    chunk_size: int = 700,
    overlap: int = 100,
) -> int:
    count = 0
    for path in folder.glob("*.md"):
        chunks = chunk_text(path.read_text(encoding="utf-8"), chunk_size=chunk_size, overlap=overlap)
        for index, chunk in enumerate(chunks):
            store.add_document(
                document_id=f"{path.stem}-{index}",
                text=chunk,
                metadata={
                    "source": path.name,
                    "path": str(path),
                    "chunk_index": index,
                },
            )
            count += 1
    store.persist()
    return count


def ingest_to_chroma(
    docs_path: Path | str,
    persist_path: Path | str | None = None,
    collection_name: str = "viceme_knowledge",
) -> ChromaStore:
    store = ChromaStore(collection_name=collection_name, persist_path=persist_path)
    ingest_markdown_folder(Path(docs_path), store)
    return store


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Ingest markdown docs into the ViceMe Chroma store.")
    parser.add_argument("docs_path", type=Path)
    parser.add_argument("--persist-path", type=Path, default=Path("chroma_store.json"))
    parser.add_argument("--collection-name", default="viceme_knowledge")
    args = parser.parse_args()

    store = ingest_to_chroma(
        docs_path=args.docs_path,
        persist_path=args.persist_path,
        collection_name=args.collection_name,
    )
    print({"collection": store.collection_name, "documents": store.count(), "persist_path": str(args.persist_path)})


if __name__ == "__main__":
    main()
