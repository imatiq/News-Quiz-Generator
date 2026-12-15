from __future__ import annotations

import hashlib
from datetime import datetime

from pydantic import BaseModel

RELEVANT_CATEGORIES = {
    "Political Affairs",
    "Current Affairs",
    "International Affairs",
}

# display name <-> categories.slug in MySQL (the single place that knows both)
CATEGORY_SLUGS = {
    "Political Affairs": "political",
    "Current Affairs": "current-affairs-pk",
    "International Affairs": "international",
}
SLUG_NAMES = {
    "political": "Political Affairs of Pakistan",
    "current-affairs-pk": "Current Affairs of Pakistan",
    "international": "International Affairs",
}
RELEVANT_SLUGS = set(SLUG_NAMES)


def category_slug(name: str | None) -> str:
    """'Political Affairs' / 'Political affairs of Pakistan' / 'political' -> 'political'.
    Raises ValueError for anything else (Ads, Irrelevant, typos)."""
    key = (name or "").strip().lower()
    for display, slug in CATEGORY_SLUGS.items():
        if key in (slug, display.lower(), SLUG_NAMES[slug].lower()):
            return slug
    raise ValueError(f"Unknown category: {name!r}")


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
