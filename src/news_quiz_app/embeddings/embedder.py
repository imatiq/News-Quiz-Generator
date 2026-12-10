"""
Embedder: Gemini Embedding 1 (default) -> Gemini Embedding 2 (fallback).

  gemini-embedding-001 : task_type = RETRIEVAL_DOCUMENT / RETRIEVAL_QUERY
  gemini-embedding-2   : task prefix inside the text (no task_type)

.env (optional, these are the defaults):
    GEMINI_API_KEY=your-key
    GEMINI_EMBED_MODELS=gemini-embedding-001,gemini-embedding-2
    GEMINI_EMBED_DIM=768

Vectors of different models are NOT comparable, so every method also returns the model that
produced the vectors. VectorStore keeps one collection per model.
"""

import math
import os
import time

from dotenv import find_dotenv, load_dotenv
from google import genai
from google.genai import types

load_dotenv(find_dotenv())

DEFAULT_MODELS = "gemini-embedding-001,gemini-embedding-2"
EMBED_DIM = int(os.getenv("GEMINI_EMBED_DIM", "768"))  # 3072 is the native size; smaller is fine (MRL)
BATCH_SIZE = 16  # chunks per request (1K requests/day limit -> batch)
TPM_LIMIT = 30_000  # tokens per minute on the free tier
CHARS_PER_TOKEN = 4  # rough estimate, used only for pacing


class EmbeddingsExhausted(Exception):
    """Raised when every embedding model is out of quota or unavailable."""


def _normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class Embedder:
    def __init__(self, models: list[str] | None = None, api_key: str | None = None, max_tries: int = 2) -> None:
        key = api_key or os.getenv("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("Gemini API key missing. Set GEMINI_API_KEY in .env or pass api_key=...")
        self.client = genai.Client(api_key=key)
        raw = models or os.getenv("GEMINI_EMBED_MODELS", DEFAULT_MODELS).split(",")
        self.models = list(dict.fromkeys(m.strip() for m in raw if m.strip()))
        if not self.models:
            raise RuntimeError("No embedding models configured")
        self.max_tries = max_tries
        self.exhausted: set[str] = set()  # models finished/unavailable for this run

    # ---------------- public API ----------------
    def embed_documents(
        self, texts: list[str], title: str | None = None, model: str | None = None
    ) -> tuple[list[list[float]], str]:
        """Returns (vectors, model_used). All vectors in one call come from ONE model."""
        return self._run(texts, is_query=False, title=title, only=model)

    def embed_query(self, text: str, model: str | None = None) -> tuple[list[float], str]:
        """Returns (vector, model_used). Pass `model` to force the model that built the index."""
        vectors, used = self._run([text], is_query=True, title=None, only=model)
        return vectors[0], used

    # ---------------- internals ----------------
    def _run(self, texts, is_query, title, only):
        if not texts:
            return [], (only or self.models[0])
        candidates = [only] if only else self.models
        last_err = None
        for model in candidates:
            if model in self.exhausted:
                continue
            try:
                return self._embed_all(model, texts, is_query, title), model
            except _ModelUnavailable as e:
                last_err = e
                self.exhausted.add(model)
                print(f"[{model}] unavailable, trying next model")
        raise EmbeddingsExhausted(f"No embedding model available. Exhausted: {sorted(self.exhausted)}") from last_err

    def _embed_all(self, model: str, texts: list[str], is_query: bool, title: str | None) -> list[list[float]]:
        prepared = [self._prepare(model, t, is_query, title) for t in texts]
        out: list[list[float]] = []
        for i in range(0, len(prepared), BATCH_SIZE):
            batch = prepared[i:i + BATCH_SIZE]
            out.extend(self._embed_batch(model, batch, is_query))
            tokens = sum(len(t) for t in batch) // CHARS_PER_TOKEN
            if i + BATCH_SIZE < len(prepared):
                time.sleep(tokens / TPM_LIMIT * 60)  # stay under the tokens-per-minute limit
        return out

    @staticmethod
    def _prepare(model: str, text: str, is_query: bool, title: str | None) -> str:
        if model.startswith("gemini-embedding-2"):
            if is_query:
                return f"task: search result | query: {text}"
            return f"title: {title or 'none'} | text: {text}"
        return text  # gemini-embedding-001 uses task_type instead

    def _embed_batch(self, model: str, batch: list[str], is_query: bool) -> list[list[float]]:
        if model.startswith("gemini-embedding-2"):
            config = types.EmbedContentConfig(output_dimensionality=EMBED_DIM)
        else:
            config = types.EmbedContentConfig(
                task_type="RETRIEVAL_QUERY" if is_query else "RETRIEVAL_DOCUMENT",
                output_dimensionality=EMBED_DIM,
            )

        resp = self._call(model, batch, config)
        vectors = [list(e.values) for e in resp.embeddings]
        if len(vectors) != len(batch):  # a list may come back as ONE vector: embed one by one instead
            vectors = [list(self._call(model, t, config).embeddings[0].values) for t in batch]
        if EMBED_DIM != 3072:  # Google: non-native sizes must be normalized
            vectors = [_normalize(v) for v in vectors]
        return vectors

    def _call(self, model: str, contents, config):
        for attempt in range(self.max_tries):
            last_try = attempt == self.max_tries - 1
            try:
                return self.client.models.embed_content(model=model, contents=contents, config=config)
            except Exception as e:
                code = getattr(e, "code", None)
                print(f"[{model}] attempt {attempt + 1}/{self.max_tries} failed: {type(e).__name__} ({code})")
                if code in (400, 401, 403):
                    raise  # wrong key / bad request: retrying will not help
                if code == 404:  # wrong model name
                    raise _ModelUnavailable(model) from e
                if code == 429:
                    if last_try:
                        raise _ModelUnavailable(model) from e  # still limited after waiting: treat as daily
                    time.sleep(30)  # RPM / TPM resets within a minute
                    continue
                if last_try:
                    raise
                time.sleep(10 if code == 503 else 3)


class _ModelUnavailable(Exception):
    pass