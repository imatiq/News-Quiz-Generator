"""
Step 4: generate facts + one MCQ per fact, ONE article per call.

Reads   : MySQL `articles` (saved by the verify step) that are newer than the saved progress
Writes  : MySQL `facts`, `quizzes`, `quiz_options` (status 'draft')
Tracks  : MySQL (highest article id with facts) + Files/last_quiz_gen_id.json (articles that gave no quiz)
Only the 3 quiz-eligible categories are read; everything else never reaches this step.

Run:
    uv run python -m news_quiz_app.generator.generate_quizzes             # saves to MySQL
    uv run python -m news_quiz_app.generator.generate_quizzes --no-save-db   # dry run, nothing saved
"""

import argparse
import json
import os
import random
import re
import time

from dotenv import find_dotenv, load_dotenv
from google import genai
from google.genai import types

from news_quiz_app.generator.get_articles import fetch_articles
from news_quiz_app.generator.last_quiz_gen_id import get_id, save_id
from news_quiz_app.models import RELEVANT_SLUGS, SLUG_NAMES

load_dotenv(find_dotenv())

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
        "article_id": article["id"],
        "id": article["id"],
        "category": article["category"],          # a DB slug: political / current-affairs-pk / international
        "title": article.get("title", ""),
        "source_url": article.get("source_url", ""),
        "date": str(published)[:19].replace("T", " ") if published else None,
        "QuizAndFact": quiz_and_fact,
    }


# ======================================================================
# Orchestration: ONE article at a time
# ======================================================================
def run_generator(
    save_db: bool = True,
    generator: QuizGenerator | None = None,
    limit: int | None = None,
) -> list[dict]:
    """Make quizzes for every new article. Returns one record per article that got quizzes.

    save_db=False is a dry run: nothing is saved and the progress does not move.
    Progress moves after every article that was handled (saved, no quiz, or skipped), so no
    article is sent to Gemini twice. It does NOT move when the quota is used up or MySQL fails:
    the next run continues from that article.
    """
    articles = fetch_articles(get_id(), limit)
    if not articles:
        print("No new articles")
        return []

    generator = generator or QuizGenerator(GeminiJSONClient())
    store_quiz = None
    if save_db:
        from news_quiz_app.storage.save_quizzes import store_quiz

    results: list[dict] = []
    for i, article in enumerate(articles):
        aid, slug = article["id"], article["category"]
        if slug not in RELEVANT_SLUGS:
            print(f"  skip article {aid}: category {slug!r} is not used for quizzes")
            if save_db:
                save_id(aid)
            continue

        paragraph = (article.get("content") or "").strip()[:MAX_CHARS]
        if not paragraph:
            print(f"  skip article {aid}: empty content")
            if save_db:
                save_id(aid)
            continue

        print(f"[{i + 1}/{len(articles)}] {aid} generating ({SLUG_NAMES[slug]})")
        try:
            quiz_and_fact = generator.generate(SLUG_NAMES[slug], paragraph)
        except AllModelsExhausted:
            print("All models are out of quota, run again later (progress is saved)")
            break  # progress NOT moved: the next run restarts at this article
        except ArticleSkipped as e:
            print(f"  skip article {aid}: {e}")
            if save_db:
                save_id(aid)  # one bad article must not block the pipeline
            continue

        if quiz_and_fact:
            record = build_record(article, quiz_and_fact)
            if store_quiz:
                try:
                    saved = store_quiz(record)
                except ValueError as e:  # problem with this record: retrying would fail the same way
                    print(f"  skip article {aid}: {e}")
                    save_id(aid)
                    continue
                except Exception as e:  # MySQL down etc.: stop, retry this article next run
                    print(f"  DB FAILED for article {aid}: {type(e).__name__}: {e}")
                    break
                if saved == 0:  # every MCQ had a bad shape
                    print(f"  skip article {aid}: no MCQ could be saved")
                    save_id(aid)
                    continue
                print(f"  DB: saved {saved} fact+quiz pair(s) for article {aid}")
            results.append(record)
        else:
            print(f"  skip article {aid}: no valid MCQs")

        if save_db:
            save_id(aid)
        if i < len(articles) - 1:
            time.sleep(SLEEP_BETWEEN_ARTICLES)
    return results


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-save-db", action="store_true", help="dry run: do not write to MySQL")
    ap.add_argument("--save-db", action="store_true", help="(default, kept for old commands)")
    ap.add_argument("--limit", type=int, default=None, help="process at most this many articles")
    args = ap.parse_args(argv)
    out = run_generator(save_db=not args.no_save_db, limit=args.limit)
    print(f"Done: {len(out)} articles with quizzes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
