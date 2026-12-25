from fastapi import APIRouter, Query

from news_quiz_app.api.deps import db_session
from news_quiz_app.api.schemas import QuizCreate
from news_quiz_app.api.controllers.quizz_attempts import get_questions
from news_quiz_app.storage.save_quizzes import save_quiz_options, save_quizzes
from news_quiz_app.api.crud import delete_row, fetch_all, fetch_one, update_row
from news_quiz_app.api.schemas import QuizUpdate
from news_quiz_app.storage.save_quizzes import get_category_id

router = APIRouter(prefix="/api", tags=["quizzes"])


@router.post("/quizzes", status_code=201)
def create_quiz(body: QuizCreate):
    if set(body.options) != set("ABCD"):
        raise ValueError("Options must be labelled A, B, C and D")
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


QUIZ_SQL = (
    "SELECT q.id, q.fact_id, c.slug AS category, q.question, q.explanation, q.status, q.created_at "
    "FROM quizzes q JOIN categories c ON c.id = q.category_id"
)


@router.get("/quizzes")
def list_quizzes(category: str | None = None, status: str | None = None,
                 limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
    where, params = [], []
    if category:
        where.append("c.slug = %s")
        params.append(category)
    if status:
        where.append("q.status = %s")
        params.append(status)
    sql = QUIZ_SQL + (" WHERE " + " AND ".join(where) if where else "")
    with db_session() as cur:
        return fetch_all(cur, sql + " ORDER BY q.id DESC LIMIT %s OFFSET %s", [*params, limit, offset])


@router.get("/quizzes/{quiz_id}")
def get_quiz(quiz_id: int):
    with db_session() as cur:        # admin view: sahi jawab bhi aata hai
        quiz = fetch_one(cur, QUIZ_SQL + " WHERE q.id = %s", (quiz_id,), "Quiz")
        quiz["options"] = fetch_all(
            cur, "SELECT id, label, text, is_correct FROM quiz_options WHERE quiz_id = %s ORDER BY label",
            (quiz_id,),
        )
    return quiz


@router.put("/quizzes/{quiz_id}")
def update_quiz(quiz_id: int, body: QuizUpdate):
    data = body.model_dump(exclude_none=True)
    with db_session() as cur:
        if "category" in data:
            data["category_id"] = get_category_id(cur, data.pop("category"))
        return update_row(cur, "quizzes", quiz_id, data, "Quiz")


@router.delete("/quizzes/{quiz_id}")
def delete_quiz(quiz_id: int):
    with db_session() as cur:
        return delete_row(cur, "quizzes", quiz_id, "Quiz")
