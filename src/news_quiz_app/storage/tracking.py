"""Pipeline state in MySQL (tables: scripts/pipeline_tracking.sql).

A step's work list is: articles that finished the step before it, and are not yet
done/skipped here (failed ones are retried up to MAX_ATTEMPTS times).
"""
from __future__ import annotations

from news_quiz_app.config.db_config import _conn
from news_quiz_app.storage.save_quizzes import _parse_dt

MAX_ATTEMPTS = 3

# step -> step that must be 'done' first
REQUIRES = {"classify": None, "verify": "classify", "quiz": "verify", "embed": "verify"}


def known_urls(urls: list[str]) -> set[str]:
    if not urls:
        return set()
    marks = ",".join(["%s"] * len(urls))
    with _conn() as conn:
        cur = conn.cursor()
        cur.execute(f"SELECT url FROM pipeline_articles WHERE url IN ({marks})", urls)
        return {row[0] for row in cur.fetchall()}


def add_article(*, url: str, title: str, content: str, published_at=None) -> bool:
    """Returns False if the url is already stored."""
    with _conn() as conn:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO pipeline_articles (url, title, content, published_at) "
            "VALUES (%s, %s, %s, %s) ON DUPLICATE KEY UPDATE url = url",
            (url, title[:500], content, _parse_dt(published_at)),
        )
        return cur.rowcount == 1


def pending(stage: str) -> list[dict]:
    """Articles waiting for this step, oldest first."""
    sql = (
        "SELECT a.id, a.url AS source_url, a.title, a.content, a.published_at AS publish_date, "
        "a.category, a.confidence, a.final_category FROM pipeline_articles a "
    )
    params: list = []
    if REQUIRES[stage]:
        sql += (
            "JOIN article_stages p ON p.article_id = a.id AND p.stage = %s AND p.status = 'done' "
        )
        params.append(REQUIRES[stage])
    sql += (
        "LEFT JOIN article_stages s ON s.article_id = a.id AND s.stage = %s "
        "WHERE s.article_id IS NULL OR (s.status = 'failed' AND s.attempts < %s) "
        "ORDER BY a.id"
    )
    params += [stage, MAX_ATTEMPTS]
    with _conn() as conn:
        cur = conn.cursor(dictionary=True)
        cur.execute(sql, params)
        return cur.fetchall()


def mark(article_id: int, stage: str, status: str, note: str | None = None) -> None:
    with _conn() as conn:
        conn.cursor().execute(
            "INSERT INTO article_stages (article_id, stage, status, note) VALUES (%s, %s, %s, %s) "
            "ON DUPLICATE KEY UPDATE status = VALUES(status), note = VALUES(note), "
            "attempts = attempts + 1",
            (article_id, stage, status, note[:500] if note else None),
        )


def set_category(article_id: int, category: str, confidence: float) -> None:
    with _conn() as conn:
        conn.cursor().execute(
            "UPDATE pipeline_articles SET category = %s, confidence = %s WHERE id = %s",
            (category, confidence, article_id),
        )


def set_final_category(article_id: int, category: str) -> None:
    with _conn() as conn:
        conn.cursor().execute(
            "UPDATE pipeline_articles SET final_category = %s WHERE id = %s",
            (category, article_id),
        )


def count(stage: str) -> int:
    """Rows stored (stage='scrape') or articles finished in a step. Used for the run summary."""
    with _conn() as conn:
        cur = conn.cursor()
        if stage == "scrape":
            cur.execute("SELECT COUNT(*) FROM pipeline_articles")
        else:
            cur.execute(
                "SELECT COUNT(*) FROM article_stages WHERE stage = %s AND status = 'done'", (stage,)
            )
        return cur.fetchone()[0]
