from fastapi import APIRouter, Query

from api.deps import db_session
from api.schemas import QuizCreate
from api.controllers.quizz_attempts import get_questions
from storage.save_quizzes import save_quiz_options, save_quizzes

router = APIRouter(prefix="/api", tags=["quizzes"])


@router.post("/quizzes", status_code=201)
def create_quiz(body: QuizCreate):
    with db_session() as cur:
        quiz_id = save_quizzes(
            cur, fact_id=body.fact_id, slug=body.category,
            question=body.question, explanation=body.explanation,
        )
        save_quiz_options(cur, quiz_id=quiz_id, options=body.options, answer=body.answer)
    return {"quiz_id": quiz_id}


@router.get("/questions")
def questions(category: str | None = None, limit: int = Query(5, ge=1)):
    with db_session() as cur:
        return get_questions(cur, category, min(limit, 50))