import hashlib

from fastapi import APIRouter, Query

from news_quiz_app.api.crud import delete_row, fetch_all, fetch_one, update_row
from news_quiz_app.api.deps import db_session
from news_quiz_app.api.schemas import ArticleCreate, ArticleUpdate
from news_quiz_app.storage.save_quizzes import _parse_dt, get_category_id, save_article

router = APIRouter(prefix="/api/articles", tags=["articles"])

FROM = " FROM articles a JOIN categories c ON c.id = a.category_id"
COLUMNS = "a.id, a.url, a.title, c.slug AS category, a.published_at, a.created_at"


@router.get("")
def list_articles(category: str | None = None, limit: int = Query(20, ge=1, le=100),
                  offset: int = Query(0, ge=0)):
    sql, params = f"SELECT {COLUMNS}{FROM}", []       # content sirf single article mein
    if category:
        sql += " WHERE c.slug = %s"
        params.append(category)
    sql += " ORDER BY a.id DESC LIMIT %s OFFSET %s"
    with db_session() as cur:
        return fetch_all(cur, sql, [*params, limit, offset])


@router.get("/{article_id}")
def get_article(article_id: int):
    with db_session() as cur:
        return fetch_one(cur, f"SELECT {COLUMNS}, a.content{FROM} WHERE a.id = %s",
                         (article_id,), "Article")


@router.post("", status_code=201)
def create_article(body: ArticleCreate):
    with db_session() as cur:        # same url/content ho to purani id milti hai
        article_id = save_article(
            cur, url=body.url, title=body.title, content=body.content,
            slug=body.category, published_at=body.published_at,
        )
    return {"article_id": article_id}


@router.put("/{article_id}")
def update_article(article_id: int, body: ArticleUpdate):
    data = body.model_dump(exclude_none=True)
    with db_session() as cur:
        if "category" in data:
            data["category_id"] = get_category_id(cur, data.pop("category"))
        if "content" in data:
            data["content_hash"] = hashlib.sha256(data["content"].encode("utf-8")).hexdigest()
        if "published_at" in data:
            data["published_at"] = _parse_dt(data["published_at"])
        return update_row(cur, "articles", article_id, data, "Article")


@router.delete("/{article_id}")
def delete_article(article_id: int):
    with db_session() as cur:
        return delete_row(cur, "articles", article_id, "Article")
