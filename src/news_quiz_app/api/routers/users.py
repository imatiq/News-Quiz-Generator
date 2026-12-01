from fastapi import APIRouter, HTTPException

from news_quiz_app.api.deps import db_session
from news_quiz_app.api.schemas import UserCreate
from news_quiz_app.api.controllers.user_controller import add_user, delete_user, user_by_id

router = APIRouter(prefix="/api/users", tags=["users"])


@router.post("", status_code=201)
def create_user(body: UserCreate):
    with db_session() as cur:
        user_id = add_user(cur, body.username, body.email, body.password)
    return {"user_id": user_id}


@router.get("/{user_id}")
def get_user(user_id: int):
    with db_session() as cur:
        user = user_by_id(cur, user_id)
    if user is None:
        raise HTTPException(404, "User not found")
    return user


@router.delete("/{user_id}")
def remove_user(user_id: int):
    with db_session() as cur:
        deleted = delete_user(cur, user_id)
    if not deleted:
        raise HTTPException(404, "User not found")
    return {"deleted": True}