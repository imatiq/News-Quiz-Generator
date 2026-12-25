"""Read endpoints shaped for the static UI, plus the news assistant."""
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from api.auth import current_user
from api.controllers.progress import attempt_summary, user_progress
from api.controllers.quizz_attempts import attempt_quiz
from api.crud import fetch_all
from api.deps import db_session
from api.schemas import Answer

router = APIRouter(prefix="/api/ui", tags=["ui"])

LABELS = {"political": "Political", "current-affairs-pk": "Current Affairs",
          "international": "International"}

QUESTION_SQL = (
    "SELECT q.id, q.question, c.slug, a.published_at FROM quizzes q "
    "JOIN categories c ON c.id = q.category_id "
    "LEFT JOIN facts f ON f.id = q.fact_id "
    "LEFT JOIN articles a ON a.id = f.article_id WHERE q.status = 'valid'"
)


def _day(value) -> str:
    return value.strftime("%Y-%m-%d") if value else ""


def _questions(cur, where="", params=(), limit=6) -> list[dict]:
    rows = fetch_all(cur, f"{QUESTION_SQL}{where} ORDER BY q.id DESC LIMIT %s", [*params, limit])
    result = []
    for row in rows:
        options = fetch_all(cur, "SELECT id, text, is_correct FROM quiz_options "
                                 "WHERE quiz_id = %s ORDER BY label", (row["id"],))
        if options:
            result.append({
                "quiz_id": row["id"], "option_ids": [o["id"] for o in options],
                "q": row["question"], "desk": LABELS.get(row["slug"], row["slug"]),
                "date": _day(row["published_at"]),
                "options": [o["text"] for o in options],
                "answer": next((i for i, o in enumerate(options) if o["is_correct"]), -1),
            })
    return result


@router.get("/questions")
def questions(limit: int = Query(6, ge=1, le=50)):
    with db_session() as cur:
        return _questions(cur, limit=limit)


@router.get("/articles")
def articles(limit: int = Query(6, ge=1, le=50)):
    with db_session() as cur:
        rows = fetch_all(
            cur, "SELECT a.id, a.title, a.content, a.published_at, c.slug FROM articles a "
                 "JOIN categories c ON c.id = a.category_id "
                 "ORDER BY a.published_at DESC, a.id DESC LIMIT %s", (limit,))
        result = []
        for row in rows:
            paragraphs = [p.strip() for p in row["content"].split("\n") if p.strip()]
            sentences = [s.strip().rstrip(".") + "." for s in " ".join(paragraphs).split(". ") if s.strip()]
            result.append({
                "title": row["title"], "desk": LABELS.get(row["slug"], row["slug"]),
                "date": _day(row["published_at"]), "paragraphs": paragraphs,
                # extractive summary: the article's opening sentences
                "lead": sentences[0] if sentences else "", "points": sentences[1:4],
                "quiz": _questions(cur, " AND f.article_id = %s", (row["id"],), 2),
            })
    return result


class Ask(BaseModel):
    question: str = Field(min_length=1, max_length=500)


_qa = None


@router.post("/ask")
def ask(body: Ask):
    global _qa
    if _qa is None:
        from qa_pipline.pipeline import QAPipeline  # heavy import, load on first use
        _qa = QAPipeline()
    reply = _qa.ask(body.question)
    return {"answer": reply.answer, "sources": reply.sources}


class Attempt(BaseModel):
    answers: list[Answer] = Field(min_length=1, max_length=50)


@router.post("/attempts", status_code=201)
def save_attempt(body: Attempt, user_id: int = Depends(current_user)):
    with db_session() as cur:
        return attempt_quiz(cur, user_id, [a.model_dump() for a in body.answers])


@router.get("/report")
def report(user_id: int = Depends(current_user)):
    with db_session() as cur:
        data = user_progress(cur, user_id)
        attempts = data["attempts"]
        review = []
        for attempt in reversed(attempts[-10:]):
            details = attempt_summary(cur, attempt["attempt_id"], user_id)["details"]
            review += [d for d in details if not d["is_correct"]]
        data["review"] = review[:20]
        data["reader_average"] = float(fetch_all(
            cur, "SELECT COALESCE(AVG(score * 100 / total_questions), 0) AS v "
                 "FROM quiz_attempts WHERE total_questions > 0")[0]["v"])
    return data
