from fastapi import APIRouter, HTTPException
from news_quiz_app.api.deps import db_session
from news_quiz_app.api.controllers.progress import user_progress


router = APIRouter(prefix="/api/users", tags=["progress"])


@router.get("/{user_id}/progress")
def progress(user_id: int):
    with db_session() as cur:
        data = user_progress(cur, user_id)
    if data is None:
        raise HTTPException(404, "User not found")
    return data
