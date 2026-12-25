"""Step 3 - Retrieve: fetch candidate chunks from Chroma, with date / category filters."""
from __future__ import annotations

from datetime import datetime, time, timezone

from news_quiz_app.qa_pipline import qa_config
from news_quiz_app.qa_pipline.query_processor import ProcessedQuery


class Retriever:
    def __init__(self, embedder, store) -> None:
        self.embedder = embedder
        self.store = store

    def retrieve(self, q: ProcessedQuery, k: int | None = None) -> list[dict]:
        k = k or qa_config.RETRIEVE_K
        since = None
        if q.date_from:
            since = datetime.combine(q.date_from, time.min, tzinfo=timezone.utc)
            k *= 3  # a date window drops many hits afterwards, so fetch more first

        hits = self.store.search_text(
            self.embedder, q.text, k=k, since=since, category=q.category
        )
        if q.date_from or q.date_to:  # upper bound is applied here (store only has "since")
            lo = q.date_from.isoformat() if q.date_from else "0000-00-00"
            hi = q.date_to.isoformat() if q.date_to else "9999-99-99"
            hits = [h for h in hits if lo <= h.get("date", "") <= hi]
        return hits

    def latest(self, q: ProcessedQuery, n: int = 6) -> list[dict]:
        """Newest articles (first chunk of each) for 'latest news / summary' questions."""
        rows = self.store.latest(self.embedder.models, n=500 if (q.date_from or q.category) else n)
        if q.date_from or q.date_to:
            lo = q.date_from.isoformat() if q.date_from else "0000-00-00"
            hi = q.date_to.isoformat() if q.date_to else "9999-99-99"
            rows = [r for r in rows if lo <= r.get("date", "") <= hi]
        if q.category:
            rows = [r for r in rows if r.get("category") == q.category]
        return rows[:n]