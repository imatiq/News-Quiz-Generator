"""
News Quiz pipeline: every step runs on its own and a failure never stops the next step.

    1. scrape    -> Files/scrapped_articles.jsonl
    2. classify  -> Files/classified_articles.jsonl
    3. verify    -> Files/verified_articles.jsonl
    4. quiz      -> MySQL (facts, quizzes, quiz_options) from the articles the verify step saved
    5. embed     -> Chroma (CHROMA_PATH)
    (APIs are added later)

Each step keeps its own progress file (last_*_id), so a step that failed or ran out of quota
simply continues from the same place on the next run. Nothing is lost and nothing is repeated.

Run from the project root OR from src (both work):
    python -m news_quiz_app.main                          # run all steps once
    python -m news_quiz_app.main --only classify verify   # run only these steps
    python -m news_quiz_app.main --skip scrape            # run all except these
    python -m news_quiz_app.main --no-save-db             # quiz step dry run: nothing is saved to MySQL
    python -m news_quiz_app.main --schedule               # every step on its OWN timer, forever
    python -m news_quiz_app.main --schedule --every scrape=30 quiz=120   # change some intervals (minutes)
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import time
import traceback
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

# ---------------------------------------------------------------- paths
PKG_DIR = Path(__file__).resolve().parent            # src/news_quiz_app
SRC_DIR = PKG_DIR.parent                             # src
ROOT_DIR = SRC_DIR.parent                            # project root
FILES = PKG_DIR / "Files"

for _p in (SRC_DIR, ROOT_DIR):                       # so `news_quiz_app` and `config` import everywhere
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT_DIR / ".env")

log = logging.getLogger("pipeline")

DEFAULT_CHROMA = PKG_DIR / "embeddings" / "data" / "chroma"


# ---------------------------------------------------------------- helpers
def count_lines(path: Path) -> int:
    try:
        with path.open(encoding="utf-8") as f:
            return sum(1 for line in f if line.strip())
    except FileNotFoundError:
        return 0


# ---------------------------------------------------------------- the 5 steps
# Imports live INSIDE each function: a broken import in one module cannot stop the others.
def step_scrape(opts) -> None:
    from news_quiz_app.scrapers.run_scrapper import run_scrape

    run_scrape()  # logs its own errors; appends to Files/scrapped_articles.jsonl


def step_classify(opts) -> None:
    from news_quiz_app.classifier.run_classifier import run_classifier

    run_classifier()


def step_verify(opts) -> None:
    from news_quiz_app.classifier.verify_categories import last_verified_id, run_verifier

    run_verifier(last_id=last_verified_id())


def step_quiz(opts) -> int:
    from news_quiz_app.generator.generate_quizzes import run_generator

    return len(run_generator(save_db=not opts.no_save_db))  # articles that got quizzes


def step_embed(opts) -> int:
    # embedd_articles.py uses sibling imports (`from chunker import ...`), so its folder must be on sys.path
    emb_dir = str(PKG_DIR / "embeddings")
    if emb_dir not in sys.path:
        sys.path.insert(0, emb_dir)
    from news_quiz_app.embeddings import embedd_articles as ea
    from news_quiz_app.embeddings.vector_store import VectorStore

    # Pass the store explicitly: VectorStore() without a path imports config.db_config (opens MySQL)
    store = VectorStore(path=os.getenv("CHROMA_PATH") or str(DEFAULT_CHROMA))
    return ea.run_embedder(last_id=ea.last_embedded_id(), store=store)


@dataclass
class Step:
    name: str
    run: Callable
    needs: Path | None = None       # input file; missing -> step is skipped (not failed)
    output: Path | None = None      # jsonl file whose growth is reported as "new items"


STEPS: list[Step] = [
    Step("scrape", step_scrape, needs=None, output=FILES / "scrapped_articles.jsonl"),
    Step("classify", step_classify, needs=FILES / "scrapped_articles.jsonl", output=FILES / "classified_articles.jsonl"),
    Step("verify", step_verify, needs=FILES / "classified_articles.jsonl", output=FILES / "verified_articles.jsonl"),
    Step("quiz", step_quiz, needs=None, output=None),     # reads MySQL, returns the number of articles
    Step("embed", step_embed, needs=FILES / "verified_articles.jsonl", output=None),
]


# ---------------------------------------------------------------- schedule
# name -> (run every N minutes, first run N minutes after start)
# The small offsets let a step find the data its previous step just produced.
DEFAULT_SCHEDULE: dict[str, tuple[float, float]] = {
    "scrape":   (60, 0),
    "classify": (60, 3),
    "verify":   (60, 6),
    "quiz":     (60, 9),
    "embed":    (60, 12),
}


# ---------------------------------------------------------------- runner
@dataclass
class Result:
    name: str
    status: str                     # OK | FAILED | SKIPPED
    seconds: float = 0.0
    new_items: int | None = None
    note: str = ""


def run_step(step: Step, opts) -> Result:
    if step.needs is not None and not step.needs.exists():
        return Result(step.name, "SKIPPED", note=f"input missing: {step.needs.name}")

    before = count_lines(step.output) if step.output else 0
    t0 = time.time()
    try:
        ret = step.run(opts)
    except KeyboardInterrupt:
        raise                                        # Ctrl+C stops everything on purpose
    except BaseException as e:                       # includes SystemExit: one step must never kill the rest
        log.error("[%s] FAILED: %s: %s\n%s", step.name, type(e).__name__, e, traceback.format_exc())
        return Result(step.name, "FAILED", time.time() - t0, note=f"{type(e).__name__}: {e}"[:120])

    new = (count_lines(step.output) - before) if step.output else (ret if isinstance(ret, int) else None)
    return Result(step.name, "OK", time.time() - t0, new_items=new)


def print_summary(results: list[Result]) -> None:
    print("\n" + "=" * 78)
    print(f"{'STEP':<10}{'STATUS':<10}{'TIME':>8}{'NEW':>7}   NOTE")
    print("-" * 78)
    for r in results:
        new = "-" if r.new_items is None else str(r.new_items)
        print(f"{r.name:<10}{r.status:<10}{r.seconds:>7.0f}s{new:>7}   {r.note}")
    print("=" * 78 + "\n")


def run_pipeline(opts) -> list[Result]:
    selected = [s for s in STEPS
                if (not opts.only or s.name in opts.only) and s.name not in (opts.skip or [])]
    old_cwd = os.getcwd()
    # Scraper / verifier / embedder use paths like "../Files/..."; this makes them all point to src/news_quiz_app/Files
    os.chdir(PKG_DIR / "scrapers")
    results: list[Result] = []
    try:
        for step in selected:
            log.info("=== %s: start ===", step.name)
            res = run_step(step, opts)
            log.info("=== %s: %s ===", step.name, res.status)
            results.append(res)                      # next step runs whatever happened here
    finally:
        os.chdir(old_cwd)
    print_summary(results)
    return results


# ---------------------------------------------------------------- scheduler
def parse_every(pairs: list[str] | None) -> dict[str, float]:
    out: dict[str, float] = {}
    for item in pairs or []:
        name, _, minutes = item.partition("=")
        if name not in DEFAULT_SCHEDULE or not minutes:
            raise SystemExit(f"--every expects name=minutes with name in {list(DEFAULT_SCHEDULE)}; got {item!r}")
        out[name] = float(minutes)
    return out


def _job(step: Step, opts) -> None:
    """One scheduled run of ONE step. Never raises, so the scheduler (and other jobs) keep going."""
    try:
        res = run_step(step, opts)
        log.info("[%s] %s in %.0fs | new=%s %s", step.name, res.status, res.seconds,
                 "-" if res.new_items is None else res.new_items, res.note)
    except Exception:
        log.exception("[%s] scheduler job crashed (it will run again on schedule)", step.name)


def run_scheduler(opts) -> None:
    from apscheduler.schedulers.blocking import BlockingScheduler
    from apscheduler.triggers.interval import IntervalTrigger

    overrides = parse_every(opts.every)
    selected = [s for s in STEPS
                if (not opts.only or s.name in opts.only) and s.name not in (opts.skip or [])]
    os.chdir(PKG_DIR / "scrapers")        # "../Files/..." must point to src/news_quiz_app/Files (never restored)

    scheduler = BlockingScheduler(timezone="UTC")
    now = datetime.now(timezone.utc)
    for step in selected:
        every, delay = DEFAULT_SCHEDULE[step.name]
        every = overrides.get(step.name, every)
        scheduler.add_job(
            _job, args=[step, opts],
            trigger=IntervalTrigger(seconds=max(1, int(every * 60))),
            next_run_time=now + timedelta(minutes=delay),
            id=step.name, name=step.name,
            max_instances=1,              # a step never overlaps with itself
            coalesce=True,                # missed runs merge into one
            misfire_grace_time=None,
        )
        log.info("scheduled %-8s every %g min, first run in %g min", step.name, every, delay)
    log.info("Scheduler started. Ctrl+C to stop.")
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        log.info("Scheduler stopped")


# ---------------------------------------------------------------- cli
def parse_args(argv=None) -> argparse.Namespace:
    names = [s.name for s in STEPS]
    p = argparse.ArgumentParser(description="News Quiz pipeline")
    p.add_argument("--only", nargs="+", choices=names, help="run only these steps")
    p.add_argument("--skip", nargs="+", choices=names, help="do not run these steps")
    p.add_argument("--save-db", action="store_true", help="(default now, kept for old commands)")
    p.add_argument("--no-save-db", action="store_true", help="quiz step dry run: do not write to MySQL")
    p.add_argument("--schedule", action="store_true", help="run every step on its own timer (forever)")
    p.add_argument("--every", nargs="+", metavar="STEP=MIN", help="with --schedule: override intervals, e.g. scrape=30 quiz=120")
    return p.parse_args(argv)


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    opts = parse_args(argv)
    try:
        if opts.schedule:
            run_scheduler(opts)
            return 0
        results = run_pipeline(opts)
        return 1 if any(r.status == "FAILED" for r in results) else 0
    except KeyboardInterrupt:
        log.info("Stopped by user")
        return 130


if __name__ == "__main__":
    sys.exit(main())