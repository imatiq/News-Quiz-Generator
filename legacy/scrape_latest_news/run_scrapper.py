import logging
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.interval import IntervalTrigger

from scrape_latest_news.fetch_urls import get_urls
from scrape_latest_news.scrape_article import scrape_article
from news_quiz_app.storage import tracking

SOURCE_URL = "https://tribune.com.pk/today-paper"
MAX_AGE = timedelta(hours=12)
PKT = timezone(timedelta(hours=12))

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("scraper")


def is_recent(published):
    if published.tzinfo is None:
        published = published.replace(tzinfo=PKT)
    return datetime.now(timezone.utc) - published <= MAX_AGE


def run_scrape():
    log.info("Scrape started")
    try:
        links = get_urls(SOURCE_URL)
        if not links:
            return
        seen = tracking.known_urls(links)
        new_links = [u for u in links if u not in seen]

        saved = skipped = 0
        for url in new_links:
            try:
                a = scrape_article(url)
                if a and is_recent(a["publish_date"]):
                    saved += tracking.add_article(
                        url=a["source_url"], title=a["title"], content=a["content"],
                        published_at=a["publish_date"],
                    )
                else:
                    skipped += 1
            except Exception as e:
                log.warning("Failed %s -> %s", url, e)

        log.info("Links: %d | New: %d | Saved: %d | Skipped: %d",
                 len(links), len(new_links), saved, skipped)
    except Exception:
        log.exception("Scrape run failed")


if __name__ == "__main__":
    scheduler = BlockingScheduler(timezone="UTC")
    scheduler.add_job(
        run_scrape,
        trigger=IntervalTrigger(hours=12),
        next_run_time=datetime.now(timezone.utc),
        max_instances=1,
        coalesce=True,
        id="scrape_tribune",
    )
    log.info("Scheduler started: every 10 hours. Ctrl+C to stop.")
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        log.info("Scheduler stopped")