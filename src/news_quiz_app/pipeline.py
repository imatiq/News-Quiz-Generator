# from __future__ import annotations
#
# import logging
#
# from  config import db_config
# from news_quiz_app.classifier.title_classifier import TitleClassifier
# from news_quiz_app.embeddings.chunker import chunk_text
# from news_quiz_app.embeddings.embedder import Embedder
# from news_quiz_app.embeddings.vector_store import VectorStore
# from news_quiz_app.generator.quiz_generator import QuizGenerator
# from news_quiz_app.generator.validator import QuizValidator
# from news_quiz_app.models import RELEVANT_CATEGORIES
# from news_quiz_app.scrapers.base import NewsScraper
# from news_quiz_app.storage.repository import Repository
#
# log = logging.getLogger(__name__)
#
#
# class Pipeline:
#     """Stages are resumable via articles.status:
#     listed -> classified -> quizzed -> embedded   (or skipped)"""
#
#     def __init__(self, scraper: NewsScraper, repo: Repository | None = None) -> None:
#         self.scraper = scraper
#         self.repo = repo or Repository()
#         self.classifier = TitleClassifier()
#         self.generator = QuizGenerator()
#         self.validator = QuizValidator()
#         self.embedder = Embedder()
#         self.store = VectorStore()
#
#     def run(self) -> dict[str, int]:
#         stats = {"seen": 0, "skipped": 0, "done": 0, "failed": 0}
#         for listed in self.scraper.list_latest():
#             stats["seen"] += 1
#             article_id, status = self.repo.upsert_article(listed)
#             if status == "embedded":
#                 continue
#             if status == "skipped":
#                 stats["skipped"] += 1
#                 continue
#             try:
#                 outcome = self._process(article_id, status)
#                 stats["skipped" if outcome == "skipped" else "done"] += 1
#             except Exception:
#                 stats["failed"] += 1
#                 log.exception("failed on article %s (%s)", article_id, listed.url)
#         return stats
#
#     def _process(self, article_id: int, status: str) -> str:
#         article = self.repo.get_article(article_id)
#
#         if status == "listed":
#             result = self.classifier.classify(article.title)
#             if result.confidence < db_config.CLASSIFY_CONFIDENCE_THRESHOLD:
#                 # Low confidence on title alone -> add first paragraph and retry once
#                 article.content = self.scraper.fetch_content(article.url)
#                 self.repo.save_content(article_id, article.content)
#                 result = self.classifier.classify(article.title, lead=article.content[:600])
#             if result.category not in RELEVANT_CATEGORIES:
#                 self.repo.set_category(article_id, result.category, "skipped")
#                 return "skipped"
#             article.category = result.category
#             self.repo.set_category(article_id, result.category, "classified")
#             status = "classified"
#
#         if status == "classified":
#             if not article.content:
#                 article.content = self.scraper.fetch_content(article.url)
#                 self.repo.save_content(article_id, article.content)
#             bundle = self.generator.generate(article)
#             bundle = self.validator.filter(bundle, article.content)
#             facts, quizzes = self.repo.save_bundle(article_id, article.category or "", bundle)
#             log.info("article %s: saved %d facts, %d quizzes", article_id, facts, quizzes)
#             self.repo.set_status(article_id, "quizzed")
#             status = "quizzed"
#
#         if status == "quizzed":
#             chunks = chunk_text(article.content)
#             if chunks:
#                 self.store.upsert_article(article, chunks, self.embedder.embed_documents(chunks))
#             self.repo.set_status(article_id, "embedded")
#         return "done"
