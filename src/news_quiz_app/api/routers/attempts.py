from fastapi import APIRouter, HTTPException

from news_quiz_app.api.crud import delete_row, fetch_all, fetch_one
from news_quiz_app.api.deps import db_session
from news_quiz_app.api.schemas import Submission
from news_quiz_app.api.controllers.progress import attempt_summary
from news_quiz_app.api.controllers.quizz_attempts import attempt_quiz

router = APIRouter(prefix="/api", tags=["attempts"])


@router.post("/submit")
def submit(body: Submission):
    with db_session() as cur:
        return attempt_quiz(
            cur,
            body.user_id,
            [a.model_dump() for a in body.answers],
            body.category,
        )


@router.get("/summary/{attempt_id}")
def summary(attempt_id: int, user_id: int):
    with db_session() as cur:
        data = attempt_summary(cur, attempt_id, user_id)

    if data is None:
        raise HTTPException(status_code=404, detail="Attempt not found")

    return data


ATTEMPT_SQL = (
    "SELECT id, user_id, category_id, total_questions, score, started_at, finished_at "
    "FROM quiz_attempts"
)
ANSWER_SQL = (
    "SELECT id, attempt_id, quiz_id, selected_option_id, is_correct, time_taken_sec "
    "FROM attempt_answers"
)


@router.get("/attempts")
def list_attempts(user_id: int | None = None):
    where, params = (" WHERE user_id = %s", [user_id]) if user_id is not None else ("", [])
    with db_session() as cur:
        return fetch_all(cur, ATTEMPT_SQL + where + " ORDER BY id DESC LIMIT 100", params)


@router.get("/attempts/{attempt_id}")
def get_attempt(attempt_id: int):
    with db_session() as cur:
        return fetch_one(cur, ATTEMPT_SQL + " WHERE id = %s", (attempt_id,), "Attempt")


@router.get("/attempts/{attempt_id}/answers")
def list_answers(attempt_id: int):
    with db_session() as cur:
        fetch_one(cur, ATTEMPT_SQL + " WHERE id = %s", (attempt_id,), "Attempt")
        return fetch_all(cur, ANSWER_SQL + " WHERE attempt_id = %s ORDER BY id", (attempt_id,))


@router.delete("/attempts/{attempt_id}")
def delete_attempt(attempt_id: int):
    with db_session() as cur:
        return delete_row(cur, "quiz_attempts", attempt_id, "Attempt")
