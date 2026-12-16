from fastapi import APIRouter

from api.deps import db_session

router = APIRouter(prefix="/api", tags=["categories"])


@router.get("/categories")
def list_categories():
    with db_session() as cur:
        cur.execute("SELECT id, name, slug FROM categories ORDER BY id")
        return [{"id": i, "name": n, "slug": s} for i, n, s in cur.fetchall()]