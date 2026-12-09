import ollama

from news_quiz_app import config


class Embedder:
    """nomic-embed-text expects task prefixes."""

    def __init__(self, model: str | None = None) -> None:
        self.model = model or config.OLLAMA_EMBED_MODEL

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._embed([f"search_document: {t}" for t in texts])

    def embed_query(self, text: str) -> list[float]:
        return self._embed([f"search_query: {text}"])[0]

    def _embed(self, texts: list[str]) -> list[list[float]]:
        return ollama.embed(model=self.model, input=texts)["embeddings"]
