"""Signup, login, logout and the signed-in reader's profile (signed cookie session)."""
import hashlib
import hmac
import json
import os
import secrets
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field

from news_quiz_app.api.controllers.user_controller import add_user, verify_password
from news_quiz_app.api.crud import fetch_all, fetch_one, update_row
from news_quiz_app.api.deps import db_session

router = APIRouter(prefix="/api/auth", tags=["auth"])

# without SECRET_KEY in .env, everyone is signed out on each server restart
SECRET = (os.getenv("SECRET_KEY") or secrets.token_hex(32)).encode()
MAX_AGE = 7 * 24 * 3600


def _sign(data: str) -> str:
    return hmac.new(SECRET, data.encode(), hashlib.sha256).hexdigest()


def _start_session(response: Response, user_id: int) -> None:
    data = f"{user_id}.{int(time.time()) + MAX_AGE}"
    response.set_cookie("session", f"{data}.{_sign(data)}", max_age=MAX_AGE,
                        httponly=True, samesite="lax")


def current_user(request: Request) -> int:
    data, _, signature = request.cookies.get("session", "").rpartition(".")
    if data and hmac.compare_digest(signature.encode(), _sign(data).encode()):
        user_id, expires = data.split(".")
        if int(expires) > time.time():
            return int(user_id)
    raise HTTPException(401, "Please log in")


class Register(BaseModel):
    name: str = Field(min_length=3, max_length=50)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginBody(BaseModel):
    email: str            # email or username, as the login box allows
    password: str


class Profile(BaseModel):
    display_name: str | None = Field(None, min_length=1, max_length=120)
    city: str | None = Field(None, max_length=100)
    followed_desks: list[str] | None = None
    preferred_sources: list[str] | None = None


@router.post("/register", status_code=201)
def register(body: Register, response: Response):
    name = body.name.strip()
    with db_session() as cur:
        user_id = add_user(cur, name, body.email, body.password)
        update_row(cur, "users", user_id, {"display_name": name}, "User")
    _start_session(response, user_id)
    return {"user_id": user_id}


@router.post("/login")
def login(body: LoginBody, response: Response):
    with db_session() as cur:
        cur.execute("SELECT id, password_hash FROM users WHERE email = %s OR username = %s",
                    (body.email.strip().lower(), body.email.strip()))
        row = cur.fetchone()
    if row is None or not verify_password(body.password, row[1]):
        raise HTTPException(401, "Wrong email or password")
    _start_session(response, row[0])
    return {"user_id": row[0]}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie("session")
    return {"ok": True}


@router.get("/me")
def me(user_id: int = Depends(current_user)):
    with db_session() as cur:
        user = fetch_one(cur, "SELECT username, display_name, email, city, followed_desks, "
                              "preferred_sources, created_at FROM users WHERE id = %s",
                         (user_id,), "User")
        user["bookmarks"] = fetch_all(
            cur, "SELECT a.id, a.title, a.content, a.published_at, c.name AS desk FROM bookmarks b "
                 "JOIN articles a ON a.id = b.article_id JOIN categories c ON c.id = a.category_id "
                 "WHERE b.user_id = %s ORDER BY b.id DESC", (user_id,))
    for key in ("followed_desks", "preferred_sources"):
        user[key] = json.loads(user[key]) if user[key] else None
    return user


@router.patch("/me")
def update_me(body: Profile, user_id: int = Depends(current_user)):
    data = body.model_dump(exclude_none=True)
    for key in ("followed_desks", "preferred_sources"):
        if key in data:
            data[key] = json.dumps(data[key])
    with db_session() as cur:
        return update_row(cur, "users", user_id, data, "User")


@router.post("/bookmarks/{article_id}", status_code=201)
def add_bookmark(article_id: int, user_id: int = Depends(current_user)):
    with db_session() as cur:
        fetch_one(cur, "SELECT id FROM articles WHERE id = %s", (article_id,), "Article")
        cur.execute("INSERT IGNORE INTO bookmarks (user_id, article_id) VALUES (%s, %s)",
                    (user_id, article_id))
    return {"saved": True}


@router.delete("/bookmarks/{article_id}")
def remove_bookmark(article_id: int, user_id: int = Depends(current_user)):
    with db_session() as cur:
        cur.execute("DELETE FROM bookmarks WHERE user_id = %s AND article_id = %s",
                    (user_id, article_id))
    return {"deleted": True}
