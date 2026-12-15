from contextlib import contextmanager
from config.db_config import MYSQL

@contextmanager
def _conn():
    conn = MYSQL()          # already an open connection
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def get_id():
    with _conn() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT MAX(article_id) FROM facts")
        row = cursor.fetchone()
        return row[0] if row and row[0] is not None else None




