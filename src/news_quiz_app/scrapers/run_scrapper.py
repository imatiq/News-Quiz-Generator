# import json
# from pathlib import Path
# from datetime import datetime, timedelta, timezone
#
# from news_quiz_app.scrapers.acrape_article import scrape_article
# from news_quiz_app.scrapers.fetch_urls import get_urls
#
# OUT_FILE = Path("Files/scrapped_articles.jsonl")
#
#
# def save_jsonl(items, path=OUT_FILE):
#     path.parent.mkdir(parents=True, exist_ok=True)   # folder na ho to bana de
#     with path.open("w", encoding="utf-8") as f:
#         for item in items:
#             f.write(json.dumps(item, ensure_ascii=False, default=str) + "\n")
#     print(f"Saved {len(items)} articles -> {path}")
#
#
# links = get_urls("https://tribune.com.pk/latest")
#
# articles = [a for a in (scrape_article(url) for url in links) if a]   # 1) scrape (failed/None skip)
#
# now = datetime.now(timezone.utc)
# recent = [a for a in articles                                         # 2) filter
#           if a["publish_date"] and now - a["publish_date"] <= timedelta(hours=6)]
#
# save_jsonl(articles)                                                  # 3) save
# print(*recent, sep="\n\n")






import json
import logging
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.interval import IntervalTrigger

from news_quiz_app.scrapers.acrape_article import scrape_article
from news_quiz_app.scrapers.fetch_urls import get_urls

OUT_FILE = Path("../Files/scrapped_articles.jsonl")
SOURCE_URL = "https://tribune.com.pk/latest"

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("scraper")


def load_seen_urls(path=OUT_FILE):
    """Pehle se saved articles ke URLs (duplicates rokne ke liye)."""
    if not path.exists():
        return set()
    with path.open(encoding="utf-8") as f:
        return {json.loads(line).get("url") for line in f if line.strip()}


def append_jsonl(items, path=OUT_FILE):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        for item in items:
            f.write(json.dumps(item, ensure_ascii=False, default=str) + "\n")


FILE = Path("../Files/last_scraped_id.json")
def last_scraped_id():
    if not FILE.exists():                      # pehli run: file nahi hoti
        return 0
    try:
        with FILE.open(encoding="utf-8") as f:
            return json.load(f)["id"]
    except (json.JSONDecodeError, KeyError):   # file khali/kharab ho to
        return 0

def save_new_id(id: int) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    with FILE.open("w", encoding="utf-8") as f:
        json.dump({"id": id}, f)



def run_scrape():
    log.info("Scrape started")
    try:
        links = get_urls(SOURCE_URL)
        seen = load_seen_urls()
        new_links = [u for u in links if u not in seen]          # sirf naye URLs


        # =======================================Need Improvement====================================================
        articles = []
        for url in new_links:
            try:
                new_id,a = scrape_article(url,last_scraped_id())
                if a:
                    save_new_id(new_id)
                    articles.append(a)
            except Exception as e:                                # ek fail ho to baqi chalein
                log.warning("Failed %s -> %s", url, e)

        now = datetime.now(timezone.utc)
        recent = [a for a in articles if a.get("publish_date") and now - a["publish_date"] <= timedelta(hours=10)]
        log.info(recent)
        # =============================================================================================

        append_jsonl(recent)
        log.info("Links: %d | New: %d | Saved: %d | Last 6h: %d",
                 len(links), len(recent), len(recent), len(recent))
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