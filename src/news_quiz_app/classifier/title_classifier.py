from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass

import ollama

from news_quiz_app.models import ALL_CATEGORIES, RELEVANT_CATEGORIES

log = logging.getLogger(__name__)

# db_config import nahi karte: wo import par MySQL connection kholta hai
DEFAULT_MODEL = os.getenv("OLLAMA_CLASSIFIER_MODEL", "llama3")


def _find(keyword: str) -> str:
    """Pick the category name from models.py, so labels never drift from it."""
    for cat in ALL_CATEGORIES:
        if keyword in cat.lower():
            return cat
    raise ValueError(f"No category containing {keyword!r} in ALL_CATEGORIES={ALL_CATEGORIES}")


POL, CUR, INTL = _find("polit"), _find("current"), _find("international")
ADS, IRR = _find("ads"), _find("irrelevant")

SYSTEM = f"""You classify Pakistani news items by headline into EXACTLY one of these labels:
{ALL_CATEGORIES}

Rules:
- {ADS}: promotions, discounts, sponsored posts, product or service marketing.
- {POL}: Pakistani politics, parties, parliament, elections, government decisions.
- {CUR}: other Pakistani public-interest news (economy, prices, courts, police, weather disasters, society).
- {INTL}: world news AND Pakistan's relations or trade with other countries, foreign leaders visiting Pakistan.
- {IRR}: sports, entertainment, lifestyle, health tips, routine weather, anything else.
Use the label text exactly as written. Do not add words to it.

Examples:
"PTI announces nationwide protest movement" -> {POL}
"Petrol price cut by Rs5 per litre" -> {CUR}
"Pakistan, Iran agree to boost border trade" -> {INTL}
"Buy one get one free this Eid" -> {ADS}
"Babar Azam hits century in third ODI" -> {IRR}

Reply ONLY with JSON: {{"category": "<label>", "confidence": <0 to 1>}}"""

SCHEMA = {
    "type": "object",
    "properties": {
        "category": {"type": "string", "enum": list(ALL_CATEGORIES)},
        "confidence": {"type": "number"},
    },
    "required": ["category", "confidence"],
}


def normalize_label(raw: object) -> str | None:
    """Safety net if the model still drifts. Always returns a name from ALL_CATEGORIES."""
    if not isinstance(raw, str):
        return None
    s = raw.strip().lower()
    for cat in ALL_CATEGORIES:
        if s == cat.lower():
            return cat
    if "polit" in s:
        return POL
    if "international" in s or "world" in s or "foreign" in s:
        return INTL
    if "pakistan" in s or "current" in s:
        return CUR
    if s in {"ad", "ads", "advertisement", "advertising"}:
        return ADS
    if "irrelevant" in s:
        return IRR
    return None


@dataclass
class ClassResult:
    category: str
    confidence: float

    @property
    def relevant(self) -> bool:
        return self.category in RELEVANT_CATEGORIES


class TitleClassifier:
    def __init__(self, model: str | None = None) -> None:
        self.model = model or DEFAULT_MODEL
        self._cache: dict[tuple[str, str | None], ClassResult] = {}

    def _chat(self, user: str, fmt):
        return ollama.chat(
            model=self.model,
            messages=[
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": user},
            ],
            format=fmt,
            keep_alive="30m",
            options={"temperature": 0, "num_predict": 48},
        )

    def classify(self, title: str, lead: str | None = None) -> ClassResult:
        """Raises if Ollama is down / returns broken JSON, so the caller can retry later.
        (Pehle error par article 'Irrelevant' ban kar hamesha ke liye skip ho jata tha.)"""
        key = (title.strip().lower(), lead)
        if key in self._cache:
            return self._cache[key]

        user = f"Headline: {title}"
        if lead:
            user += f"\nFirst paragraph: {lead[:600]}"
        try:
            resp = self._chat(user, SCHEMA)
        except ollama.ResponseError:
            log.warning("schema format unsupported, falling back to plain json")
            resp = self._chat(user, "json")

        data = json.loads(resp["message"]["content"])
        category = normalize_label(data.get("category"))
        confidence = float(data.get("confidence", 0))
        if category is None:
            # model ne jawab diya magar label samajh nahi aaya: confidence 0, caller dobara try kar sakta hai
            log.warning("unmappable label %r for %r", data.get("category"), title)
            category, confidence = IRR, 0.0

        result = ClassResult(category, max(0.0, min(1.0, confidence)))
        self._cache[key] = result
        return result