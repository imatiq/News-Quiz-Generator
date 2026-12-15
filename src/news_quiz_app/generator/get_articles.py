"""Read the articles that still need quizzes from MySQL."""
from __future__ import annotations

from config.db_config import _conn
from news_quiz_app.generator.last_quiz_gen_id import get_id


def fetch_articles(after_id: int | None = None, limit: int | None = None) -> list[dict]:
    """Articles with id > after_id (default: the saved progress), oldest first, only in categories
    that are quiz_eligible. Each dict: id, source_url, title, content, publish_date, category (slug)."""
    if after_id is None:
        after_id = get_id()

    sql = """
        SELECT a.id,
               a.url          AS source_url,
               a.title,
               a.content,
               a.published_at AS publish_date,
               c.slug         AS category
        FROM articles a
        JOIN categories c ON c.id = a.category_id
        WHERE a.id > %s AND c.quiz_eligible = 1
        ORDER BY a.id
    """
    params: list = [after_id]
    if limit:
        sql += " LIMIT %s"
        params.append(int(limit))

    with _conn() as conn:
        cur = conn.cursor(dictionary=True)
        cur.execute(sql, params)
        return cur.fetchall()
