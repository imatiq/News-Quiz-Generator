# from fastapi import APIRouter, HTTPException
#
# from news_quiz_app.api.deps import db_session
# from news_quiz_app.api.schemas import Submission
# from news_quiz_app.controllers.progress import user_progress
# from news_quiz_app.controllers.quizz_attempts import attempt_quiz
#
# router = APIRouter(prefix="/api", tags=["attempts"])
#
#
# @router.post("/submit")
# def submit(body: Submission):
#     with db_session() as cur:
#         return attempt_quiz(
#             cur, body.user_id, [a.model_dump() for a in body.answers], body.category
#         )
#
#
# @router.get("/summary/{attempt_id}")
# def summary(attempt_id: int, user_id: int):
#     with db_session() as cur:
#         Files = attempt_summary(cur, attempt_id, user_id)
#     if Files is None:
#         raise HTTPException(404, "Attempt not found")
#     return Files



from fastapi import APIRouter, HTTPException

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