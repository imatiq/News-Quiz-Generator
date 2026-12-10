"""Classify new scraped articles.

Run:  uv run python -m news_quiz_app.classifier.run_classifier
      uv run python -m news_quiz_app.classifier.run_classifier --every-minutes 70
"""
from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from news_quiz_app.classifier.title_classifier import TitleClassifier
from news_quiz_app.utils import DATA_DIR, last_classified_id, save_new_cls_id

log = logging.getLogger(__name__)

ART_FILE = DATA_DIR / "scrapped_articles.jsonl"
CLS_OUT_FILE = DATA_DIR / "classified_articles.jsonl"


def append_jsonl(item: dict, path: Path = CLS_OUT_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(item, ensure_ascii=False, default=str) + "\n")


def run_classifier() -> dict[int, dict]:
    if not ART_FILE.exists():
        log.warning("%s not found. Run the scraper first", ART_FILE)
        return {}

    last_id = last_classified_id()
    classifier = TitleClassifier()  # ek hi baar banao

    with ART_FILE.open(encoding="utf-8") as f:
        articles = [json.loads(line) for line in f if line.strip()]
    articles.sort(key=lambda a: a["id"])

    done: dict[int, dict] = {}
    for article in articles:
        if article["id"] <= last_id:
            continue
        try:
            result = classifier.classify(article["title"])
        except Exception:
            log.exception("classify failed for id=%s, will resume from here next run", article["id"])
            break  # ID save nahi hota, agli run yahin se resume

        # BUG FIX: pehle poora ClassResult object save ho raha tha (json mein repr string ban jata tha)
        record = {**article, "category": result.category, "confidence": result.confidence}
        append_jsonl(record)                    # 1) pehle article save
        save_new_cls_id(article["id"])          # 2) phir progress ID
        done[article["id"]] = record
        log.info("id=%s -> %s (%.2f)", article["id"], result.category, result.confidence)

    return done


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    p = argparse.ArgumentParser()
    p.add_argument("--every-minutes", type=int, default=0, help="0 = run once")
    args = p.parse_args()

    if not args.every_minutes:
        run_classifier()
        return

    from apscheduler.schedulers.blocking import BlockingScheduler
    from apscheduler.triggers.interval import IntervalTrigger

    scheduler = BlockingScheduler(timezone="UTC")
    scheduler.add_job(
        run_classifier,
        trigger=IntervalTrigger(minutes=args.every_minutes),
        next_run_time=datetime.now(timezone.utc),
        max_instances=1,
        coalesce=True,
        id="classify_articles",
    )
    log.info("Scheduler started: every %d min. Ctrl+C to stop.", args.every_minutes)
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        log.info("Scheduler stopped")


if __name__ == "__main__":
    main()