# qa.py
import os
from google import genai
from news_quiz_app.embeddings.embedder import Embedder
from news_quiz_app.embeddings.vector_store import VectorStore
import random


import time
from google.genai import errors as genai_errors

QA_PROMPT = """<role>
You are a question-answering assistant that answers using ONLY the news articles given in <context>.
</role>

<rules>
1. If the answer is not in the context, reply exactly: "sorry! I don't have information about this.."
2. Do not use outside knowledge, assumptions, or guesses.
3. Start directly with the answer. No introduction, preamble, or lead-in (e.g. "The following is a summary...", "Based on the context...").
4. No closing remarks or extra commentary after the answer.
5. Cite the source for every claim in this exact format:
   Source: Source: <URL> (<Date>)
6. Copy each URL exactly as it appears in the context. Never trim, shorten, or modify it.
7. If the date is not in the context, write (date not available).
8. If the question mentions a date or time, cite it exactly as the user wrote it.
</rules>

<context>
{context}
</context>

<question>
{question}
</question>

<answer>"""


def format_hit(h: dict) -> str:
    return (
        f"Title: {h['title']}\n"
        f"Date: {h['date']}\n"
        f"URL: {h['source']}\n"
        f"Text: {h['text']}"
    )

def ask(question, embedder, store, client, category=None, k=8):
    hits = store.search_text(embedder, question, k=k, category=category)
    if not hits:
        return "sorry! I don't have information about this.."

    top = hits[:5]
    context = "\n\n".join(format_hit(h) for h in top)

    models = [m.strip() for m in os.getenv(
        "GEMINI_MODELS", "gemini-2.5-flash-lite,gemini-2.0-flash"
    ).split(",") if m.strip()]

    last_err = None
    for model in models:
        max_retries = 5
        base_delay = 2
        for attempt in range(max_retries):
            try:
                resp = client.models.generate_content(
                    model=model,
                    contents=QA_PROMPT.format(context=context, question=question),
                    config={"temperature": 0},
                )
                return resp.text
            except genai_errors.ServerError as e:
                last_err = e
                if attempt == max_retries - 1:
                    break   # try next model
                delay = (base_delay * (2 ** attempt)) + random.uniform(0, 1)
                print(f"[{model}] server busy, retrying in {delay:.1f}s...")
                time.sleep(delay)
            except genai_errors.ClientError as e:
                code = getattr(e, "code", None)
                if code in (400, 401, 403):
                    return f"[Gemini error: {e}]"
                if code == 404:
                    print(f"[{model}] not available, trying next model")
                    break
                raise

    return f"[Gemini unavailable after trying {models}: {last_err}]"


if __name__ == "__main__":
    # Build clients ONCE, outside the loop
    embedder = Embedder()
    store = VectorStore()
    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

    while True:
        question = input("Question (or 'exit'): ").strip()
        if not question or question.lower() in {"exit", "quit"}:
            break

        category = input("Category (blank = any): ").strip() or None

        print("\n" + ask(question, embedder, store, client, category=category) + "\n")