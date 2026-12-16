"""
Step 3: embed verified articles and store them in Chroma.

For every article:  chunker.chunk_text -> embedder.embed_documents -> vector_store.upsert_article

Reads   : verified articles (table pipeline_articles)
Tracks  : table article_stages, stage 'embed'
Stores  : Chroma at db_config.CHROMA_PATH     (one collection per embedding model)

Keep chunker.py, embedder.py, vector_store.py and this file in the same folder.

Run:
    python -m news_quiz_app.embeddings.embedd_articles
"""

from datetime import datetime
from types import SimpleNamespace
from urllib.parse import urlparse
from news_quiz_app.embeddings.chunker import chunk_text
from news_quiz_app.embeddings.embedder import Embedder, EmbeddingsExhausted
from news_quiz_app.embeddings.vector_store import VectorStore
from news_quiz_app.storage import tracking

def to_article(rec: dict) -> SimpleNamespace:
    raw = rec.get("publish_date")
    try:
        published = datetime.fromisoformat(str(raw))
    except (TypeError, ValueError):
        published = datetime.now()   # date missing ya kharab ho to fallback

    return SimpleNamespace(
        id=rec["id"],
        title=rec.get("title", ""),
        source=rec.get("source_url", ""),
        category=rec.get("final_category") or rec.get("category", ""),
        published_at=published,
    )


def run_embedder(embedder: Embedder | None = None, store: VectorStore | None = None) -> int:
    records = tracking.pending("embed")
    if not records:
        print("No new articles to embed")
        return 0

    embedder = embedder or Embedder()
    store = store or VectorStore()

    print(f"Embedding {len(records)} articles (models: {embedder.models})")
    done = 0
    for rec in records:
        aid = rec["id"]
        try:
            chunks = chunk_text(rec.get("content", ""))  # 1) chunker
            if not chunks:
                print(f"{aid} skip: empty content")
                tracking.mark(aid, "embed", "skipped", "empty content")
                continue
            vectors, model = embedder.embed_documents(chunks, title=rec.get("title"))  # 2) embedder
            store.upsert_article(to_article(rec), chunks, vectors, model)  # 3) vector store
        except EmbeddingsExhausted:
            print("Saare embedding models ka quota khatam, kal dobara chalao (progress save hai)")
            break  # article pending rehta hai
        except ConnectionError:
            print("Embedding service is not reachable, will resume next run")
            break
        except Exception as e:
            print(f"{aid} failed: {e}")
            tracking.mark(aid, "embed", "failed", f"{type(e).__name__}: {e}")
            continue

        done += 1
        tracking.mark(aid, "embed", "done", f"{len(chunks)} chunk(s) via {model}")
        print(f"{aid} stored: {len(chunks)} chunk(s) via {model}")
    return done


if __name__ == "__main__":
    print(f"Done: {run_embedder()} articles embedded")
