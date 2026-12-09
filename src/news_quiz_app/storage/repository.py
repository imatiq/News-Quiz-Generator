"""MySQL access. Table/column names for Category, Facts, Quizzes, QuizOptions are ASSUMED;
adjust the SQL strings to match your schema."""
from __future__ import annotations

import hashlib
import re
from contextlib import contextmanager

import mysql.connector

from news_quiz_app import config
from news_quiz_app.models import Article, QuizBundle


def _h(text: str) -> str:
    return hashlib.sha1(re.sub(r"\s+", " ", text).strip().lower().encode()).hexdigest()


class Repository:
    @contextmanager
    def _conn(self):
        conn = mysql.connector.connect(**config.MYSQL)
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def upsert_article(self, a: Article) -> tuple[int, str]:
        with self._conn() as conn:
            cur = conn.cursor()
            cur.execute("SELECT id, status FROM articles WHERE url=%s", (a.url,))
            row = cur.fetchone()
            if row:
                return row[0], row[1]
            cur.execute(
                "INSERT INTO articles (url,title,source,published_at) VALUES (%s,%s,%s,%s)",
                (a.url, a.title, a.source, a.published_at),
            )
            return cur.lastrowid, "listed"

    def get_article(self, article_id: int) -> Article:
        with self._conn() as conn:
            cur = conn.cursor(dictionary=True)
            cur.execute(
                "SELECT id,title,url,source,published_at,content,category FROM articles WHERE id=%s",
                (article_id,),
            )
            r = cur.fetchone()
        return Article(**{**r, "content": r["content"] or ""})

    def set_category(self, article_id: int, category: str, status: str) -> None:
        self._update("UPDATE articles SET category=%s, status=%s WHERE id=%s", (category, status, article_id))

    def save_content(self, article_id: int, content: str) -> None:
        digest = hashlib.sha256(content.encode()).hexdigest()
        self._update("UPDATE articles SET content=%s, content_hash=%s WHERE id=%s", (content, digest, article_id))

    def set_status(self, article_id: int, status: str) -> None:
        self._update("UPDATE articles SET status=%s WHERE id=%s", (status, article_id))

    def _update(self, sql: str, params: tuple) -> None:
        with self._conn() as conn:
            conn.cursor().execute(sql, params)

    def save_bundle(self, article_id: int, category: str, bundle: QuizBundle) -> tuple[int, int]:
        """One transaction: all facts+quizzes for the article, or nothing. Returns (facts, quizzes) saved."""
        n_facts = n_quizzes = 0
        with self._conn() as conn:
            cur = conn.cursor()
            cur.execute("SELECT category_id FROM Category WHERE name=%s", (category,))
            row = cur.fetchone()
            category_id = row[0] if row else None

            for fact in bundle.facts:
                cur.execute(
                    "INSERT IGNORE INTO Facts (article_id, category_id, fact_text, fact_hash) VALUES (%s,%s,%s,%s)",
                    (article_id, category_id, fact, _h(fact)),
                )
                n_facts += cur.rowcount

            for q in bundle.mcqs:
                cur.execute(
                    "INSERT IGNORE INTO Quizzes (article_id, category_id, question, explanation, question_hash) "
                    "VALUES (%s,%s,%s,%s,%s)",
                    (article_id, category_id, q.question, q.explanation, _h(q.question)),
                )
                if cur.rowcount == 0:  # already stored on an earlier run
                    continue
                quiz_id = cur.lastrowid
                cur.executemany(
                    "INSERT INTO QuizOptions (quiz_id, option_text, is_correct) VALUES (%s,%s,%s)",
                    [(quiz_id, opt, int(i == q.correct_index)) for i, opt in enumerate(q.options)],
                )
                n_quizzes += 1
        return n_facts, n_quizzes
