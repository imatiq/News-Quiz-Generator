"""
Step 3: embed verified articles and store them in Chroma.

For every article:  chunker.chunk_text -> embedder.embed_documents -> vector_store.upsert_article

Reads   : ../Files/verified_articles.jsonl    (output of verify_categories.py)
Tracks  : ../Files/last_embedded_id.txt       (progress is saved after every article)
Stores  : Chroma at db_config.CHROMA_PATH     (one collection per embedding model)

Keep chunker.py, embedder.py, vector_store.py and this file in the same folder.

Run:
    python embed_articles.py
"""

import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlparse

from chunker import chunk_text
from embedder import Embedder, EmbeddingsExhausted
from vector_store import VectorStore

VERIFIED_FILE = Path("../Files/verified_articles.jsonl")
LAST_EMBEDDED_FILE = Path("../Files/last_embedded_id.txt")


def last_embedded_id() -> int:
    try:
        return int(LAST_EMBEDDED_FILE.read_text().strip())
    except (FileNotFoundError, ValueError):
        return 0


def save_last_embedded_id(article_id: int) -> None:
    LAST_EMBEDDED_FILE.parent.mkdir(parents=True, exist_ok=True)
    LAST_EMBEDDED_FILE.write_text(str(article_id))


def to_article(rec: dict) -> SimpleNamespace:
    """Builds the fields VectorStore.upsert_article needs from a verified_articles.jsonl record."""
    published = datetime.now()
    if rec.get("published_at"):
        try:
            published = datetime.fromisoformat(str(rec["published_at"]))
        except ValueError:
            pass
    url = rec.get("source_url", "")
    return SimpleNamespace(
        id=rec["id"],
        title=rec.get("title", ""),
        source=urlparse(url).netloc or "unknown",
        category=rec.get("category", ""),
        published_at=published,
    )


def run_embedder(
    verified_path: Path = VERIFIED_FILE,
    last_id: int = 0,
    embedder: Embedder | None = None,
    store: VectorStore | None = None,
) -> int:
    if not verified_path.exists():
        print(f"{verified_path} not found. Run verify_categories.py first")
        return 0

    with verified_path.open(encoding="utf-8") as f:
        records = [json.loads(line) for line in f if line.strip()]
    new_records = sorted((r for r in records if r["id"] > last_id), key=lambda r: r["id"])
    if not new_records:
        print("No new articles to embed")
        return 0

    embedder = embedder or Embedder()
    store = store or VectorStore()

    print(f"Embedding {len(new_records)} articles (models: {embedder.models})")
    done = 0
    for rec in new_records:
        aid = rec["id"]
        chunks = chunk_text(rec.get("content", ""))  # 1) chunker
        if not chunks:
            print(f"{aid} skip: empty content")
            save_last_embedded_id(aid)
            continue
        try:
            vectors, model = embedder.embed_documents(chunks, title=rec.get("title"))  # 2) embedder
        except EmbeddingsExhausted:
            print("Saare embedding models ka quota khatam, kal dobara chalao (progress save hai)")
            break  # id save NAHI hogi, kal yahin se resume
        store.upsert_article(to_article(rec), chunks, vectors, model)  # 3) vector store

        done += 1
        print(f"{aid} stored: {len(chunks)} chunk(s) via {model}")
        save_last_embedded_id(aid)  # har article ke baad progress save
    return done


if __name__ == "__main__":
    n = run_embedder(last_id=last_embedded_id())
    print(f"Done: {n} articles embedded")