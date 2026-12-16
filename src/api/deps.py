from contextlib import contextmanager

from storage.save_quizzes import get_connection


@contextmanager
def db_session():
    conn = get_connection()
    cur = conn.cursor()
    try:
        yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()