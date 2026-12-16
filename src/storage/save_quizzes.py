import hashlib
import os
from datetime import datetime, timezone

import mysql.connector
from dotenv import load_dotenv

load_dotenv()


# --------------------------------------------------------------------------- #
# connection
# --------------------------------------------------------------------------- #
def get_connection():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", 3306)),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME"),
    )


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _parse_dt(value):
    """Accept datetime or ISO string; return naive UTC datetime or None."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


# generator category name -> categories.slug (exact values in your DB)
CATEGORY_SLUGS = {
    "Political Affairs": "political",
    "Current Affairs": "current-affairs-pk",
    "International Affairs": "international",
}


def get_category_id(cur, slug: str) -> int:
    slug = CATEGORY_SLUGS.get(slug, slug)   # name -> slug
    cur.execute("SELECT id FROM categories WHERE slug = %s", (slug,))
    row = cur.fetchone()
    if row is None:
        raise ValueError(f"Unknown category slug: {slug!r}")
    return row[0]


# --------------------------------------------------------------------------- #
# articles
# --------------------------------------------------------------------------- #
def save_article(cur, *, url: str, title: str, content: str,
                 slug: str, published_at=None) -> int:
    """Insert article; if url or content_hash already exists, return its id."""
    if not url:
        raise ValueError("article url is required")

    published_at = _parse_dt(published_at)
    content_hash = _sha256(content or "")
    cat_id = get_category_id(cur, slug)

    cur.execute(
        "SELECT id FROM articles WHERE url = %s OR content_hash = %s",
        (url, content_hash),
    )
    row = cur.fetchone()
    if row:
        return row[0]

    cur.execute(
        """
        INSERT INTO articles
            (url, title, content, published_at, category_id, content_hash)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (url, title, content, published_at, cat_id, content_hash),
    )
    return cur.lastrowid


# --------------------------------------------------------------------------- #
# facts
# --------------------------------------------------------------------------- #
def save_facts(cur, *, article_id: int | None, fact_text: str, slug: str,
               created_at=None, source_url: str | None = None) -> int:
    """Insert fact; if content_hash already exists, return its id."""
    fact_text = fact_text.strip()
    content_hash = _sha256(fact_text.lower())

    cur.execute("SELECT id FROM facts WHERE content_hash = %s", (content_hash,))
    row = cur.fetchone()
    if row:
        return row[0]

    cur.execute(
        """
        INSERT INTO facts
            (article_id, category_id, fact_text, content_hash, created_at, source_url)
        VALUES (%s, %s, %s, %s, COALESCE(%s, NOW()), %s)
        """,
        (
            article_id,
            get_category_id(cur, slug),
            fact_text,
            content_hash,
            _parse_dt(created_at),
            source_url,
        ),
    )
    return cur.lastrowid


# --------------------------------------------------------------------------- #
# quizzes
# --------------------------------------------------------------------------- #
def save_quizzes(cur, *, fact_id: int, slug: str, question: str,
                 explanation=None, created_at=None,
                 status: str = "valid") -> int:
    """Insert quiz; if same fact+question exists, return its id."""
    if status not in ("valid", "skipped"):
        raise ValueError(f"Invalid status: {status!r}")
    question = question.strip()

    cur.execute(
        "SELECT id FROM quizzes WHERE fact_id <=> %s AND question = %s",
        (fact_id, question),
    )
    row = cur.fetchone()
    if row:
        return row[0]

    cur.execute(
        """
        INSERT INTO quizzes
            (fact_id, category_id, question, explanation, status, created_at)
        VALUES (%s, %s, %s, %s, %s, COALESCE(%s, NOW()))
        """,
        (
            fact_id,
            get_category_id(cur, slug),
            question,
            explanation,
            status,
            _parse_dt(created_at),
        ),
    )
    return cur.lastrowid


# --------------------------------------------------------------------------- #
# quiz options
# --------------------------------------------------------------------------- #
def save_quiz_options(cur, *, quiz_id: int, options: dict, answer: str) -> None:
    """options = {"A": "...", "B": "...", "C": "...", "D": "..."}, answer = "D".

    Handles the uq_one_correct unique constraint safely:
      1. clear any existing is_correct for this quiz
      2. upsert all options as is_correct = FALSE
      3. mark the chosen answer as is_correct = TRUE
    """
    if answer not in options:
        raise ValueError(f"Answer {answer!r} not in options {list(options)}")
    if len(options) != 4:
        raise ValueError(f"Expected 4 options, got {len(options)}")

    cur.execute(
        "UPDATE quiz_options SET is_correct = FALSE WHERE quiz_id = %s",
        (quiz_id,),
    )

    cur.executemany(
        """
        INSERT INTO quiz_options (quiz_id, label, text, is_correct)
        VALUES (%s, %s, %s, FALSE)
        ON DUPLICATE KEY UPDATE text = VALUES(text), is_correct = FALSE
        """,
        [(quiz_id, label, text) for label, text in sorted(options.items())],
    )

    cur.execute(
        "UPDATE quiz_options SET is_correct = TRUE "
        "WHERE quiz_id = %s AND label = %s",
        (quiz_id, answer),
    )


# --------------------------------------------------------------------------- #
# orchestration
# --------------------------------------------------------------------------- #
def store_quiz(quiz: dict) -> int:
    """Persist a full generator quiz dict in a single transaction.

    Expected shape:
      {
        "category": "International Affairs",
        "source_url": "https://...",
        "date": "2026-12-11 06:45:06+00:00",
        "title": "...",          # optional, used as article title
        "content": "...",        # optional, full article body
        "QuizAndFact": [
          {"fact": "...",
           "q1": {"question": "...", "Options": {...}, "Ans": "D",
                  "explanation": "..."}},
          ...
        ]
      }

    Returns the number of fact+quiz pairs saved.
    """
    slug = CATEGORY_SLUGS.get(quiz.get("category"))
    if slug is None:
        raise ValueError(f"Unknown category: {quiz.get('category')!r}")

    source_url = quiz.get("source_url")
    if not source_url:
        raise ValueError("quiz['source_url'] is required (facts.article_id is NOT NULL)")

    conn = None
    cur = None
    saved = 0

    try:
        conn = get_connection()
        cur = conn.cursor()

        article_id = save_article(
            cur,
            url=source_url,
            title=quiz.get("title") or quiz.get("category") or source_url,
            content=quiz.get("content") or quiz.get("fact") or "",
            slug=slug,
            published_at=quiz.get("date") or quiz.get("publish_date"),
        )

        for item in quiz["QuizAndFact"]:
            fact_text = item["fact"]
            q_key = next(k for k in item if k != "fact")
            q = item[q_key]

            fact_id = save_facts(
                cur,
                article_id=article_id,
                fact_text=fact_text,
                slug=slug,
                created_at=quiz.get("date") or quiz.get("publish_date"),
            )

            quiz_id = save_quizzes(
                cur,
                fact_id=fact_id,
                slug=slug,
                question=q["question"],
                explanation=q.get("explanation"),
                created_at=quiz.get("date") or quiz.get("publish_date"),
                status="valid",
            )

            save_quiz_options(
                cur,
                quiz_id=quiz_id,
                options=q["Options"],
                answer=q["Ans"],
            )
            saved += 1

        conn.commit()
    except Exception:
        if conn is not None:
            conn.rollback()
        raise
    finally:
        if cur is not None:
            cur.close()
        if conn is not None:
            conn.close()

    return saved


# --------------------------------------------------------------------------- #
# quick self-test
# --------------------------------------------------------------------------- #
if __name__ == "__main__":
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, name, slug FROM categories ORDER BY id")
    print("categories:")
    for row in cur.fetchall():
        print(" ", row)
    for name, slug in CATEGORY_SLUGS.items():
        try:
            cid = get_category_id(cur, slug)
            print(f"  map: {name!r} -> {slug!r} -> id={cid}")
        except ValueError as e:
            print(f"  map: {name!r} -> {slug!r} -> ERROR: {e}")
    q={"article_id": 10, "category": "Political Affairs", "title": "Political nemeses to meet for democratic reset", "source_url": "https://tribune.com.pk/story/2645007/political-nemeses-to-meet-for-democratic-reset", "date": "2026-12-11 04:50:03", "QuizAndFact": [{"fact": "Pakistan Tehreek-e-Insaf Secretary General Salman Akram Raja stated that 83 per cent of Pakistanis were dissatisfied with the prevailing situation in the country.", "q1": {"question": "According to Pakistan Tehreek-e-Insaf Secretary General Salman Akram Raja, what percentage of Pakistanis were dissatisfied with the prevailing situation?", "Options": {"A": "65 per cent", "B": "90 per cent", "C": "73 per cent", "D": "83 per cent"}, "Ans": "D"}}, {"fact": "Pakistan Tehreek-e-Insaf Secretary General Salman Akram Raja stated on Thursday that the party would hold an important meeting with the Pakistan Peoples Party on Monday.", "q2": {"question": "On which day of the week did Pakistan Tehreek-e-Insaf announce it would hold an important meeting with the Pakistan Peoples Party?", "Options": {"A": "Saturday", "B": "Tuesday", "C": "Thursday", "D": "Monday"}, "Ans": "C"}}]}
    store_quiz(q)
    cur.close()
    conn.close()