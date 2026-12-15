"""Where did quiz generation stop? Two sources, the larger one wins:

1. the database : highest article id that already has facts (work that is saved)
2. a small file : highest article id we already PROCESSED, including articles that produced no
                  quiz (skipped / no valid MCQ). Without it those articles would be sent to Gemini
                  again on every run.
"""
from __future__ import annotations

from config.db_config import _conn
from news_quiz_app.utils import last_gen_id, save_new_gen_id


def get_id() -> int:
    """Last processed article id (0 = start from the beginning)."""
    with _conn() as conn:
        cur = conn.cursor()
        cur.execute("SELECT MAX(article_id) FROM facts")
        in_db = cur.fetchone()[0] or 0
        cur.execute("SELECT MAX(id) FROM articles")
        newest = cur.fetchone()[0] or 0

    in_file = last_gen_id()
    if in_file > newest:  # stale file (tables were reset): ignore it
        in_file = 0
    return max(in_db, in_file)


def save_id(article_id: int) -> None:
    """Remember that this article (and every older one) has been processed."""
    save_new_gen_id(article_id)
