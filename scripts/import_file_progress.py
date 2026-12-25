"""One-time import of the old Files/*.jsonl data and last_* cursors into MySQL.

Run AFTER scripts/pipeline_tracking.sql and BEFORE the first new pipeline run:
    python -m scripts.import_file_progress
    python -m scripts.import_file_progress --dir /path/to/Files

Old article ids are kept, so existing Chroma chunks still match. Safe to run again.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from news_quiz_app.config.db_config import _conn  # noqa: E402
from news_quiz_app.storage.save_quizzes import _parse_dt  # noqa: E402


def read_jsonl(path: Path) -> dict[int, dict]:
    if not path.exists():
        print(f"not found, skipped: {path.name}")
        return {}
    with path.open(encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    return {r["id"]: r for r in rows}


def read_cursor(path: Path) -> int:
    if not path.exists():
        return 0
    text = path.read_text().strip()
    try:
        data = json.loads(text)
        return int(data["id"] if isinstance(data, dict) else data)
    except (ValueError, KeyError):
        print(f"unreadable cursor, treated as 0: {path.name}")
        return 0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, default=ROOT / "src" / "news_quiz_app" / "Files")
    d = ap.parse_args().dir

    scraped = read_jsonl(d / "scrapped_articles.jsonl")
    classified = read_jsonl(d / "classified_articles.jsonl")
    verified = read_jsonl(d / "verified_articles.jsonl")
    articles = {**verified, **classified, **scraped}
    if not articles:
        sys.exit(f"No articles found in {d}. Nothing imported.")

    cursors = {
        "classify": read_cursor(d / "last_classified_id.json"),
        "verify": read_cursor(d / "last_verified_id.txt"),
        "quiz": read_cursor(d / "last_quiz_gen_id.json"),
        "embed": read_cursor(d / "last_embedded_id.txt"),
    }

    added = duplicates = 0
    with _conn() as conn:
        cur = conn.cursor(buffered=True)
        for aid in sorted(articles):
            a = articles[aid]
            url = a.get("source_url") or a.get("url")
            if not url:
                print(f"id={aid} has no url, skipped")
                continue
            cur.execute("SELECT id FROM pipeline_articles WHERE url = %s", (url,))
            row = cur.fetchone()
            if row and row[0] != aid:  # old dedup bug saved some urls twice: keep the first
                duplicates += 1
                continue
            if not row:
                cls, ver = classified.get(aid, {}), verified.get(aid, {})
                cur.execute(
                    "INSERT INTO pipeline_articles (id, url, title, content, published_at, "
                    "category, confidence, final_category) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                    (aid, url, a.get("title", "")[:500], a.get("content", ""),
                     _parse_dt(a.get("publish_date")), cls.get("category"),
                     cls.get("confidence"), ver.get("category")),
                )
                added += 1

            done = {
                "classify": aid in classified or aid <= cursors["classify"],
                "verify": aid in verified,
                "quiz": aid <= cursors["quiz"],
                "embed": aid <= cursors["embed"],
            }
            status = {stage: "done" for stage, ok in done.items() if ok}
            if "verify" not in status and aid <= cursors["verify"]:
                status["verify"] = "skipped"  # it was checked and rejected
            for stage, value in status.items():
                cur.execute(
                    "INSERT IGNORE INTO article_stages (article_id, stage, status, note) "
                    "VALUES (%s,%s,%s,'imported')",
                    (aid, stage, value),
                )

    print(f"Imported {added} articles ({duplicates} duplicate urls skipped). Cursors: {cursors}")


if __name__ == "__main__":
    main()
