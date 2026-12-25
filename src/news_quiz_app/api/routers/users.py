from fastapi import APIRouter, HTTPException, Query

from news_quiz_app.api.deps import db_session
from news_quiz_app.api.schemas import Login, UserCreate, UserUpdate
from news_quiz_app.api.controllers.user_controller import (
    add_user,
    delete_user,
    hash_password,
    user_by_id,
    verify_password,
)
from news_quiz_app.api.crud import fetch_all, update_row

router = APIRouter(prefix="/api/users", tags=["users"])


@router.post("", status_code=201)
def create_user(body: UserCreate):
    with db_session() as cur:
        user_id = add_user(cur, body.username, body.email, body.password)
    return {"user_id": user_id}


@router.get("")
def list_users(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
    with db_session() as cur:
        return fetch_all(
            cur, "SELECT id, username, email, created_at FROM users ORDER BY id LIMIT %s OFFSET %s",
            (limit, offset),
        )


@router.post("/login")
def login(body: Login):
    with db_session() as cur:
        cur.execute(
            "SELECT id, username, password_hash FROM users WHERE email = %s",
            (body.email.strip().lower(),),
        )
        row = cur.fetchone()
    if row is None or not verify_password(body.password, row[2]):
        raise HTTPException(401, "Wrong email or password")
    return {"user_id": row[0], "username": row[1]}


@router.put("/{user_id}")
def update_user(user_id: int, body: UserUpdate):
    data = body.model_dump(exclude_none=True)
    if "email" in data:
        data["email"] = data["email"].strip().lower()
    if "password" in data:
        data["password_hash"] = hash_password(data.pop("password"))
    with db_session() as cur:
        return update_row(cur, "users", user_id, data, "User")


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