"""Save articles, facts, quizzes and options to MySQL.

store_quiz(record) is what the generator calls: it saves ONE article's facts + quizzes + options in
a single transaction (all or nothing) and returns how many fact+quiz pairs were saved.
Every function takes a cursor, so you decide the transaction.
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone

from config.db_config import MYSQL
from news_quiz_app.models import category_slug

QUIZ_STATUSES = ("draft", "published", "rejected")
OPTION_LABELS = ("A", "B", "C", "D")


# --------------------------------------------------------------------------- #
# connection + helpers
# --------------------------------------------------------------------------- #
def get_connection():
    """Open a new MySQL connection (caller closes it). Settings come from .env via config.db_config."""
    return MYSQL()


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _fact_hash(fact_text: str) -> str:
    """Same fact -> same hash, ignoring case and extra spaces."""
    return _sha256(re.sub(r"\s+", " ", fact_text).strip().lower())


def _parse_dt(value):
    """datetime or ISO string -> naive UTC datetime, or None."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        try:
            dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def get_category_id(cur, slug: str) -> int:
    """Accepts a slug OR any category name ('Political Affairs' -> 'political')."""
    slug = category_slug(slug)
    cur.execute("SELECT id FROM categories WHERE slug = %s", (slug,))
    row = cur.fetchone()
    if row is None:
        raise ValueError(f"Category slug {slug!r} is missing from the categories table (run seed.sql)")
    return row[0]


def validate_options(options: dict, answer: str) -> None:
    """Raise ValueError unless exactly A-D with text and a valid answer. Call BEFORE any insert."""
    if not isinstance(options, dict) or sorted(options) != list(OPTION_LABELS):
        raise ValueError(f"Options must be exactly {list(OPTION_LABELS)}, got {list(options or [])}")
    if any(not str(text).strip() for text in options.values()):
        raise ValueError("An option text is empty")
    if answer not in options:
        raise ValueError(f"Answer {answer!r} not in options {list(options)}")


# --------------------------------------------------------------------------- #
# articles
# --------------------------------------------------------------------------- #
def save_article(cur, *, url: str, title: str, content: str, slug: str, published_at=None) -> int:
    """Insert an article; if its url or content already exists, return the existing id."""
    url, title, content = (url or "").strip(), (title or "").strip(), (content or "").strip()
    if not url or not title or not content:
        raise ValueError("An article needs url, title and content")

    content_hash = _sha256(content)
    cur.execute("SELECT id FROM articles WHERE url = %s OR content_hash = %s LIMIT 1", (url, content_hash))
    row = cur.fetchone()
    if row:
        return row[0]

    cur.execute(
        "INSERT INTO articles (url, title, content, published_at, category_id, content_hash) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        (url, title[:500], content, _parse_dt(published_at), get_category_id(cur, slug), content_hash),
    )
    return cur.lastrowid


# --------------------------------------------------------------------------- #
# facts
# --------------------------------------------------------------------------- #
def save_facts(cur, *, article_id: int, fact_text: str, slug: str, created_at=None) -> int:
    """Insert a fact; if the same fact already exists, return its id."""
    fact_text = (fact_text or "").strip()
    if not fact_text:
        raise ValueError("Empty fact")
    content_hash = _fact_hash(fact_text)

    cur.execute("SELECT id FROM facts WHERE content_hash = %s", (content_hash,))
    row = cur.fetchone()
    if row:
        return row[0]

    cur.execute(
        "INSERT INTO facts (article_id, category_id, fact_text, content_hash, created_at) "
        "VALUES (%s, %s, %s, %s, COALESCE(%s, NOW()))",
        (article_id, get_category_id(cur, slug), fact_text, content_hash, _parse_dt(created_at)),
    )
    return cur.lastrowid


# --------------------------------------------------------------------------- #
# quizzes
# --------------------------------------------------------------------------- #
def save_quizzes(cur, *, fact_id: int, slug: str, question: str, explanation=None,
                 created_at=None, status: str = "draft") -> int:
    """Insert a quiz; if the same fact + question exists, return its id."""
    if status not in QUIZ_STATUSES:
        raise ValueError(f"Invalid status: {status!r}")
    question = (question or "").strip()
    if not question:
        raise ValueError("Empty question")

    cur.execute("SELECT id FROM quizzes WHERE fact_id = %s AND question = %s", (fact_id, question))
    row = cur.fetchone()
    if row:
        return row[0]

    cur.execute(
        "INSERT INTO quizzes (fact_id, category_id, question, explanation, status, created_at) "
        "VALUES (%s, %s, %s, %s, %s, COALESCE(%s, NOW()))",
        (fact_id, get_category_id(cur, slug), question, explanation, status, _parse_dt(created_at)),
    )
    return cur.lastrowid


# --------------------------------------------------------------------------- #
# quiz options
# --------------------------------------------------------------------------- #
def save_quiz_options(cur, *, quiz_id: int, options: dict, answer: str) -> None:
    """options = {"A": "...", "B": "...", "C": "...", "D": "..."}, answer = "D".

    Safe to repeat. The unique key uq_one_correct allows only one correct option per quiz, so:
    1) clear is_correct, 2) upsert the four texts, 3) mark the chosen answer.
    """
    validate_options(options, answer)

    cur.execute("UPDATE quiz_options SET is_correct = FALSE WHERE quiz_id = %s", (quiz_id,))
    cur.executemany(
        "INSERT INTO quiz_options (quiz_id, label, text, is_correct) VALUES (%s, %s, %s, FALSE) "
        "ON DUPLICATE KEY UPDATE text = VALUES(text), is_correct = FALSE",
        [(quiz_id, label, str(text).strip()[:500]) for label, text in sorted(options.items())],
    )
    cur.execute("UPDATE quiz_options SET is_correct = TRUE WHERE quiz_id = %s AND label = %s", (quiz_id, answer))


# --------------------------------------------------------------------------- #
# orchestration
# --------------------------------------------------------------------------- #
def store_quiz(quiz: dict, *, status: str = "draft") -> int:
    """Save one generator record in a single transaction. Returns fact+quiz pairs saved.

    quiz = {"article_id" (or "id"): 10,            # the article is already in the DB
            "category": "political" | "Political Affairs" | ...,
            "source_url": "...", "title": "...", "date": "...",   # only used if the article is new
            "content": "...",                                    # only needed if the article is new
            "QuizAndFact": [{"fact": "...", "q1": {"question", "Options": {A-D}, "Ans", "explanation"?}}]}

    Items with a bad shape (missing answer, not 4 options, empty text) are skipped, so one bad MCQ
    never blocks the article. ValueError is raised only for problems with the record itself
    (unknown category, article not found); database errors roll everything back and propagate.
    """
    slug = category_slug(quiz.get("category"))
    when = quiz.get("date") or quiz.get("publish_date")

    items = []
    for item in quiz.get("QuizAndFact") or []:
        try:
            q = item[next(k for k in item if k != "fact")]
            validate_options(q["Options"], q["Ans"])
            if not str(item["fact"]).strip() or not str(q["question"]).strip():
                raise ValueError("empty fact or question")
        except (StopIteration, KeyError, TypeError, ValueError, AttributeError):
            continue
        items.append((item["fact"], q))
    if not items:
        return 0

    conn = get_connection()
    cur = conn.cursor()
    try:
        article_id = quiz.get("article_id") or quiz.get("id")
        if article_id:
            cur.execute("SELECT id FROM articles WHERE id = %s", (article_id,))
            if cur.fetchone() is None:
                raise ValueError(f"Article {article_id} not found in the articles table")
        else:
            article_id = save_article(
                cur, url=quiz.get("source_url"), title=quiz.get("title"),
                content=quiz.get("content"), slug=slug, published_at=when,
            )

        for fact_text, q in items:
            fact_id = save_facts(cur, article_id=article_id, fact_text=fact_text, slug=slug, created_at=when)
            quiz_id = save_quizzes(
                cur, fact_id=fact_id, slug=slug, question=q["question"],
                explanation=q.get("explanation"), created_at=when, status=status,
            )
            save_quiz_options(cur, quiz_id=quiz_id, options=q["Options"], answer=q["Ans"])
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
    return len(items)


if __name__ == "__main__":  # read-only check: python -m news_quiz_app.storage.save_quizzes
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, name, slug FROM categories ORDER BY id")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    print("categories:", *rows, sep="\n  ")
    for display in ("Political Affairs", "Current Affairs", "International Affairs"):
        slug = category_slug(display)
        print(f"  {display!r} -> {slug!r}", "OK" if any(r[2] == slug for r in rows) else "MISSING in DB")
