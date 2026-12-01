import hashlib
import os

import mysql.connector
from dotenv import load_dotenv

load_dotenv()


def get_connection():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", 3306)),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME"),
    )


def get_category_id(cur, slug: str) -> int:
    cur.execute("SELECT id FROM categories WHERE slug = %s", (slug,))
    row = cur.fetchone()
    if row is None:
        raise ValueError(f"Unknown category slug: {slug!r}")
    return row[0]


def save_facts(cur, fact_text: str, slug: str, source_url: str | None = None,
               created_at: str | None = None) -> int:
    """Fact save karta hai, duplicate ho to purani id wapas deta hai."""
    fact_text = fact_text.strip()
    content_hash = hashlib.sha256(fact_text.lower().encode("utf-8")).hexdigest()

    cur.execute("SELECT id FROM facts WHERE content_hash = %s", (content_hash,))
    row = cur.fetchone()
    if row:
        return row[0]

    cur.execute(
        "INSERT INTO facts (category_id, fact_text, source_url, content_hash, created_at) "
        "VALUES (%s, %s, %s, %s, COALESCE(%s, NOW()))",
        (get_category_id(cur, slug), fact_text, source_url, content_hash, created_at),
    )
    return cur.lastrowid


def save_quizzes(cur, fact_id: int, slug: str, question: str,
                 explanation: str | None = None, created_at: str | None = None) -> int:
    """Quiz save karta hai, same fact+question pehle se ho to purani id deta hai."""
    question = question.strip()

    cur.execute(
        "SELECT id FROM quizzes WHERE fact_id = %s AND question = %s",
        (fact_id, question),
    )
    row = cur.fetchone()
    if row:
        return row[0]

    cur.execute(
        "INSERT INTO quizzes (category_id, fact_id, question, explanation, status, created_at) "
        "VALUES (%s, %s, %s, %s, 'valid', COALESCE(%s, NOW()))",
        (get_category_id(cur, slug), fact_id, question, explanation, created_at),
    )
    return cur.lastrowid


def save_quiz_options(cur, quiz_id: int, options: dict[str, str], answer: str) -> None:
    """options = {"A": "...", "B": "...", "C": "...", "D": "..."}, answer = "D"."""
    if answer not in options:
        raise ValueError(f"Answer {answer!r} is not in options {list(options)}")

    cur.executemany(
        "INSERT INTO quiz_options (quiz_id, label, text, is_correct) "
        "VALUES (%s, %s, %s, %s) "
        "ON DUPLICATE KEY UPDATE text = VALUES(text), is_correct = VALUES(is_correct)",
        [(quiz_id, label, text, label == answer) for label, text in sorted(options.items())],
    )

    # generator ki category name -> categories.slug
CATEGORY_SLUGS = {
        "Political Affairs": "political",
        "Current Affairs": "current-affairs-pk",
        "International Affairs": "international",
    }

def store_quiz(quiz: dict) -> int:
        """Generator ka poora quiz dict DB mein save karta hai (ek transaction).
        Return: kitne fact+quiz pairs save hue."""
        slug = CATEGORY_SLUGS.get(quiz.get("category"))
        if slug is None:
            return 0

        conn = get_connection()
        cur = conn.cursor()
        saved = 0
        try:
            for item in quiz["QuizAndFact"]:
                key = next(k for k in item if k != "fact")  # q1, q2, ...
                q = item[key]
                fact_id = save_facts(
                    cur, item["fact"], slug, quiz.get("source_url"), quiz.get("date")
                )
                print("Saved Fact")
                quiz_id = save_quizzes(
                    cur, fact_id, slug, q["question"], created_at=quiz.get("date")
                )
                print("Saved Quiz")
                save_quiz_options(cur, quiz_id, q["Options"], q["Ans"])
                print('Saved Options')
                saved += 1
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()
        return saved