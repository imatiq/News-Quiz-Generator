"""
Step 2: generate facts + one MCQ per fact, ONE article per call.

Reads   : verified articles (table pipeline_articles)
Writes  : MySQL facts / quizzes / quiz_options
Tracks  : table article_stages, stage 'quiz'
Only articles in the 3 relevant categories get quizzes; Ads / Irrelevant are skipped.

Run (after verify_categories.py):
    uv run python -m news_quiz_app.generator.Quizgenerator
"""

import json
import os
import random
import re
import time

from dotenv import find_dotenv, load_dotenv
from google import genai
from google.genai import types
from news_quiz_app.models import RELEVANT_CATEGORIES
from news_quiz_app.storage import tracking
from news_quiz_app.storage.save_quizzes import store_quiz

load_dotenv(find_dotenv())

# models.py names -> names used in output records and by storage.save_quizzes.CATEGORY_SLUGS
CATEGORY_DISPLAY = {
    "Political affairs of Pakistan": "Political Affairs",
    "Current affairs of Pakistan": "Current Affairs",
    "International affairs": "International Affairs",
}

MAX_CHARS = 5000  # article text sent to Gemini
SLEEP_BETWEEN_ARTICLES = 6  # 1 call/article; 15 RPM needs >= 4s gap

GENERATE_PROMPT = """You are a quiz writer for a news-based Fact/Quiz app used by students preparing for
competitive exams and by readers who want to stay informed.

From the paragraph below, extract up to {max_facts} USEFUL facts and write ONE multiple-choice question
for each fact. If the paragraph has fewer useful facts, return fewer. Quality matters more than quantity.

A fact is USEFUL only if it carries information worth remembering, such as:
- Who did, said, signed, announced or was appointed (names, designations, institutions)
- Key numbers: amounts, percentages, prices, dates, deadlines, rankings, counts
- Decisions, policies, laws, agreements, court rulings and their outcomes
- Places, organisations and countries directly involved in the event
- Cause and effect that is clearly stated (what happened and why)

A fact is NOT useful, so SKIP it, if it is:
- Trivial, obvious or generic (e.g. "a meeting was held", "officials spoke to media")
- Background filler, scene-setting or a repeated detail
- An opinion, prediction, praise, criticism or editorial language
- Too vague to test (e.g. "prices changed", "talks continued")

Rules:
- Use only facts explicitly stated in the paragraph. No outside knowledge, no guessing.
- Each fact must be one clear, self-contained sentence with the key detail (who/what/how much/when/where).
- Each question must make sense on its own without reading the paragraph. Name the subject clearly
  (never "the minister", "the company" or "this decision" without saying which one).
- Test the key detail itself: the answer should be the name, number, date, place or decision that matters.
- Exactly 4 options: 1 correct and 3 plausible but clearly wrong options of the same type
  (all names, all numbers, all places, all decisions).
- Wrong options must be believable but definitely wrong. Do not use "All of the above", "None of the above"
  or options that overlap with the correct answer.
- Numbers and dates in the options must use the same format and units as the correct answer.
- The correct answer must be one of the 4 options, written exactly the same.
- If a question would be illogical, ambiguous, or have more than one correct option, SKIP it.
- If the paragraph has no useful facts, return {{"items": []}}.

Category: {category}
Paragraph: {paragraph}

Reply ONLY with JSON in this format:
{{"items": [
  {{"fact": "<one-sentence fact>",
    "question": "<question>",
    "options": ["<opt1>", "<opt2>", "<opt3>", "<opt4>"],
    "correct_answer": "<exact text of the correct option>"}}
]}}"""


class AllModelsExhausted(Exception):
    """Every model is out of quota or temporarily unavailable: stop the run, resume later."""


class ArticleSkipped(Exception):
    """This ONE article cannot be processed (bad request / unparseable output): skip it, go on."""


def load_models(override=None) -> list[str]:
    if isinstance(override, str):
        override = [override]
    if not override:
        override = os.getenv("GEMINI_MODELS", "").split(",")
    models = []
    for m in override:
        m = m.strip()
        if m and m not in models:
            models.append(m)
    if not models:
        raise RuntimeError("Models missing. Set GEMINI_MODELS in .env")
    return models


# ======================================================================
# Gemini caller for generation (model fallback, retries, quota tracking)
# ======================================================================
class GeminiJSONClient:
    def __init__(self, api_key: str | None = None, models=None, max_tries: int = 2):
        key = api_key or os.getenv("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("Gemini API key missing. Set GEMINI_API_KEY in .env or pass api_key=...")
        self.client = genai.Client(api_key=key)
        self.models = load_models(models)
        self.max_tries = max_tries
        self.exhausted: set[str] = set()  # models that are finished/unavailable for this run

    def ask(self, prompt: str):
        """Send the prompt, return parsed JSON. Falls back across models.

        Raises AllModelsExhausted  -> quota / outage: stop run, do NOT save progress.
        Raises ArticleSkipped      -> this article is bad (400 or broken JSON): skip it.
        """
        last_err = None
        bad_output = False
        for model in self.models:
            if model in self.exhausted:
                continue
            for attempt in range(self.max_tries):
                last_try = attempt == self.max_tries - 1
                try:
                    resp = self.client.models.generate_content(
                        model=model,
                        contents=prompt,
                        config=types.GenerateContentConfig(
                            temperature=0,
                            response_mime_type="application/json",
                        ),
                    )
                    if not resp.text:
                        raise ValueError("Empty response from Gemini")
                    raw = re.sub(r"^```(?:json)?|```$", "", resp.text.strip(), flags=re.MULTILINE).strip()
                    return json.loads(raw)
                except ValueError as e:  # empty text or json.JSONDecodeError (a ValueError subclass)
                    last_err, bad_output = e, True
                    print(f"[{model}] attempt {attempt + 1}/{self.max_tries} bad output: {e}")
                except Exception as e:
                    last_err = e
                    code = getattr(e, "code", None)
                    print(f"[{model}] attempt {attempt + 1}/{self.max_tries} failed: {type(e).__name__} ({code})")
                    if code == 400:  # e.g. safety block for THIS article
                        raise ArticleSkipped(f"request rejected (400): {e}") from e
                    if code in (401, 403):
                        raise  # wrong key: nothing will work, crash loudly
                    if code == 404:  # wrong model name
                        self.exhausted.add(model)
                        break
                    if code == 429:
                        # Could be per-minute (RPM) or per-day (RPD) limit.
                        if last_try:
                            self.exhausted.add(model)  # still limited after waiting: treat as daily
                            break
                        time.sleep(60)  # RPM resets within a minute
                        continue
                    if not last_try:
                        time.sleep(20 if code == 503 else 10)
        if bad_output and not self.exhausted.issuperset(self.models):
            raise ArticleSkipped(f"model returned unusable output: {last_err}") from last_err
        raise AllModelsExhausted(f"No model available. Exhausted: {sorted(self.exhausted)}") from last_err


# ======================================================================
# Quiz generation
# ======================================================================
class QuizGenerator:
    """Generates facts + MCQs for an already classified article."""

    LETTERS = ["A", "B", "C", "D"]

    def __init__(self, llm: GeminiJSONClient, max_facts: int = 5):
        self.llm = llm
        self.max_facts = max_facts

    def generate(self, category: str, paragraph: str) -> list[dict]:
        """Returns a list of valid {"fact", "qN"} items (empty list if none)."""
        data = self.llm.ask(
            GENERATE_PROMPT.format(max_facts=self.max_facts, category=category, paragraph=paragraph)
        )
        raw_items = data.get("items", []) if isinstance(data, dict) else []

        quiz_and_fact = []
        for raw in raw_items:
            built = self._build_item(len(quiz_and_fact) + 1, raw)
            if built:
                quiz_and_fact.append(built)
        return quiz_and_fact

    def _build_item(self, number: int, raw) -> dict | None:
        if not isinstance(raw, dict):
            return None
        try:
            fact = str(raw["fact"]).strip()
            question = str(raw["question"]).strip()
            options = [str(o).strip() for o in raw["options"]]
            correct = str(raw["correct_answer"]).strip()
        except (KeyError, TypeError):
            return None

        # 4 non-empty, unique options and a correct answer that is one of them
        if not fact or not question or len(options) != 4:
            return None
        if any(not o for o in options) or len({o.lower() for o in options}) != 4:
            return None
        # Gemini sometimes changes case/spacing of the answer: match case-insensitively
        match = next((o for o in options if o.casefold() == correct.casefold()), None)
        if match is None:
            return None

        random.shuffle(options)  # correct answer should not always sit at the same position
        letter_map = dict(zip(self.LETTERS, options, strict=True))
        correct_letter = next(letter for letter, o in letter_map.items() if o == match)

        return {
            "fact": fact,
            f"q{number}": {
                "question": question,
                "Options": letter_map,
                "Ans": correct_letter,
            },
        }


def build_record(article: dict, quiz_and_fact: list[dict]) -> dict:
    published = article.get("publish_date") or article.get("date")
    return {
        "id": article["id"],
        "category": CATEGORY_DISPLAY.get(article["category"], article["category"]),
        "title": article.get("title", ""),
        "source_url": article.get("source_url", ""),
        "content": article.get("content", ""),
        # MySQL DATETIME: "2026-12-10 08:00:00+00:00" -> "2026-12-10 08:00:00"
        "date": str(published)[:19].replace("T", " ") if published else None,
        "QuizAndFact": quiz_and_fact,
    }


# ======================================================================
# Orchestration: ONE verified article at a time
# ======================================================================
def run_generator(generator: QuizGenerator | None = None) -> list[dict]:
    articles = tracking.pending("quiz")
    if not articles:
        print("No new verified articles")
        return []

    generator = generator or QuizGenerator(GeminiJSONClient())
    results = []
    for i, article in enumerate(articles):
        aid = article["id"]
        category = article["final_category"] or article["category"]
        if category not in RELEVANT_CATEGORIES:  # Ads / Irrelevant: quiz nahi banta
            tracking.mark(aid, "quiz", "skipped", f"category {category}")
            continue
        print(f"{aid} generating ({category})")
        time.sleep(2)
        paragraph = article["content"].strip()[:MAX_CHARS]

        try:
            quiz_and_fact = generator.generate(category, paragraph)
        except AllModelsExhausted:
            print("Saare models ka quota khatam, kal dobara chalao")
            break  # article pending rehta hai
        except ArticleSkipped as e:
            print(f"  skip article {aid}: {e}")
            tracking.mark(aid, "quiz", "skipped", str(e))
            continue

        if quiz_and_fact:
            record = build_record({**article, "category": category}, quiz_and_fact)
            try:
                store_quiz(record)
            except Exception as e:  # agli run retry karegi
                print(f"  DB FAILED for article {aid}: {type(e).__name__}: {e}")
                tracking.mark(aid, "quiz", "failed", f"{type(e).__name__}: {e}")
                continue
            results.append(record)
            tracking.mark(aid, "quiz", "done", f"{len(quiz_and_fact)} quiz(zes)")
            print(f"  saved {len(quiz_and_fact)} quiz(zes)")
            time.sleep(5)
        else:
            print("  skip: no valid MCQs")
            tracking.mark(aid, "quiz", "skipped", "no valid MCQs")
        if i < len(articles) - 1:
            time.sleep(SLEEP_BETWEEN_ARTICLES)
    return results


if __name__ == "__main__":
    print(f"Done: {len(run_generator())} articles with quizzes")
