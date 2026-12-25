from fastapi import APIRouter, HTTPException, Query

from news_quiz_app.api.deps import db_session
from news_quiz_app.api.schemas import FactCreate
from news_quiz_app.storage.save_quizzes import save_facts
import hashlib
from news_quiz_app.api.crud import delete_row, update_row
from news_quiz_app.api.schemas import FactUpdate
from news_quiz_app.storage.save_quizzes import get_category_id

router = APIRouter(prefix="/api/facts", tags=["facts"])

COLUMNS = ("id", "fact_text", "category", "source_url", "created_at")
BASE_SQL = (
    "SELECT f.id, f.fact_text, c.slug, COALESCE(f.source_url, a.url), f.created_at "
    "FROM facts f JOIN categories c ON c.id = f.category_id "
    "LEFT JOIN articles a ON a.id = f.article_id"
)


@router.post("", status_code=201)
def create_fact(body: FactCreate):
    with db_session() as cur:
        fact_id = save_facts(
            cur, article_id=None, fact_text=body.fact_text,
            slug=body.category, source_url=body.source_url,
        )
    return {"fact_id": fact_id}


@router.get("")
def list_facts(category: str | None = None, limit: int = Query(20, ge=1), offset: int = Query(0, ge=0)):
    sql, params = BASE_SQL, []
    if category:
        sql += " WHERE c.slug = %s"
        params.append(category)
    sql += " ORDER BY f.id DESC LIMIT %s OFFSET %s"
    params += [min(limit, 100), offset]

    with db_session() as cur:
        cur.execute(sql, params)
        return [dict(zip(COLUMNS, row)) for row in cur.fetchall()]


@router.get("/{fact_id}")
def get_fact(fact_id: int):
    with db_session() as cur:
        cur.execute(BASE_SQL + " WHERE f.id = %s", (fact_id,))
        row = cur.fetchone()
    if row is None:
        raise HTTPException(404, "Fact not found")
    return dict(zip(COLUMNS, row))


@router.put("/{fact_id}")
def update_fact(fact_id: int, body: FactUpdate):
    data = body.model_dump(exclude_none=True)
    with db_session() as cur:
        if "category" in data:
            data["category_id"] = get_category_id(cur, data.pop("category"))
        if "fact_text" in data:
            data["fact_text"] = data["fact_text"].strip()
            data["content_hash"] = hashlib.sha256(data["fact_text"].lower().encode("utf-8")).hexdigest()
        return update_row(cur, "facts", fact_id, data, "Fact")


@router.delete("/{fact_id}")
def delete_fact(fact_id: int):
    with db_session() as cur:
        return delete_row(cur, "facts", fact_id, "Fact")
