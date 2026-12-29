"""Read endpoints shaped for the static UI, plus the news assistant."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from news_quiz_app.api.auth import current_user
from news_quiz_app.api.controllers.progress import attempt_summary, user_progress
from news_quiz_app.api.controllers.quizz_attempts import attempt_quiz
from news_quiz_app.api.crud import fetch_all
from news_quiz_app.api.deps import db_session
from news_quiz_app.api.schemas import Answer

router = APIRouter(prefix="/api/ui", tags=["ui"])

LABELS = {"political": "Political", "current-affairs-pk": "Current Affairs",
          "international": "International"}

QUESTION_SQL = (
    "SELECT q.id, q.question, c.slug, a.published_at, "
    "q.explanation, f.fact_text FROM quizzes q "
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
                "fact": row["fact_text"] or "", "explanation": row["explanation"] or "",
                "q": row["question"], "desk": LABELS.get(row["slug"], row["slug"]),
                "date": _day(row["published_at"]),
                "options": [o["text"] for o in options],
                "answer": next((i for i, o in enumerate(options) if o["is_correct"]), -1),
            })
    return result


@router.get("/questions")
def questions(limit: int = Query(6, ge=1, le=500), today: bool = False):
    where, params = "", ()
    if today:   # dates are stored in UTC; "today" means the day in Pakistan
        now = datetime.now(timezone(timedelta(hours=5)))
        where = " AND DATE(COALESCE(a.published_at, q.created_at) + INTERVAL 5 HOUR) = %s"
        params = (now.date().isoformat(),)
    with db_session() as cur:
        return _questions(cur, where, params, limit)


def _split(summary) -> dict:
    """Stored format: the lead sentence on the first line, then one key point per line."""
    lines = [s.strip() for s in (summary or "").split("\n") if s.strip()]
    return {"lead": lines[0] if lines else "", "points": lines[1:]}


def _summarize(title: str, content: str) -> str:
    """Summarise with the QA pipeline's Gemini caller (same key and model list)."""
    from news_quiz_app.qa_pipline.llm import GeminiLLM
    from news_quiz_app.qa_pipline.prompts import SUMMARY_PROMPT

    # one try per model, so a busy model is skipped instead of keeping the reader waiting
    reply = GeminiLLM(max_retries=1).generate(
        SUMMARY_PROMPT.format(title=title, content=content[:12000]))
    lines = [line.strip().lstrip("-*• ").replace("**", "") for line in reply.split("\n")]
    return "\n".join(line for line in lines if line)


@router.post("/articles/{article_id}/summary")
def summary(article_id: int):
    with db_session() as cur:
        rows = fetch_all(cur, "SELECT title, content, summary FROM articles WHERE id = %s",
                         (article_id,))
    if not rows:
        raise HTTPException(404, "Article not found")
    text = rows[0]["summary"]
    if not (text or "").strip():
        try:
            text = _summarize(rows[0]["title"], rows[0]["content"])
        except Exception as e:
            print(f"Summary failed for article {article_id}: {type(e).__name__}: {e}")
            raise HTTPException(503, "Summary is unavailable right now") from e
        with db_session() as cur:
            cur.execute("UPDATE articles SET summary = %s WHERE id = %s", (text, article_id))
    return _split(text)


@router.get("/articles")
def articles(limit: int = Query(6, ge=1, le=50), offset: int = Query(0, ge=0),
             category: str | None = None, exclude: int | None = None):
    """Newest first. Optional: one category (slug), skip an article id, page with offset."""
    where, params = [], []
    if category:
        if category not in LABELS:
            raise HTTPException(400, "Unknown category")
        where.append("c.slug = %s"); params.append(category)
    if exclude is not None:
        where.append("a.id <> %s"); params.append(exclude)
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    with db_session() as cur:
        rows = fetch_all(
            cur, "SELECT a.id, a.title, a.content, a.summary, a.published_at, c.slug FROM articles a "
                 "JOIN categories c ON c.id = a.category_id" + clause +
                 " ORDER BY a.published_at DESC, a.id DESC LIMIT %s OFFSET %s", (*params, limit, offset))
        result = []
        for row in rows:
            paragraphs = [p.strip() for p in row["content"].split("\n") if p.strip()]
            result.append({
                "title": row["title"], "desk": LABELS.get(row["slug"], row["slug"]),
                "date": _day(row["published_at"]), "paragraphs": paragraphs,
                "id": row["id"], **_split(row["summary"]),
                "quiz": _questions(cur, " AND f.article_id = %s", (row["id"],), 50),
            })
    return result


class Ask(BaseModel):
    question: str = Field(min_length=1, max_length=500)


_qa = None


@router.post("/ask")
def ask(body: Ask):
    global _qa
    try:
        if _qa is None:
            from news_quiz_app.qa_pipline.pipeline import QAPipeline  # heavy import, load on first use
            _qa = QAPipeline()
        reply = _qa.ask(body.question)
    except Exception as e:
        print(f"Ask failed: {type(e).__name__}: {e}")
        raise HTTPException(503, "The news assistant is unavailable right now") from e
    return {"answer": reply.answer, "sources": reply.sources}


class Attempt(BaseModel):
    answers: list[Answer] = Field(min_length=1, max_length=500)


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
