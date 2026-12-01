from fastapi import APIRouter

from news_quiz_app.api.deps import db_session
from news_quiz_app.api.schemas import QuizCreate
from news_quiz_app.api.controllers.quizz_attempts import get_questions
from news_quiz_app.storage.save_quizzes import save_quiz_options, save_quizzes

router = APIRouter(prefix="/api", tags=["quizzes"])


@router.post("/quizzes", status_code=201)
def create_quiz(body: QuizCreate):
    with db_session() as cur:
        quiz_id = save_quizzes(cur, body.fact_id, body.category, body.question, body.explanation)
        save_quiz_options(cur, quiz_id, body.options, body.answer)
    return {"quiz_id": quiz_id}


@router.get("/questions")
def questions(category: str | None = None, limit: int = 5):
    with db_session() as cur:
        return get_questions(cur, category, min(limit, 50))