from __future__ import annotations
import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.interval import IntervalTrigger

from news_quiz_app.utils import last_classified_id,save_new_cls_id
import ollama
from config import db_config
from news_quiz_app.models import ALL_CATEGORIES, RELEVANT_CATEGORIES

log = logging.getLogger(__name__)


def _find(keyword: str) -> str:
    """Pick the category name from YOUR models.py, so labels never drift from it."""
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
        self.model = model or getattr(db_config, "OLLAMA_CLASSIFIER_MODEL", "llama3")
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
        key = (title.strip().lower(), lead)
        if key in self._cache:
            return self._cache[key]

        user = f"Headline: {title}"
        if lead:
            user += f"\nFirst paragraph: {lead[:600]}"
        try:
            try:
                resp = self._chat(user, SCHEMA)
            except Exception:
                log.warning("schema format unsupported, falling back to plain json")
                resp = self._chat(user, "json")
            data = json.loads(resp["message"]["content"])
            category = normalize_label(data.get("category"))
            confidence = float(data.get("confidence", 0))
            if category is None:
                log.warning("unmappable label %r for %r", data.get("category"), title)
                category, confidence = IRR, 0.0
        except Exception:
            log.exception("classification failed for %r", title)
            category, confidence = IRR, 0.0

        result = ClassResult(category, max(0.0, min(1.0, confidence)))
        self._cache[key] = result
        return result

ART_FILE = Path("../Files/scrapped_articles.jsonl")
CLS_OUT_FILE = Path("../Files/classified_articles.jsonl")


def append_jsonl(item: dict, path: Path = CLS_OUT_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(item, ensure_ascii=False, default=str) + "\n")


def run_classifier() -> dict:
    last_id = last_classified_id()
    classifier = TitleClassifier(model="llama3")           # ek hi baar banao

    with ART_FILE.open(encoding="utf-8") as f:
        articles = [json.loads(line) for line in f if line.strip()]

    classified_articles = {}                               # {id: article + category}
    for article in articles:
        if article["id"] <= last_id:
            continue

        print(article["id"])
        try:
            category = classifier.classify(article["title"])
        except Exception as e:
            print(f"  failed: {type(e).__name__}: {e}")
            break                                          # ID save nahi, kal yahin se resume

        classified = {**article, "category": category}
        classified_articles[article["id"]] = classified
        append_jsonl(classified)                           # 1) pehle article save
        save_new_cls_id(article["id"])                     # 2) phir progress ID
        print(category)
        print(100 * "=")

    return classified_articles

run_classifier()
# if __name__ == "__main__":
#     scheduler = BlockingScheduler(timezone="UTC")
#     scheduler.add_job(
#         run_classifier,
#         trigger=IntervalTrigger(minutes=70),
#         next_run_time=datetime.now(timezone.utc),   # start hote hi pehla run
#         max_instances=1,                            # overlap nahi hoga
#         coalesce=True,                              # missed runs merge ho jayenge
#         id="Classify Articles",
#     )
#     log.info("Scheduler started: every 1:10 hours. Ctrl+C to stop.")
#     try:
#         scheduler.start()
#     except (KeyboardInterrupt, SystemExit):
#         log.info("Scheduler stopped")