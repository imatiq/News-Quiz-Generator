"""Step 4 - Rerank: local cross-encoder (no API quota). Falls back to vector distance."""
from __future__ import annotations

from news_quiz_app.qa_pipline import qa_config


class Reranker:
    def __init__(self, model_name: str | None = None, use_cross_encoder: bool | None = None) -> None:
        self.model_name = model_name or qa_config.RERANKER_MODEL
        self.use_cross = qa_config.USE_CROSS_ENCODER if use_cross_encoder is None else use_cross_encoder
        self._tok = None
        self._model = None
        self._load_failed = False

    def _load(self) -> bool:
        if self._model is not None:
            return True
        if self._load_failed or not self.use_cross:
            return False
        try:
            from transformers import AutoModelForSequenceClassification, AutoTokenizer

            self._tok = AutoTokenizer.from_pretrained(self.model_name)
            self._model = AutoModelForSequenceClassification.from_pretrained(self.model_name).eval()
            return True
        except Exception as e:  # no internet / model missing -> use distance instead
            print(f"[reranker] cross-encoder unavailable ({type(e).__name__}); using vector distance")
            self._load_failed = True
            return False

    def _cross_scores(self, query: str, hits: list[dict]) -> list[float]:
        import torch

        pairs_q = [query] * len(hits)
        pairs_d = [f"{h.get('title', '')}. {h['text']}" for h in hits]
        enc = self._tok(pairs_q, pairs_d, padding=True, truncation=True, max_length=512, return_tensors="pt")
        with torch.no_grad():
            logits = self._model(**enc).logits
        return logits.view(-1).tolist()

    def rerank(self, query: str, hits: list[dict], top_n: int | None = None) -> tuple[list[dict], str]:
        """Returns (top hits sorted best-first, mode) where mode is 'cross' or 'distance'."""
        top_n = top_n or qa_config.TOP_N
        if not hits:
            return [], "distance"
        if self._load():
            for h, s in zip(hits, self._cross_scores(query, hits)):
                h["score"] = s
            return sorted(hits, key=lambda h: h["score"], reverse=True)[:top_n], "cross"
        for h in hits:
            h["score"] = -h["distance"]
        return sorted(hits, key=lambda h: h["distance"])[:top_n], "distance"


def is_relevant(top_hits: list[dict], mode: str) -> bool:
    """Step 5 - Relevance check on the best chunk."""
    if not top_hits:
        return False
    best = top_hits[0]
    if mode == "cross":
        return best["score"] >= qa_config.MIN_RERANK_SCORE
    return best["distance"] <= qa_config.MAX_DISTANCE
