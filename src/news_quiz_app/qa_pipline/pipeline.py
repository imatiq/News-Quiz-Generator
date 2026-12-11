"""
User -> Query -> Process --+-- news  -> Retrieve -> Rerank -> Relevance check -> Context -> Gemini -> Response
                           |                                        '-- low score -> "sorry! ..."
                           '-- other -> Local LLM (Ollama) -> Response
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from news_quiz_app.qa_pipline import qa_config
from news_quiz_app.qa_pipline.context_builder import build_context
from news_quiz_app.qa_pipline.llm import GeminiLLM, LLMUnavailable, LocalLLM
from news_quiz_app.qa_pipline.prompts import QA_PROMPT
from news_quiz_app.qa_pipline.query_processor import process_query
from news_quiz_app.qa_pipline.reranker import Reranker, is_relevant
from news_quiz_app.qa_pipline.retriever import Retriever
from news_quiz_app.qa_pipline.validator import find_unknown_urls


CANNED = {
    "hi": "Hello! Ask me anything about the news.",
    "hello": "Hello! Ask me anything about the news.",
    "hey": "Hello! Ask me anything about the news.",
    "salam": "Walaikum assalam! Khabron ke baare mein poochein.",
    "assalamualaikum": "Walaikum assalam! Khabron ke baare mein poochein.",
    "thanks": "You're welcome!",
    "thank you": "You're welcome!",
    "shukriya": "Koi baat nahi!",
    "bye": "Goodbye!",
}


LATEST_N = int(os.getenv("QA_LATEST_N", "6"))   # articles used for "latest news" questions


@dataclass
class QAResponse:
    answer: str
    route: str                       # news | local | no_info | error
    sources: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


class QAPipeline:
    def __init__(self, embedder=None, store=None, gemini=None, local=None, reranker=None) -> None:
        self._embedder, self._store = embedder, store
        self._gemini, self._local = gemini, local
        self.reranker = reranker or Reranker()
        self._retriever = None

    # lazy creation: a "hello" never needs Chroma or Gemini
    @property
    def retriever(self) -> Retriever:
        if self._retriever is None:
            if self._embedder is None:
                from news_quiz_app.embeddings.embedder import Embedder

                self._embedder = Embedder()
            if self._store is None:
                from news_quiz_app.embeddings.vector_store import VectorStore

                path = os.getenv("CHROMA_PATH")
                if not path:
                    raise RuntimeError("Set CHROMA_PATH in .env (folder that holds chroma.sqlite3)")
                self._store = VectorStore(path=path)
            self._retriever = Retriever(self._embedder, self._store)
        return self._retriever

    @property
    def gemini(self) -> GeminiLLM:
        self._gemini = self._gemini or GeminiLLM()
        return self._gemini

    @property
    def local(self) -> LocalLLM:
        self._local = self._local or LocalLLM()
        return self._local

    def _local_reply(self, text: str) -> QAResponse:
        canned = CANNED.get(text.lower().strip("!. ?"))
        if canned:                                                    # greetings: no LLM needed
            return QAResponse(canned, "local")
        try:
            return QAResponse(self.local.chat(text), "local")
        except LLMUnavailable as e:
            return QAResponse("Local assistant is offline. Please ask me about the news.", "error", warnings=[str(e)])

    def ask(self, query: str, category: str | None = None) -> QAResponse:
        q = process_query(query, category=category)                       # 2. Process
        if qa_config.DEBUG:
            print(f"[qa] {q}")
        if not q.text:
            return QAResponse("Please type a question.", "local")

        if q.route == "local":                                            # irrelevant -> local LLM
            return self._local_reply(q.text)

        try:
            if q.mode == "latest":                                        # "latest news / summary"
                top = self.retriever.latest(q, n=LATEST_N)
                relevant = bool(top)
            else:
                hits = self.retriever.retrieve(q)                         # 3. Retrieve
                top, mode = self.reranker.rerank(q.text, hits)            # 4. Rerank
                relevant = is_relevant(top, mode)                         # 5. Relevance check
                if qa_config.DEBUG:
                    print(f"[qa] mode={mode} retrieved={len(hits)} top="
                          f"{[(round(h['score'], 2), round(h['distance'], 2)) for h in top]}")
        except Exception as e:
            return QAResponse(f"[Retrieval failed: {e}]", "error")

        if not relevant:
            if q.route == "auto":                                         # not about our news -> local LLM
                return self._local_reply(q.text)
            return QAResponse(qa_config.NO_INFO_MESSAGE, "no_info")

        context, sources = build_context(top)                             # 6. Context
        prompt = QA_PROMPT.format(context=context, question=q.text)       # 7. Content + query
        try:
            answer = self.gemini.generate(prompt)                         # 8. LLM
        except LLMUnavailable as e:
            return QAResponse("[Gemini unavailable, please try again in a minute]", "error",
                              sources=sources, warnings=[str(e)])

        warnings = []
        unknown = find_unknown_urls(answer, [s["url"] for s in sources])  # 9. Validate
        if unknown:
            warnings.append(f"URLs not found in context: {unknown}")
        return QAResponse(answer, "news", sources=sources, warnings=warnings)