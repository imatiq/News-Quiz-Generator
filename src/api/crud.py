"""Small shared helpers for the CRUD routers. Table/column names come only from our own code."""
from fastapi import HTTPException


def fetch_all(cur, sql: str, params=()) -> list[dict]:
    cur.execute(sql, tuple(params))
    names = [d[0] for d in cur.description]
    return [dict(zip(names, row)) for row in cur.fetchall()]


def fetch_one(cur, sql: str, params=(), name: str = "Record") -> dict:
    rows = fetch_all(cur, sql, params)
    if not rows:
        raise HTTPException(404, f"{name} not found")
    return rows[0]


def update_row(cur, table: str, row_id: int, data: dict, name: str) -> dict:
    if not data:
        raise ValueError("Nothing to update")
    fetch_one(cur, f"SELECT id FROM {table} WHERE id = %s", (row_id,), name)
    columns = ", ".join(f"{column} = %s" for column in data)
    cur.execute(f"UPDATE {table} SET {columns} WHERE id = %s", (*data.values(), row_id))
    return {"updated": True}


def delete_row(cur, table: str, row_id: int, name: str) -> dict:
    cur.execute(f"DELETE FROM {table} WHERE id = %s", (row_id,))
    if not cur.rowcount:
        raise HTTPException(404, f"{name} not found")
    return {"deleted": True}
