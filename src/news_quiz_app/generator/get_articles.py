from last_quiz_gen_id import get_id
from config.db_config import _conn


def fetch_articles(after_id: int | None = None) -> list[dict]:
    with _conn() as conn:
        cursor = conn.cursor(dictionary=True)
        if after_id is None:
            after_id = get_id() or 0
        cursor.execute(
            """
            SELECT a.id,
                   a.url          AS source_url,
                   a.title,
                   a.content,
                   a.published_at AS publish_date,
                   c.slug         AS category
            FROM articles a
            JOIN categories c ON c.id = a.category_id
            WHERE a.id > %s
            ORDER BY a.id
            """,
            (after_id,),
        )
        return cursor.fetchall()

print(fetch_articles())