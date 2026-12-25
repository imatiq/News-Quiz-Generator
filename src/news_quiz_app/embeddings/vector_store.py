# # from __future__ import annotations
# #
# # import re
# # from datetime import datetime
# #
# # import chromadb
# #
# # from config import db_config
# # from news_quiz_app.models import Article
# #
# #
# # def _collection_name(model: str) -> str:
# #     """One collection per embedding model (vectors of different models cannot be mixed)."""
# #     return "news_" + re.sub(r"[^a-zA-Z0-9._-]", "-", model)
# #
# #
# # class VectorStore:
# #     def __init__(self, path: str | None = None) -> None:
# #         self.client = chromadb.PersistentClient(path=path or db_config.CHROMA_PATH)
# #         self._cols: dict = {}
# #
# #     def _col(self, model: str):
# #         if model not in self._cols:
# #             self._cols[model] = self.client.get_or_create_collection(
# #                 _collection_name(model), metadata={"hnsw:space": "cosine"}
# #             )
# #         return self._cols[model]
# #
# #     def upsert_article(self, article: Article, chunks: list[str], vectors: list[list[float]], model: str) -> None:
# #         assert article.id is not None
# #         meta = {
# #             "article_id": article.id,
# #             "title": article.title,
# #             "source": article.source,
# #             "category": article.category or "",
# #             "published_ts": int(article.published_at.timestamp()),
# #             "date": article.published_at.date().isoformat(),
# #             "embed_model": model,
# #         }
# #         self._col(model).upsert(
# #             ids=[f"{article.id}:{i}" for i in range(len(chunks))],
# #             documents=chunks,
# #             embeddings=vectors,
# #             metadatas=[{**meta, "chunk": i} for i in range(len(chunks))],
# #         )
# #
# #     def search(self, vector: list[float], model: str, k: int = 5, since: datetime | None = None) -> list[dict]:
# #         """Search ONE model's collection with a query vector made by the same model."""
# #         col = self._col(model)
# #         if col.count() == 0:
# #             return []
# #         where = {"published_ts": {"$gte": int(since.timestamp())}} if since else None
# #         res = col.query(query_embeddings=[vector], n_results=k, where=where)
# #         return [
# #             {"text": d, "distance": dist, **m}
# #             for d, m, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0])
# #         ]
# #
# #     def search_text(self, embedder, query: str, k: int = 5, since: datetime | None = None) -> list[dict]:
# #         """Search every model's collection (query embedded by that model) and merge by distance."""
# #         hits: list[dict] = []
# #         for model in embedder.models:
# #             if self._col(model).count() == 0:
# #                 continue
# #             vec, used = embedder.embed_query(query, model=model)
# #             hits.extend(self.search(vec, used, k=k, since=since))
# #         return sorted(hits, key=lambda h: h["distance"])[:k]
#
#
# from __future__ import annotations
#
# import re
# from datetime import datetime
# from typing import TYPE_CHECKING
#
# import chromadb
#
# if TYPE_CHECKING:
#     from news_quiz_app.models import Article
#
#
# def _collection_name(model: str) -> str:
#     """One collection per embedding model (vectors of different models cannot be mixed)."""
#     return "news_" + re.sub(r"[^a-zA-Z0-9._-]", "-", model)
#
#
# class VectorStore:
#     def __init__(self, path: str | None = None) -> None:
#         if path is None:
#             from config import db_config  # only needed for the default path
#
#             path = db_config.CHROMA_PATH
#         self.client = chromadb.PersistentClient(path=path)
#         self._cols: dict = {}
#
#     def _col(self, model: str):
#         if model not in self._cols:
#             self._cols[model] = self.client.get_or_create_collection(
#                 _collection_name(model), metadata={"hnsw:space": "cosine"}
#             )
#         return self._cols[model]
#
#     def upsert_article(self, article: Article, chunks: list[str], vectors: list[list[float]], model: str) -> None:
#         assert article.id is not None
#         meta = {
#             "article_id": article.id,
#             "title": article.title,
#             "source": article.source,
#             "category": article.category or "",
#             "published_ts": int(article.published_at.timestamp()),
#             "date": article.published_at.date().isoformat(),
#             "embed_model": model,
#         }
#         self._col(model).upsert(
#             ids=[f"{article.id}:{i}" for i in range(len(chunks))],
#             documents=chunks,
#             embeddings=vectors,
#             metadatas=[{**meta, "chunk": i} for i in range(len(chunks))],
#         )
#
#     # def search(self, vector: list[float], model: str, k: int = 5, since: datetime | None = None) -> list[dict]:
#     #     """Search ONE model's collection with a query vector made by the same model."""
#     #     col = self._col(model)
#     #     if col.count() == 0:
#     #         return []
#     #     where = {"published_ts": {"$gte": int(since.timestamp())}} if since else None
#     #     res = col.query(query_embeddings=[vector], n_results=k, where=where)
#     #     return [
#     #         {"text": d, "distance": dist, **m}
#     #         for d, m, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0])
#     #     ]
#
#     def search(self, vector: list[float], model: str, k: int = 5,
#                since: datetime | None = None, category: str | None = None) -> list[dict]:
#         col = self._col(model)
#         if col.count() == 0:
#             return []
#
#         conditions = []
#         if since:
#             conditions.append({"published_ts": {"$gte": int(since.timestamp())}})
#         if category:
#             conditions.append({"category": category})
#
#         where = None
#         if len(conditions) == 1:
#             where = conditions[0]
#         elif len(conditions) > 1:
#             where = {"$and": conditions}
#
#         res = col.query(query_embeddings=[vector], n_results=k, where=where)
#         return [
#             {"text": d, "distance": dist, **m}
#             for d, m, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0])
#         ]
#
#     def counts(self, models: list[str]) -> dict[str, int]:
#         """Number of stored chunks per embedding model."""
#         return {m: self._col(m).count() for m in models}
#
#     def latest(self, models: list[str], n: int = 8) -> list[dict]:
#         """Newest n articles (first chunk of each, newest = highest article_id), across all model collections."""
#         rows: list[dict] = []
#         for m in models:
#             col = self._col(m)
#             if col.count() == 0:
#                 continue
#             res = col.get(where={"chunk": 0}, include=["documents", "metadatas"])
#             rows.extend({"text": d, "distance": 0.0, **meta} for d, meta in zip(res["documents"], res["metadatas"]))
#         rows.sort(key=lambda r: r["article_id"], reverse=True)
#         return rows[:n]
#
#     # def search_text(self, embedder, query: str, k: int = 5, since: datetime | None = None) -> list[dict]:
#     #     """Search every model's collection (query embedded by that model) and merge by distance."""
#     #     hits: list[dict] = []
#     #     for model in embedder.models:
#     #         if self._col(model).count() == 0:
#     #             continue
#     #         vec, used = embedder.embed_query(query, model=model)
#     #         hits.extend(self.search(vec, used, k=k, since=since))
#     #     return sorted(hits, key=lambda h: h["distance"])[:k]
#
#     def search(self, vector: list[float], model: str, k: int = 5,
#                since: datetime | None = None, category: str | None = None) -> list[dict]:
#         col = self._col(model)
#         if col.count() == 0:
#             return []
#
#         conditions = []
#         if since:
#             conditions.append({"published_ts": {"$gte": int(since.timestamp())}})
#         if category:
#             conditions.append({"category": category})
#
#         where = None
#         if len(conditions) == 1:
#             where = conditions[0]
#         elif len(conditions) > 1:
#             where = {"$and": conditions}
#
#         res = col.query(query_embeddings=[vector], n_results=k, where=where)
#         return [
#             {"text": d, "distance": dist, **m}
#             for d, m, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0])
#         ]
#
# if __name__ == "__main__":
#     # End-to-end demo: chunker -> embedder -> vector store -> search (needs GEMINI_API_KEY, 3-4 API calls).
#     # Uses a temporary Chroma folder, so your real data is not touched.
#     import tempfile
#     from types import SimpleNamespace
#
#     from chunker import chunk_text
#     from embedder import Embedder
#
#     embedder = Embedder()
#     store = VectorStore(path=tempfile.mkdtemp(prefix="chroma_demo_"))
#
#     articles = [
#         (1, "SBP raises policy rate", "The State Bank of Pakistan raised the policy rate by 100 basis points to 12 percent."),
#         (2, "Floods hit Sindh", "Heavy monsoon rains caused floods in Sindh and displaced thousands of families."),
#     ]
#     for aid, title, content in articles:
#         art = SimpleNamespace(
#             id=aid, title=title, source="demo", category="Current Affairs", published_at=datetime.now()
#         )
#         chunks = chunk_text(content)
#         vectors, model = embedder.embed_documents(chunks, title=title)
#         store.upsert_article(art, chunks, vectors, model)
#         print(f"stored article {aid}: {len(chunks)} chunk(s) via {model}")
#
#     for hit in store.search_text(embedder, "interest rate decision", k=2):
#         print(f"{hit['distance']:.3f} | {hit['title']} | {hit['embed_model']}")



from __future__ import annotations

import re
from datetime import datetime
from typing import TYPE_CHECKING

import chromadb

if TYPE_CHECKING:
    from news_quiz_app.models import Article


def _collection_name(model: str) -> str:
    """One collection per embedding model (vectors of different models cannot be mixed)."""
    return "news_" + re.sub(r"[^a-zA-Z0-9._-]", "-", model)


class VectorStore:
    def __init__(self, path: str | None = None) -> None:
        if path is None:
            from news_quiz_app.config import db_config

            path = db_config.CHROMA_PATH
        self.client = chromadb.PersistentClient(path=path)
        self._cols: dict = {}

    def _col(self, model: str):
        if model not in self._cols:
            self._cols[model] = self.client.get_or_create_collection(
                _collection_name(model), metadata={"hnsw:space": "cosine"}
            )
        return self._cols[model]

    def upsert_article(
        self, article: Article, chunks: list[str], vectors: list[list[float]], model: str
    ) -> None:
        assert article.id is not None
        meta = {
            "article_id": article.id,
            "title": article.title,
            "source": article.source,
            "category": article.category or "",
            "published_ts": int(article.published_at.timestamp()),
            "date": article.published_at.date().isoformat(),
            "embed_model": model,
        }
        self._col(model).upsert(
            ids=[f"{article.id}:{i}" for i in range(len(chunks))],
            documents=chunks,
            embeddings=vectors,
            metadatas=[{**meta, "chunk": i} for i in range(len(chunks))],
        )

    def search(
        self,
        vector: list[float],
        model: str,
        k: int = 5,
        since: datetime | None = None,
        category: str | None = None,
    ) -> list[dict]:
        col = self._col(model)
        if col.count() == 0:
            return []

        conditions = []
        if since:
            conditions.append({"published_ts": {"$gte": int(since.timestamp())}})
        if category:
            conditions.append({"category": category})

        where = None
        if len(conditions) == 1:
            where = conditions[0]
        elif len(conditions) > 1:
            where = {"$and": conditions}

        res = col.query(query_embeddings=[vector], n_results=k, where=where)
        return [
            {"text": d, "distance": dist, **m}
            for d, m, dist in zip(
                res["documents"][0], res["metadatas"][0], res["distances"][0]
            )
        ]

    def search_text(
        self,
        embedder,
        query: str,
        k: int = 5,
        since: datetime | None = None,
        category: str | None = None,
        model: str | None = None,
    ) -> list[dict]:
        """Query ONE model's collection. Never merge distances across models."""
        if model is None:
            counts = self.counts(embedder.models)
            model = (
                max(counts, key=counts.get)
                if any(counts.values())
                else embedder.models[0]
            )
        if self._col(model).count() == 0:
            return []
        vec, used = embedder.embed_query(query, model=model)
        return self.search(vec, used, k=k, since=since, category=category)

    def counts(self, models: list[str]) -> dict[str, int]:
        return {m: self._col(m).count() for m in models}

    def latest(self, models: list[str], n: int = 8) -> list[dict]:
        seen: set[int] = set()
        rows: list[dict] = []
        for m in models:
            col = self._col(m)
            if col.count() == 0:
                continue
            res = col.get(where={"chunk": 0}, include=["documents", "metadatas"])
            for d, meta in zip(res["documents"], res["metadatas"]):
                aid = meta["article_id"]
                if aid in seen:
                    continue
                seen.add(aid)
                rows.append({"text": d, "distance": 0.0, **meta})
        rows.sort(key=lambda r: r["article_id"], reverse=True)
        return rows[:n]