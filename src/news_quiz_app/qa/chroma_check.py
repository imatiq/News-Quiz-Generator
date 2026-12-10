"""
Shows what is really inside Chroma and which files the pipeline sees.

Run from the SAME working directory you use for embed_articles.py / QA.py:
    python chroma_check.py [optional/chroma/path]
"""

import os
import sys
from pathlib import Path

try:
    from news_quiz_app.embeddings.vector_store import VectorStore
except ImportError:
    from news_quiz_app.embeddings.vector_store import VectorStore

path = sys.argv[1] if len(sys.argv) > 1 else None
store = VectorStore(path=path)

print(f"working dir : {os.getcwd()}")
print(f"chroma path : {store.path}  (exists: {os.path.exists(store.path)})")

cols = store.client.list_collections()
if not cols:
    print("collections : none")
for c in cols:
    name = getattr(c, "name", c)
    col = store.client.get_collection(name)
    print(f"collection  : {name:40} chunks={col.count()}")

for label, p in [
    ("verified file", "../Files/verified_articles.jsonl"),
    ("embedded id  ", "../Files/last_embedded_id.txt"),
]:
    f = Path(p)
    info = "MISSING"
    if f.exists():
        info = f"{sum(1 for _ in f.open(encoding='utf-8'))} lines" if f.suffix == ".jsonl" else f.read_text().strip()
    print(f"{label}: {f.resolve()}  -> {info}")