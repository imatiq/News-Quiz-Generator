from __future__ import annotations
import hashlib
from datetime import datetime
from pydantic import BaseModel

RELEVANT_CATEGORIES = {
    "Political affairs of Pakistan",
    "Current affairs of Pakistan",
    "International affairs",
}

ALL_CATEGORIES = ["Ads", *sorted(RELEVANT_CATEGORIES), "Irrelevant"]

class Article(BaseModel):
    id: int | None = None
    title: str
    url: str
    source: str
    published_at: datetime
    content: str = ""
    category: str | None = None

    @property
    def content_hash(self) -> str:
        return hashlib.sha256(self.content.encode("utf-8")).hexdigest()

class MCQ(BaseModel):
    question: str
    options: list[str]
    correct_index: int
    explanation: str
    evidence: str  # sentence copied verbatim from the article

class QuizBundle(BaseModel):
    facts: list[str]
    mcqs: list[MCQ]
