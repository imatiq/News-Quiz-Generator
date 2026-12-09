from __future__ import annotations

from datetime import datetime

import chromadb

from news_quiz_app import config
from news_quiz_app.models import Article


class VectorStore:
    def __init__(self, path: str | None = None) -> None:
        client = chromadb.PersistentClient(path=path or config.CHROMA_PATH)
        self.col = client.get_or_create_collection("news", metadata={"hnsw:space": "cosine"})

    def upsert_article(self, article: Article, chunks: list[str], vectors: list[list[float]]) -> None:
        assert article.id is not None
        meta = {
            "article_id": article.id,
            "title": article.title,
            "source": article.source,
            "category": article.category or "",
            "published_ts": int(article.published_at.timestamp()),
            "date": article.published_at.date().isoformat(),
        }
        self.col.upsert(
            ids=[f"{article.id}:{i}" for i in range(len(chunks))],
            documents=chunks,
            embeddings=vectors,
            metadatas=[{**meta, "chunk": i} for i in range(len(chunks))],
        )

    def search(self, vector: list[float], k: int = 5, since: datetime | None = None) -> list[dict]:
        where = {"published_ts": {"$gte": int(since.timestamp())}} if since else None
        res = self.col.query(query_embeddings=[vector], n_results=k, where=where)
        return [
            {"text": d, "distance": dist, **m}
            for d, m, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0])
        ]
