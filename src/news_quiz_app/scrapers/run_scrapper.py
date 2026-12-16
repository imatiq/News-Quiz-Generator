import logging
import time
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.interval import IntervalTrigger

from news_quiz_app.scrapers.acrape_article import scrape_article
from news_quiz_app.scrapers.fetch_urls import get_urls
from news_quiz_app.storage import tracking

SOURCE_URL = "https://tribune.com.pk/latest"
MAX_AGE = timedelta(hours=10)

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("scraper")


def is_recent(published) -> bool:
    if not published:
        return False
    if published.tzinfo is None:
        published = published.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - published <= MAX_AGE


def run_scrape():
    log.info("Scrape started")
    try:
        links = get_urls(SOURCE_URL)
        seen = tracking.known_urls(links)
        new_links = [u for u in links if u not in seen]          # sirf naye URLs

        saved = 0
        for url in new_links:
            try:
                a = scrape_article(url)
                if a and is_recent(a["publish_date"]):
                    saved += tracking.add_article(
                        url=a["source_url"], title=a["title"], content=a["content"],
                        published_at=a["publish_date"],
                    )
            except Exception as e:                                # ek fail ho to baqi chalein
                log.warning("Failed %s -> %s", url, e)

        log.info("Links: %d | New: %d | Saved: %d", len(links), len(new_links), saved)
    except Exception:
        log.exception("Scrape run failed")                        # scheduler band na ho


if __name__ == "__main__":
    scheduler = BlockingScheduler(timezone="UTC")
    scheduler.add_job(
        run_scrape,
        trigger=IntervalTrigger(hours=10),
        next_run_time=datetime.now(timezone.utc),   # start hote hi pehla run
        max_instances=1,                            # overlap nahi hoga
        coalesce=True,                              # missed runs merge ho jayenge
        id="scrape_tribune",
    )
    log.info("Scheduler started: every 10 hours. Ctrl+C to stop.")
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        log.info("Scheduler stopped")