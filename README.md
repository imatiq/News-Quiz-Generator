# NewsQuizApp

Turns fresh Pakistani news articles into **facts and multiple-choice quizzes**, and lets you **ask questions about the news**
with source links. It scrapes the latest articles, classifies and verifies them, generates quizzes with Gemini, and
embeds the articles so a question-answering pipeline can search them. A web app shows the news, quizzes, a quiz report and a news assistant.
Built for students preparing for competitive exams and readers who want to stay informed.

Repo: https://github.com/imatiq/News-Quiz-Generator

---

## Pipeline

```
scrape -> classify -> verify -> generate quizzes -> embed articles -> (web app + API)
  |          |          |             |                  |
  +----------+----------+-------------+                  v
          MySQL (content + progress)                Chroma vector DB
                                                            |
                                                            v
                                                  QA pipeline (ask questions)
```

| # | Step | What it does | Tool | Output |
|---|---|---|---|---|
| 1 | **scrape** | Latest articles from `tribune.com.pk/latest` (title, publish date, content, URL); each gets a unique `id` | requests, newspaper3k | `pipeline_articles` table |
| 2 | **classify** | Category from the **title** only: Political Affairs, Current Affairs, International Affairs, Ads, Irrelevant | Llama 3 via Ollama (local) | `pipeline_articles.category` |
| 3 | **verify** | Is it real, usable news? Is the category right? Uses calibrated probabilities (news P >= 0.70, category confidence >= 0.50) | Gemini Decisions API | `articles` + `pipeline_articles` |
| 4 | **quiz** | Facts and MCQs from each verified article; illogical MCQs are dropped | Gemini | `facts`, `quizzes`, `quiz_options` |
| 5 | **embed** | Chunks each verified article, embeds the chunks, stores them with title, URL, date, category | Gemini Embedding + ChromaDB | Chroma folder (`CHROMA_PATH`) |
| 6 | **QA** | Answers questions from the embedded articles, with `Source: URL (date)` | Gemini + Ollama + cross-encoder | web app and CLI |

Ads, sports, lifestyle, boilerplate and articles outside the three categories are skipped.

---

## Project structure

```
News-Quiz-Generator/
├── src/news_quiz_app/
│   ├── main.py          # runs / schedules the pipeline
│   ├── models.py
│   ├── config/          # db_config.py, active_urls.txt
│   ├── scrapers/  classifier/  generator/  embeddings/  qa_pipline/
│   ├── storage/         # MySQL save and tracking code
│   └── api/             # FastAPI app (routers/, controllers/)
├── frontend/            # web pages, served at /ui
├── database/            # schema.sql, seed.sql, pipeline_tracking.sql
├── scripts/             # migrate_db.py, importer, model tools
├── tests/  docs/  postman/
├── legacy/              # old code nothing imports
└── .env                 # your secrets (not in git)
```

---

## Setup

Requirements: Python 3.10, [uv](https://docs.astral.sh/uv/), MySQL, [Ollama](https://ollama.com/) and a Gemini API key.

```bash
git clone https://github.com/imatiq/News-Quiz-Generator.git
cd News-Quiz-Generator
uv sync
source .venv/bin/activate     # the commands below expect the virtual environment
ollama pull llama3            # classifier
ollama pull llama3.2:3b       # local chat (QA pipeline), small and fast on CPU
cp .env.example .env          # then fill in your values
```

In `.env`, set `CHROMA_PATH` to a full folder path (the pipeline and the web app must use the same one), and set
`SECRET_KEY` to a long random value:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Only put model names in `GEMINI_MODELS` that exist for your key (`python scripts/list_models.py`).

### Database

New database:

```bash
mysql -u <user> -p -e "CREATE DATABASE Quizzes CHARACTER SET utf8mb4"
mysql -u <user> -p Quizzes < database/schema.sql
mysql -u <user> -p Quizzes < database/pipeline_tracking.sql
mysql -u <user> -p Quizzes < database/seed.sql
```

Existing database: take a backup, then run the migration (it does not delete data):

```bash
mysqldump -u <user> -p Quizzes > ~/db_backup.sql
python scripts/migrate_db.py
```

---

## Quick start

```bash
# 1. get today's news and make quizzes
cd src && python -m news_quiz_app.main && cd ..

# 2. start the web app
uvicorn news_quiz_app.api.main:app --app-dir src --reload
```

Open `http://127.0.0.1:8000/`.

---

## Run the pipeline

`main.py` runs the five steps in order. **Every step is independent**: if one fails, the next one still runs, and the failed step
continues from the same place on its next run.

```bash
cd src
python -m news_quiz_app.main                           # run all steps once
python -m news_quiz_app.main --only classify verify    # run only these steps
python -m news_quiz_app.main --skip scrape             # run everything except these
python -m news_quiz_app.main --schedule                # every step on its OWN timer, forever
python -m news_quiz_app.main --schedule --every scrape=30 quiz=120    # change intervals (minutes)
```

Each run prints a summary:

```
STEP      STATUS        TIME    NEW   NOTE
scrape    OK              12s      5
classify  FAILED          3s      -   RuntimeError: ...
verify    OK              8s      4
```

| Status | Meaning |
|---|---|
| `OK` | Step finished (`NEW` = new items it produced) |
| `FAILED` | Step raised an error; the other steps are not affected. Exit code becomes 1 |

### Default schedule (`--schedule`)

| Step | Every | First run after start |
|---|---|---|
| scrape | 60 min | now |
| classify | 60 min | 3 min |
| verify | 60 min | 6 min |
| quiz | 60 min | 9 min |
| embed | 60 min | 12 min |

Defaults live in `DEFAULT_SCHEDULE` in `main.py`. A step never overlaps with itself, and a slow step (for example quiz generation)
does not block the others.

### Pipeline state (MySQL)

| Table | Holds |
|---|---|
| `pipeline_articles` | Every scraped article, its classifier and verifier category |
| `article_stages` | Status of each article per step: `done`, `skipped` or `failed` (retried up to 3 runs) |

Pending articles are processed **oldest first**, so after a few missed days the backlog is finished before today's news.

To retry articles that failed 3 times: `DELETE FROM article_stages WHERE status='failed';`

If you are upgrading from the old file-based version, import your progress once: `python scripts/import_file_progress.py`.

### Run a single step directly

```bash
cd src && python -m news_quiz_app.scrapers.run_scrapper
cd src && python -m news_quiz_app.classifier.run_classifier
cd src && python -m news_quiz_app.classifier.verify_categories
cd src && python -m news_quiz_app.generator.Quizgenerator
cd src && python -m news_quiz_app.embeddings.embedd_articles
```

---

## Question answering (`qa_pipline`)

```bash
cd src
python -m news_quiz_app.qa_pipline            # interactive CLI
QA_DEBUG=1 python -m news_quiz_app.qa_pipline # also prints routes and scores
```

```
User -> Query -> Process --+-- news -> Retrieve -> Rerank -> Relevance check -> Context -> Gemini -> Response
                           |                                      '-- low score -> "sorry! I don't have information about this.."
                           '-- other -> Local LLM (Ollama) -> Response
```

| Route | When | What happens |
|---|---|---|
| `local` | Greetings, general questions (jokes, code), questions about the bot | Local LLM (Ollama). Greetings like "hi" get an instant canned reply |
| `news` | Query has a clear news word (pakistan, minister, iran, ...) or an explicit category | Retrieve, rerank, Gemini. If nothing relevant: `sorry! I don't have information about this..` |
| `auto` | Unclear query | Retrieval score decides: relevant -> Gemini, otherwise -> local LLM |
| `latest` mode | "latest news", "summary", "highlights", "headlines" | Newest articles (not a similarity search); "today" limits to today's date |

Steps: **Process** (date such as `10 Dec`, `yesterday`, `2026-12-10`, and explicit category words) -> **Retrieve** (top 20 chunks from Chroma with date/category filters)
-> **Rerank** (local cross-encoder, no API quota; falls back to vector distance) -> **Relevance check** -> **Context** (chunks grouped by article with Title, Date, URL)
-> **Gemini** (answers only from the context, cites `Source: <full URL> (<date>)`) -> **Validator** (warns if an answer URL is not in the context).

Tunable settings (`.env` or `qa_pipline/qa_config.py`):

| Setting | Default | Meaning |
|---|---|---|
| `QA_RETRIEVE_K` | 20 | Chunks fetched from Chroma |
| `QA_TOP_N` | 5 | Chunks kept after rerank |
| `QA_MIN_RERANK_SCORE` | -4.0 | Below this score the answer is "I don't have information". Lower it if good questions are rejected, raise it if bad ones get answers |
| `QA_MAX_DISTANCE` | 0.55 | Same check when the cross-encoder is unavailable |
| `QA_LATEST_N` | 6 | Articles used for "latest news" questions |
| `QA_DEBUG` | 0 | `1` prints routes and scores |

The first run downloads the reranker model (about 90 MB, `ms-marco-MiniLM-L-6-v2`) from Hugging Face. After that you can set `HF_HUB_OFFLINE=1`.

---

## Database (MySQL)

Schema: `database/schema.sql`. Seed categories: `database/seed.sql`.

| Table | Purpose |
|---|---|
| `categories` | Political / Current Affairs / International (`quiz_eligible` flag) |
| `facts` | One-sentence facts, `content_hash` prevents duplicates |
| `quizzes`, `quiz_options` | Questions and their A-D options (`is_correct`) |
| `users` | Accounts for the API |
| `quiz_attempts`, `attempt_answers` | A user's attempts and chosen answers |


---

## Web app

```bash
uvicorn news_quiz_app.api.main:app --app-dir src --reload
```

| Page | What it does |
|---|---|
| Home / Latest | News articles with summaries and a quick quiz |
| Today's quiz | All questions from articles published today (Pakistan time), or "No quiz is available today." |
| Take a quiz | Practice with the latest 50 questions, with filters |
| Quiz report | Scores and wrong or skipped answers of the logged-in user |
| News Assistant | Questions about the news, answered with sources |
| Profile | Account details and saved articles |

---

## API (FastAPI)

Interactive docs: `http://127.0.0.1:8000/docs`

| Endpoint | Purpose |
|---|---|
| `POST /api/auth/register`, `/login`, `/logout` | Accounts (signed cookie session) |
| `GET`, `PATCH /api/auth/me` | Profile |
| `POST`, `DELETE /api/auth/bookmarks/{article_id}` | Save or remove an article |
| `GET /api/ui/articles` | Articles for the web pages |
| `GET /api/ui/questions?today=true&limit=500` | Today's questions |
| `POST /api/ui/articles/{id}/summary` | Article summary (generated once, then stored) |
| `POST /api/ui/ask` | News assistant |
| `POST /api/ui/attempts`, `GET /api/ui/report` | Save a quiz attempt, read the report (login required) |
| `GET /health`, `/health/db` | Health checks |

The `/api/categories`, `/articles`, `/facts`, `/quizzes`, `/users`, `/attempts` routes are admin CRUD routes. Writing through them
(and reading users or attempts) is blocked unless `ALLOW_ADMIN_API=1`. They have **no login check**, so enable this only for local development.

---

## Gemini quota and reliability

Rate limits apply per **project**, not per API key. Check yours at `aistudio.google.com/rate-limit`.

| Model | RPM | TPM | RPD | Used for |
|---|---|---|---|---|
| Gemini 3.5 / 3.1 Flash Lite | 15 | 250K | 500 | Quiz generation, QA answers |
| Gemini Embedding 1 | 100 | 30K | 1,000 | Embeddings |

| Behaviour | Detail |
|---|---|
| Model fallback | Models are tried in `GEMINI_MODELS` order |
| `503` | Google's server is busy: wait and retry (exponential backoff in QA) |
| `429` | Rate limit: wait 30 s and retry; if it keeps failing the model is skipped for the run |
| `404` | Model name does not exist for your key: skipped (fix `GEMINI_MODELS`) |
| `400 / 401 / 403` | Bad request or key |
| Quota finished | Unfinished articles stay pending and continue on the next run |

Per-minute limits (RPM, TPM) reset on a rolling 60 seconds. The daily limit (RPD) resets at midnight Pacific time (about 1 PM in Pakistan).

---

## Troubleshooting

| Problem | Cause and fix |
|---|---|
| "No quiz is available today." | No quiz exists yet for today's articles. Run `cd src && python -m news_quiz_app.main` and wait for the quiz step |
| Page looks old after an update | Browser cache: press `Ctrl+Shift+R` |
| Summary or News Assistant unavailable | Check `GEMINI_API_KEY`, `CHROMA_PATH` and that Ollama is running; see the uvicorn terminal |
| Answers show `Source: tribune.com.pk` instead of a full URL | Old embeddings. Run `DELETE FROM article_stages WHERE stage='embed';`, delete the Chroma folder and run the embed step again |
| `404` from Gemini | Wrong model name. Run `python scripts/list_models.py` and fix `GEMINI_MODELS` |
| Local LLM is slow | Ollama runs on CPU (no NVIDIA GPU). Use `llama3.2:3b` or `llama3.2:1b` |
| `Warning: unauthenticated requests to the HF Hub` | Harmless. Set `HF_HUB_OFFLINE=1` after the first download |

---

## Tests

```bash
uv run pytest
uv run ruff check src tests
```

---

## Tech stack

Python 3.10, uv, requests, newspaper3k, APScheduler, Ollama (Llama 3 / Llama 3.2), Google Gemini API (`google-genai`),
ChromaDB, transformers + torch (reranker), FastAPI, MySQL, pytest, ruff, mypy.