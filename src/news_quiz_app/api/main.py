from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.middleware.cors import CORSMiddleware

from news_quiz_app.api.deps import db_session
from news_quiz_app.api.routers import attempts, categories, facts, quizzes, users
from news_quiz_app.api.routers import attempts, categories, facts, progress, quizzes, users


PROJECT_ROOT = Path(__file__).resolve().parents[3]   # src/news_quiz_app/api/main.py -> project root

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

for r in (categories, facts, quizzes, users, attempts,progress):
    app.include_router(r.router)


@app.exception_handler(ValueError)
async def value_error_handler(_: Request, exc: ValueError):
    # galat option, duplicate user/sawal, unknown category wagaira
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(PROJECT_ROOT / "index.html")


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