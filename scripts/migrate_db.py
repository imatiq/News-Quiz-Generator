"""Bring an older database up to database/schema.sql. Only adds or relaxes columns; no data is removed.

    python scripts/migrate_db.py      # take a mysqldump backup first
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from news_quiz_app.config.db_config import _conn  # noqa: E402

COLUMNS = {
    "users": {
        "display_name": "VARCHAR(120) NOT NULL DEFAULT ''",
        "city": "VARCHAR(100) NULL",
        "followed_desks": "JSON NULL",
        "preferred_sources": "JSON NULL",
    },
    "articles": {
        "url": "VARCHAR(700) NULL",
        "content": "LONGTEXT NULL",
        "summary": "TEXT NULL",
    },
    "facts": {"article_id": "BIGINT NULL", "source_url": "VARCHAR(500) NULL"},
}
# columns of the old articles table that the code no longer fills
RELAX = {"source": "VARCHAR(100) NULL", "full_text": "LONGTEXT NULL", "published_at": "DATETIME NULL"}


def columns(cur, table: str) -> set[str]:
    cur.execute("SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = DATABASE() AND table_name = %s", (table,))
    return {row[0].lower() for row in cur.fetchall()}


def main() -> None:
    with _conn() as conn:
        cur = conn.cursor()
        # creates tables that are missing, leaves existing ones alone
        schema = (ROOT / "database" / "schema.sql").read_text(encoding="utf-8")
        sql = "\n".join(line for line in schema.splitlines() if not line.startswith("--"))
        for statement in filter(str.strip, sql.split(";")):
            cur.execute(statement)
        for table, wanted in COLUMNS.items():
            have = columns(cur, table)
            for name, kind in wanted.items():
                if name not in have:
                    cur.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
                    print(f"added {table}.{name}")
        have = columns(cur, "articles")
        for name, kind in RELAX.items():
            if name in have:
                cur.execute(f"ALTER TABLE articles MODIFY {name} {kind}")
        if "full_text" in have:
            cur.execute("UPDATE articles SET content = full_text WHERE content IS NULL")
    print("database is up to date")


if __name__ == "__main__":
    main()
