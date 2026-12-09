# NewsQuizApp

Turns fresh Pakistani news articles into **facts and multiple-choice quizzes**.
It scrapes the latest articles, classifies them, verifies that they are usable news, and generates
quizzes with Gemini. Built for students preparing for competitive exams and readers who want to stay informed.

Repo: https://github.com/imatiq/News-Quiz-Generator

---

## Pipeline

```
scrape (every 6h)  ->  classify (Llama 3)  ->  verify (Gemini, 1 prompt)  ->  generate quizzes (Gemini, 1 article/call)
                                                                                    |
                                                                  save to MySQL  +  embed content (planned)
```

| # | Stage | What it does | Tool | Status |
|---|---|---|---|---|
| 1 | Scrape | Latest articles from `tribune.com.pk/latest` (title, date, source, content); every article gets a unique `id` | requests, newspaper, APScheduler | Done |
| 2 | Classify | Category from the **title** only: Political Affairs, Current Affairs, International Affairs | Llama 3 via Ollama (local, CPU) | Done |
| 3 | Verify | All new articles checked **in one prompt**: is it real news, is the category right | Gemini | Done |
| 4 | Generate | Up to 5 facts and 1 MCQ per fact, one article per call; illogical MCQs are dropped | Gemini | Done |
| 5 | Store | Save facts, quizzes and options in MySQL | MySQL | Planned |
| 6 | Embed | Embed article content for question answering (RAG) | Gemini Embedding | Planned |

Articles that are ads, sports, lifestyle, boilerplate or outside the three categories are skipped.

---

## Project structure

```
News-Quiz-Generator/
├── src/news_quiz_app/
│   ├── scrapers/        # fetch_urls.py, acrape_article.py, scheduler
│   ├── classifier/      # TitleClassifier (Llama 3)
│   ├── generator/       # quiz_generator.py (ArticleVerifier, QuizGenerator)
│   ├── processing/      # cleaning + deduplication
│   ├── storage/         # database code
│   └── utils.py         # last-ID helpers (progress tracking)
├── data/                # scraped / classified files and last-ID files
├── tests/
├── pyproject.toml
└── .env
```

---

## Setup

Requirements: Python 3.10, [uv](https://docs.astral.sh/uv/), [Ollama](https://ollama.com/) with `llama3`.

```bash
git clone https://github.com/imatiq/News-Quiz-Generator.git
cd News-Quiz-Generator
uv sync
ollama pull llama3
```

Create `.env` in the project root:

```env
GEMINI_API_KEY=your-key
GEMINI_MODELS=gemini-3.1-flash-lite,gemini-3.5-flash   # tried in this order

# MySQL (when storage is enabled)
DB_HOST=localhost
DB_USER=...
DB_PASSWORD=...
DB_NAME=mydb
```

Only put model names in `GEMINI_MODELS` that exist for your key. Unknown names return `404` and are skipped.

---

## Usage

Run each stage on its own (they are decoupled through files and last-ID trackers):

```bash
uv run python -m news_quiz_app.scrapers.scheduler          # scrape now, then every 6 hours
uv run python -m news_quiz_app.classifier.run_classifier   # classify new articles
uv run python -m news_quiz_app.generator.quiz_generator    # verify + generate quizzes
```

| Stage | Reads | Writes | Progress file |
|---|---|---|---|
| Scrape | tribune.com.pk | `scrapped_articles.jsonl` (append) | `last_scraped_id.json` |
| Classify | `scrapped_articles.jsonl` | `classified_articles.jsonl` (append) | last classified ID |
| Generate | `classified_articles.jsonl` | quizzes (DB or JSONL) | last quiz-generated ID |

Each stage only processes articles with an `id` greater than its saved ID, so re-running never repeats work.
File locations are set as constants at the top of each module.

---

## How it works

**Article IDs.** Each scraped article gets a sequential `id`, stored in `last_scraped_id.json`.
Duplicates are skipped by `source_url`. In MySQL, use `source_url` as a `UNIQUE` column.

**Verification (one prompt).** All new articles (title plus the first 1,000 characters) go to Gemini together.
It returns `{id, valid, category, reason}` for each. If the model skips an article, only the missing ones are asked again.
Over 60 articles are split into several prompts.

**Quiz generation (one article per call).** Only verified articles are used, with the final category from verification.

Rules enforced in code, not just in the prompt:

- exactly 4 unique, non-empty options
- the correct answer must be one of them
- options are shuffled, so the answer position is random
- invalid MCQs are dropped

**Output record:**

```json
{
  "id": 12,
  "category": "Political Affairs",
  "title": "...",
  "source_url": "https://tribune.com.pk/story/...",
  "QuizAndFact": [
    {
      "fact": "One-sentence fact.",
      "q1": {
        "question": "...",
        "Options": {"A": "...", "B": "...", "C": "...", "D": "..."},
        "Ans": "C"
      }
    }
  ]
}
```

---

## Gemini quota and reliability

Rate limits apply per **project**, not per API key. Check yours at `aistudio.google.com/rate-limit`.

| Model | RPM | RPD | Use |
|---|---|---|---|
| Gemini 3.1 Flash Lite | 15 | 500 | Main model for verify and generate |
| Gemini 2.5 Flash Lite | 10 | 20 | Fallback only |
| Gemini Embedding 1 / 2 | 100 | 1,000 | Embeddings (planned) |

With one batch-verify call and one generate call per valid article, 500 requests per day is about 400-500 articles per day.

| Behaviour | Detail |
|---|---|
| Model fallback | Models are tried in `GEMINI_MODELS` order and a shared client tracks which are exhausted |
| `429` | Wait 30 s and retry once; if it still fails, the model is treated as exhausted for the run |
| `404` | Model skipped (wrong name) |
| `400 / 401 / 403` | Raised immediately (bad key or request) |
| Quota finished | The run stops without saving the last ID, so the next run resumes from the same article |
| Pacing | A short sleep between articles keeps the run under the per-minute limit |

Quota resets at midnight Pacific time.

---

## Tech stack

Python 3.10, uv, requests, newspaper, APScheduler, Ollama (Llama 3), Google Gemini API (`google-genai`), MySQL, pytest, ruff, mypy.