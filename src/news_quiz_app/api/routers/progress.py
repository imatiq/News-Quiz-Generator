from fastapi import APIRouter, HTTPException
from news_quiz_app.api.deps import db_session
from news_quiz_app.api.controllers.progress import user_progress
from news_quiz_app.api.controllers.progress import attempt_summary


router = APIRouter(prefix="/api/users", tags=["progress"])


@router.get("/{user_id}/progress")
def progress(user_id: int):
    with db_session() as cur:
        data = user_progress(cur, user_id)
    if data is None:
        raise HTTPException(404, "User not found")
    return data

@router.get("/api/summary/{attempt_id}")
def summary(attempt_id: int, user_id: int):
    with db_session() as cur:
        data = attempt_summary(cur, attempt_id, user_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Attempt not found")
    return data