from __future__ import annotations

from datetime import datetime

import ollama

from config import db_config
from news_quiz_app.embeddings.embedder import Embedder
from news_quiz_app.embeddings.vector_store import VectorStore

SYSTEM = (
    "Answer the question using ONLY the numbered context passages. Cite sources like [1]. "
    "If the context does not contain the answer, say you don't know. Be concise."
)


class QAEngine:
    def __init__(self, store: VectorStore, embedder: Embedder, max_distance: float = 0.6) -> None:
        self.store, self.embedder, self.max_distance = store, embedder, max_distance

    def ask(self, question: str, k: int = 5, since: datetime | None = None) -> dict:
        hits = self.store.search(self.embedder.embed_query(question), k=k, since=since)
        hits = [h for h in hits if h["distance"] <= self.max_distance]
        if not hits:
            return {"answer": "I couldn't find anything relevant in the stored news.", "sources": []}

        context = "\n\n".join(
            f"[{i}] {h['title']} ({h['source']}, {h['date']})\n{h['text']}"
            for i, h in enumerate(hits, 1)
        )
        resp = ollama.chat(
            model=db_config.OLLAMA_QA_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": f"Context:\n{context}\n\nQuestion: {question}"},
            ],
            options={"temperature": 0.1},
        )
        sources = [{"n": i, "title": h["title"], "date": h["date"], "article_id": h["article_id"]}
                   for i, h in enumerate(hits, 1)]
        return {"answer": resp["message"]["content"], "sources": sources}
