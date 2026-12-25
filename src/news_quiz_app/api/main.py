from pathlib import Path

import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from mysql.connector import DataError, IntegrityError
from starlette.middleware.cors import CORSMiddleware

from news_quiz_app.api import auth
from news_quiz_app.api.deps import db_session
from news_quiz_app.api.routers import (
    articles,
    attempts,
    categories,
    facts,
    options,
    progress,
    quizzes,
    ui,
    users,
)


PROJECT_ROOT = Path(__file__).resolve().parents[3]   # src/news_quiz_app/api/main.py -> project root
FRONTEND_DIR = PROJECT_ROOT / "frontend"

app = FastAPI(title="News Quiz API")

# CORS: module level par, taake uvicorn command se chalane par bhi lage
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:63342",    # PyCharm built-in server
        "http://127.0.0.1:63342",
        "http://127.0.0.1:8000",
        "http://localhost:8000",
    ],
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (categories, articles, facts, quizzes, options, users, attempts, progress, ui):
    app.include_router(r.router)


@app.exception_handler(ValueError)
async def value_error_handler(_: Request, exc: ValueError):
    # galat option, duplicate user/sawal, unknown category wagaira
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.exception_handler(IntegrityError)
async def integrity_error_handler(_: Request, exc: IntegrityError):
    # duplicate value, ya record kisi aur table mein use ho raha hai
    return JSONResponse(status_code=409, content={"detail": exc.msg})


@app.exception_handler(DataError)
async def data_error_handler(_: Request, exc: DataError):
    return JSONResponse(status_code=400, content={"detail": exc.msg})


@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/ui/news-quiz-home/NewsQuizFrontPage.html")


app.mount("/ui", StaticFiles(directory=FRONTEND_DIR), name="ui")


app.include_router(auth.router)


@app.middleware("http")
async def lock_admin_api(request, call_next):
    """The older CRUD routes have no login check: allow only public reads unless enabled.

    The UI uses /api/ui and /api/auth, which check the session themselves. Set
    ALLOW_ADMIN_API=1 in .env to use the older routes during local development.
    """
    path = request.url.path.lower()
    legacy = path.startswith("/api/") and not path.startswith(("/api/ui/", "/api/auth/"))
    private = request.method not in ("GET", "HEAD", "OPTIONS") or path.startswith(("/api/users", "/api/attempts"))
    if legacy and private and os.getenv("ALLOW_ADMIN_API") != "1":
        return JSONResponse({"detail": "This route is disabled"}, status_code=403)
    return await call_next(request)


@app.middleware("http")
async def revalidate_ui(request, call_next):
    """Make the browser check for new UI files instead of using an old cached copy."""
    response = await call_next(request)
    if request.url.path.startswith("/src/UI/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/health/db")
def health_db():
    """MySQL connection check."""
    with db_session() as cur:
        cur.execute("SELECT COUNT(*) FROM categories")
        return {"status": "ok", "categories": cur.fetchone()[0]}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("news_quiz_app.api.main:app", host="127.0.0.1", port=8000, reload=True)

@app.get("/src/UI/{path:path}", include_in_schema=False)
def old_ui(path: str):
    return RedirectResponse(f"/ui/{path}")
