from fastapi import APIRouter

from news_quiz_app.api.crud import fetch_all, fetch_one, update_row
from news_quiz_app.api.deps import db_session
from news_quiz_app.api.schemas import OptionsReplace, OptionUpdate
from news_quiz_app.storage.save_quizzes import save_quiz_options

router = APIRouter(prefix="/api", tags=["quiz options"])

SQL = "SELECT id, quiz_id, label, text, is_correct FROM quiz_options"


@router.get("/quizzes/{quiz_id}/options")
def list_options(quiz_id: int):
    with db_session() as cur:
        fetch_one(cur, "SELECT id FROM quizzes WHERE id = %s", (quiz_id,), "Quiz")
        return fetch_all(cur, SQL + " WHERE quiz_id = %s ORDER BY label", (quiz_id,))


@router.put("/quizzes/{quiz_id}/options")
def replace_options(quiz_id: int, body: OptionsReplace):
    with db_session() as cur:        # 4 options aur sahi jawab ek saath
        fetch_one(cur, "SELECT id FROM quizzes WHERE id = %s", (quiz_id,), "Quiz")
        if set(body.options) != set("ABCD"):
            raise ValueError("Options must be labelled A, B, C and D")
        save_quiz_options(cur, quiz_id=quiz_id, options=body.options, answer=body.answer)
    return {"updated": True}


@router.get("/options/{option_id}")
def get_option(option_id: int):
    with db_session() as cur:
        return fetch_one(cur, SQL + " WHERE id = %s", (option_id,), "Option")


@router.put("/options/{option_id}")
def update_option(option_id: int, body: OptionUpdate):
    with db_session() as cur:
        return update_row(cur, "quiz_options", option_id, {"text": body.text}, "Option")
