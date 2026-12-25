"""Classify new scraped articles.

Run:  uv run python -m news_quiz_app.classifier.run_classifier
      uv run python -m news_quiz_app.classifier.run_classifier --every-minutes 70
"""
from __future__ import annotations

import argparse
import logging
from datetime import datetime, timezone

from news_quiz_app.classifier.title_classifier import TitleClassifier
from news_quiz_app.storage import tracking

log = logging.getLogger(__name__)


def run_classifier() -> dict[int, dict]:
    articles = tracking.pending("classify")
    if not articles:
        log.info("No new articles to classify")
        return {}

    classifier = TitleClassifier()  # ek hi baar banao

    done: dict[int, dict] = {}
    for article in articles:
        aid = article["id"]
        try:
            result = classifier.classify(article["title"])
        except ConnectionError:
            log.error("Ollama is not reachable, will resume next run")
            break  # article pending rehta hai
        except Exception as e:
            log.exception("classify failed for id=%s", aid)
            tracking.mark(aid, "classify", "failed", f"{type(e).__name__}: {e}")
            continue

        tracking.set_category(aid, result.category, result.confidence)
        tracking.mark(aid, "classify", "done")
        done[aid] = {**article, "category": result.category, "confidence": result.confidence}
        log.info("id=%s -> %s (%.2f)", aid, result.category, result.confidence)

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