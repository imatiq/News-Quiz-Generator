"""Insert one verified article into MySQL (called by the verify step)."""
from __future__ import annotations

from news_quiz_app.storage.save_quizzes import _sha256, get_connection, save_article


def insert_article_in_db(article: dict) -> tuple[int, str]:
    """article needs content, title, source_url, category ('Political Affairs' or a slug) and
    publish_date. Returns (article_id, message). An article already saved (same url or content)
    returns its existing id instead of failing."""
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT id FROM articles WHERE url = %s OR content_hash = %s LIMIT 1",
            (article["source_url"].strip(), _sha256(article["content"].strip())),
        )
        created = cur.fetchone() is None
        article_id = save_article(
            cur,
            url=article["source_url"],
            title=article["title"],
            content=article["content"],
            slug=article["category"],
            published_at=article.get("publish_date") or article.get("published_date"),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
    return article_id, f"{'listed' if created else 'already saved'}: {article['title']}"
