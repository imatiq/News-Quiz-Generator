"""
Step 1: verify articles + assign category using Gemini Decision 1 (Decisions API).

Per article, ONE call with 2 questions (zero output tokens, calibrated probabilities):
  - is_news  (yes/no)  : usable news with enough facts for quiz questions?
  - category (choice)  : political / current / international / other

Reads   : articles that finished classification (table pipeline_articles)
Writes  : valid articles to the `articles` table, final category to pipeline_articles
Tracks  : table article_stages, stage 'verify'

Setup:
    uv add httpx python-dotenv     (calls the REST endpoint directly, so the google-genai version does not matter)
    .env:
        GEMINI_API_KEY=your-key
        GEMINI_DECISION_MODEL=gemini-decision-1   (optional, this is the default)

Run:
    python -m news_quiz_app.classifier.verify_categories
"""

import os
import time
from types import SimpleNamespace

import httpx
from dotenv import find_dotenv, load_dotenv
from news_quiz_app.config.db_config import _conn
from news_quiz_app.storage import tracking
from news_quiz_app.storage.save_quizzes import save_article

load_dotenv(find_dotenv())

DECISION_MODEL = os.getenv("GEMINI_DECISION_MODEL", "gemini-decision-1")
VERIFY_CHARS = 2000  # title + start of article text sent to the model
SLEEP_BETWEEN_CALLS = 0.5  # keeps usage well under the RPM / TPM limits

NEWS_MIN_PROB = 0.70  # P(valid news) must be at least this
CATEGORY_MIN_CONF = 0.50  # confidence of the chosen category must be at least this

# choice keys -> final category names (the API sorts keys alphabetically; that is fine)
CATEGORY_MAP = {
    "political_affairs": "Political Affairs",
    "current_affairs": "Current Affairs",
    "international_affairs": "International Affairs",
}

QUESTIONS = {
    "is_news": {
        "type": "noul",
        "instructions": (
            "Is this a genuine news or analysis article with enough concrete facts "
            "(names, numbers, dates, decisions) to write quiz questions from?"
        ),
        "criteria": {
            "true_description": "Real news or analysis article with clear factual content.",
            "false_description": (
                "Advertisement, entertainment, sports, lifestyle, navigation text, boilerplate, "
                "or too little factual content."
            ),
        },
    },
    "category": {
        "type": "choice",
        "instructions": "Which category best fits this news article, judging by its content?",
        "criteria": {
            "political_affairs": (
                "Government, parliament, parties, elections, politicians, policies, political court cases."
            ),
            "current_affairs": (
                "Important ongoing Pakistan domestic events: economy, security, social issues, "
                "disasters, public affairs."
            ),
            "international_affairs": (
                "Foreign relations, other countries, global organisations, wars, treaties, world events."
            ),
            "other": "Fits none of the above categories.",
        },
    },
}


class QuotaExhausted(Exception):
    """Raised when the Decisions API quota is used up (retries did not help)."""


class ApiError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(f"HTTP {code}: {message}")
        self.code = code


class DecisionClient:
    """Calls POST /v1beta/decisions directly over REST (no SDK version needed), with retries."""

    URL = "https://generativelanguage.googleapis.com/v1beta/decisions"

    def __init__(self, api_key: str | None = None, model: str = DECISION_MODEL, max_tries: int = 3):
        self.key = api_key or os.getenv("GEMINI_API_KEY")
        if not self.key:
            raise RuntimeError("Gemini API key missing. Set GEMINI_API_KEY in .env or pass api_key=...")
        self.model = model
        self.max_tries = max_tries
        self.http = httpx.Client(timeout=60)

    def _post(self, text: str, questions: dict) -> SimpleNamespace:
        resp = self.http.post(
            self.URL,
            headers={"x-goog-api-key": self.key, "Content-Type": "application/json"},
            json={"model": self.model, "input": text, "questions": questions},
        )
        if resp.status_code >= 400:
            raise ApiError(resp.status_code, resp.text[:300])
        answers = {k: SimpleNamespace(**v) for k, v in resp.json()["answers"].items()}
        return SimpleNamespace(answers=answers)

    def decide(self, text: str, questions: dict):
        for attempt in range(self.max_tries):
            last_try = attempt == self.max_tries - 1
            try:
                return self._post(text, questions)
            except Exception as e:
                code = getattr(e, "code", None)
                print(f"[{self.model}] attempt {attempt + 1}/{self.max_tries} failed: {type(e).__name__} ({code}) {e}")
                if code in (401, 403, 404):
                    raise  # wrong key / model name: retrying will not help
                if code == 400:
                    raise ValueError(f"request rejected (400): {e}") from e  # e.g. safety block, skip article
                if code == 429:
                    if last_try:
                        raise QuotaExhausted("Decisions API quota exhausted") from e
                    time.sleep(30)  # RPM resets within a minute
                    continue
                if last_try:
                    raise
                time.sleep(10 if code == 503 else 3)


class ArticleVerifier:
    """Verifies one article at a time: valid news? which category?"""

    def __init__(self, client: DecisionClient, max_chars: int = VERIFY_CHARS):
        self.client = client
        self.max_chars = max_chars
        self.reasons: dict = {}  # article_id -> reason (for logs)

    def verify(self, article: dict) -> str | None:
        """Returns the final category, or None if the article should be ignored."""
        aid = article["id"]
        text = (article.get("content") or "").strip()[: self.max_chars]
        if not text:
            self.reasons[aid] = "empty content"
            return None

        payload = f"Title: {article.get('title', '')}\n\n{text}"
        try:
            result = self.client.decide(payload, QUESTIONS)
        except ValueError as e:
            self.reasons[aid] = str(e)
            return None

        news = result.answers["is_news"]
        cat = result.answers["category"]

        if news.noul < NEWS_MIN_PROB:
            self.reasons[aid] = f"not usable news (P={news.noul:.2f})"
            return None
        category = CATEGORY_MAP.get(cat.choice)
        if category is None:
            self.reasons[aid] = f"category 'other' (conf={cat.confidence:.2f})"
            return None
        if cat.confidence < CATEGORY_MIN_CONF:
            self.reasons[aid] = f"low category confidence ({cat.choice} {cat.confidence:.2f})"
            return None

        self.reasons[aid] = f"news P={news.noul:.2f}, {cat.choice} conf={cat.confidence:.2f}"
        return category


# ======================================================================
# Orchestration
# ======================================================================
def run_verifier() -> list[dict]:
    articles = tracking.pending("verify")
    if not articles:
        print("No new articles")
        return []

    verifier = ArticleVerifier(DecisionClient())
    print(f"Verifying {len(articles)} articles with {DECISION_MODEL}")
    verified = []
    for article in articles:
        aid = article["id"]
        try:
            category = verifier.verify(article)
            if category:
                with _conn() as conn:  # idempotent: same url/content returns the old row
                    save_article(
                        conn.cursor(buffered=True),
                        url=article["source_url"],
                        title=article["title"],
                        content=article["content"].strip(),
                        slug=category,
                        published_at=article["publish_date"],
                    )
                tracking.set_final_category(aid, category)
                tracking.mark(aid, "verify", "done", verifier.reasons[aid])
                verified.append({**article, "category": category})
                print(f"{aid} valid ({category}) | {verifier.reasons[aid]}")
            else:
                tracking.mark(aid, "verify", "skipped", verifier.reasons.get(aid))
                print(f"{aid} skip: {verifier.reasons.get(aid)}")
        except QuotaExhausted:
            print("Quota's exhausted, run it again tomorrow (progress is saved).")
            break
        except httpx.TransportError:
            raise  # network problem: nothing is wrong with the article
        except Exception as e:
            if getattr(e, "code", None) in (401, 403, 404):
                raise  # wrong key / model name
            tracking.mark(aid, "verify", "failed", f"{type(e).__name__}: {e}")
            print(f"{aid} failed: {e}")
        time.sleep(SLEEP_BETWEEN_CALLS)
    return verified


if __name__ == "__main__":
    print(f"Done: {len(run_verifier())} articles verified")
