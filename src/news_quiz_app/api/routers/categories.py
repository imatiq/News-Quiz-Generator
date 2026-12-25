from fastapi import APIRouter

from news_quiz_app.api.crud import delete_row, fetch_all, fetch_one, update_row
from news_quiz_app.api.deps import db_session
from news_quiz_app.api.schemas import CategoryCreate, CategoryUpdate

router = APIRouter(prefix="/api/categories", tags=["categories"])

SQL = "SELECT id, name, slug, quiz_eligible FROM categories"


@router.get("")
def list_categories():
    with db_session() as cur:
        return fetch_all(cur, SQL + " ORDER BY id")


@router.get("/{category_id}")
def get_category(category_id: int):
    with db_session() as cur:
        return fetch_one(cur, SQL + " WHERE id = %s", (category_id,), "Category")


@router.post("", status_code=201)
def create_category(body: CategoryCreate):
    with db_session() as cur:
        cur.execute(
            "INSERT INTO categories (name, slug, quiz_eligible) VALUES (%s, %s, %s)",
            (body.name, body.slug, body.quiz_eligible),
        )
        return {"category_id": cur.lastrowid}


@router.put("/{category_id}")
def update_category(category_id: int, body: CategoryUpdate):
    with db_session() as cur:
        return update_row(cur, "categories", category_id, body.model_dump(exclude_none=True), "Category")


@router.delete("/{category_id}")
def delete_category(category_id: int):
    with db_session() as cur:
        return delete_row(cur, "categories", category_id, "Category")
