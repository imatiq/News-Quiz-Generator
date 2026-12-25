import logging
from datetime import datetime, timedelta, timezone

import newspaper
import requests
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.interval import IntervalTrigger
from bs4 import BeautifulSoup

from news_quiz_app.storage import tracking

SOURCE_URL = "https://tribune.com.pk/today-paper"
SECTIONS = ["pakistan", "business", "world"]
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)"}
MAX_AGE = timedelta(hours=24)
PKT = timezone(timedelta(hours=5))

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("scraper")


def fetch(url):
    resp = requests.get(url, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    return resp.text


def get_urls(site_url):
    html = fetch(site_url)
    soup = BeautifulSoup(html, "html.parser")
    links = []
    for s in SECTIONS:
        found = soup.select(
            f'.sport-section1:has(li.showhide_{s}) .today-paper-col-left a[href*="/story/"], '
            f'li.showhide_{s} a[href*="/story/"]'
        )
        log.info("%s: %d anchors", s, len(found))
        links += [a["href"] for a in found]
    if not links:
        log.warning("HTML length: %d | showhide_ present: %s", len(html), "showhide_" in html)
    return list(dict.fromkeys(links))


def scrape_article(url):
    article = newspaper.Article(url)
    article.download(input_html=fetch(url))
    article.parse()
    if not (article.title and article.publish_date and article.text):
        return None
    return {"title": article.title, "publish_date": article.publish_date,
            "content": article.text, "source_url": url}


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
        trigger=IntervalTrigger(hours=10),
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