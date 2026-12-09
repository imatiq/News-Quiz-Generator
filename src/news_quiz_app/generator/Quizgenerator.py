"""
News Quiz pipeline: verify an article, then generate facts + MCQs with Gemini.

Classes:
  GeminiJSONClient : shared Gemini caller (model fallback, retries, quota tracking)
  ArticleVerifier  : step 1, verifies ALL new articles in ONE prompt (news? category?)
  QuizGenerator    : step 2, facts + one MCQ per fact, ONE article per call

Setup:
    uv add google-genai python-dotenv
    .env:
        GEMINI_API_KEY=your-key
        GEMINI_MODELS=gemini-3.1-flash-lite,gemini-3.5-flash
"""

import json
import os
import random
import re
import time
from pathlib import Path

from dotenv import find_dotenv, load_dotenv
from google import genai
from google.genai import types

from news_quiz_app.utils import last_gen_id, save_new_gen_id

load_dotenv(find_dotenv())

ART_FILE = Path("../Files/scrapped_articles.jsonl")
VALID_CATEGORIES = ["Political Affairs", "Current Affairs", "International Affairs"]
MAX_CHARS = 5000  # article text sent to Gemini
VERIFY_SNIPPET_CHARS = 1000  # per article, in the batch verify prompt (title + start of text)
VERIFY_BATCH_MAX = 50  # safety cap: more articles than this are split into several prompts
SLEEP_BETWEEN_ARTICLES = 9  # 1 call/article, 15 RPM -> at least 4s gap

BATCH_VERIFY_PROMPT = """You are a strict news editor.
For EACH article below, decide if it is usable news and decide its correct category.

Allowed categories (use these exact names):
- Political Affairs: government, parliament, parties, elections, politicians, policies, political court cases.
- Current Affairs: important ongoing Pakistan domestic events (economy, security, social issues, disasters, public affairs).
- International Affairs: foreign relations, other countries, global organisations, wars, treaties, world events.

Steps for each article:
1. Check that it is genuine news/analysis content with enough factual content to make quiz questions.
   It must NOT be an advertisement, entertainment, sports, lifestyle, navigation text or boilerplate.
   If it fails this, set "valid" to false.
2. Pick the single best category from the three allowed categories, based on its content.
   - If the assigned category is the best fit, keep it.
   - If another allowed category fits better, use that one instead (reassign).
   - If it fits none of the three allowed categories, set "valid" to false.

Judge every article independently of the others.

Articles:
{articles}

Reply ONLY with JSON. Return exactly one result per article, using the same ids as given:
{{"results": [
  {{"id": <article id>, "valid": true or false, "category": "<one of the three allowed categories, or null if valid is false>", "reason": "<short reason>"}}
]}}"""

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
    """Raised when every configured model is out of quota or unavailable."""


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
# Shared Gemini caller (one instance is shared by both classes below,
# so the `exhausted` set is common and quota is tracked in one place)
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
        """Send the prompt, return parsed JSON. Falls back across models."""
        last_err = None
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
                except Exception as e:
                    last_err = e
                    code = getattr(e, "code", None)
                    print(f"[{model}] attempt {attempt + 1}/{self.max_tries} failed: {type(e).__name__} ({code})")
                    if code in (400, 401, 403):
                        raise  # wrong key / bad request: retrying will not help
                    if code == 404:  # wrong model name
                        self.exhausted.add(model)
                        break
                    if code == 429:
                        # Could be per-minute (RPM) or per-day (RPD) limit.
                        if last_try:
                            self.exhausted.add(model)  # still limited after waiting: treat as daily
                            break
                        time.sleep(30)  # RPM resets within a minute
                        continue
                    if not last_try:
                        time.sleep(10 if code == 503 else 3)
        raise AllModelsExhausted(f"No model available. Exhausted: {sorted(self.exhausted)}") from last_err


# ======================================================================
# Class 1: verification (MANY articles, ONE prompt)
# ======================================================================
class ArticleVerifier:
    """Verifies a whole list of articles in one Gemini call (title + start of text only)."""

    def __init__(
        self,
        llm: GeminiJSONClient,
        snippet_chars: int = VERIFY_SNIPPET_CHARS,
        batch_max: int = VERIFY_BATCH_MAX,
    ):
        self.llm = llm
        self.snippet_chars = snippet_chars
        self.batch_max = batch_max
        self.reasons: dict = {}  # article_id -> reason (for logs)

    def verify_batch(self, articles: list[dict]) -> dict:
        """Returns {article_id: final_category or None}. None means: ignore this article."""
        verdicts: dict = {}
        for i in range(0, len(articles), self.batch_max):
            verdicts.update(self._verify_chunk(articles[i:i + self.batch_max]))
        return verdicts

    def _verify_chunk(self, chunk: list[dict]) -> dict:
        verdicts = self._call(chunk)
        missing = [a for a in chunk if a["id"] not in verdicts]
        if missing:  # model skipped some articles: ask once more, only for those
            verdicts.update(self._call(missing))
        for a in chunk:
            if a["id"] not in verdicts:
                self.reasons[a["id"]] = "no verdict in response"
                verdicts[a["id"]] = None
        return verdicts

    def _call(self, articles: list[dict]) -> dict:
        block = "\n\n".join(self._format(a) for a in articles)
        data = self.llm.ask(BATCH_VERIFY_PROMPT.format(articles=block))
        results = data.get("results", []) if isinstance(data, dict) else []

        wanted = {a["id"] for a in articles}
        out = {}
        for r in results:
            if not isinstance(r, dict):
                continue
            try:
                aid = int(r.get("id"))
            except (TypeError, ValueError):
                continue
            if aid not in wanted:
                continue
            self.reasons[aid] = str(r.get("reason") or "")
            category = str(r.get("category") or "").strip()
            if r.get("valid", False) and category not in VALID_CATEGORIES:
                self.reasons[aid] = f"invalid category: {category!r}"
            out[aid] = category if (r.get("valid", False) and category in VALID_CATEGORIES) else None
        return out

    def _format(self, a: dict) -> str:
        category = (a.get("Category") or a.get("category") or "Unclassified").strip()
        text = (a.get("content") or "").strip()[: self.snippet_chars]
        return f"### ID: {a['id']}\nAssigned category: {category}\nTitle: {a.get('title', '')}\nText: {text}"


# ======================================================================
# Class 2: quiz generation
# ======================================================================
class QuizGenerator:
    """Generates facts + MCQs for an already verified article."""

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
        if correct not in options:
            return None

        random.shuffle(options)  # correct answer should not always sit at the same position
        letter_map = dict(zip(self.LETTERS, options, strict=True))
        correct_letter = next(letter for letter, o in letter_map.items() if o == correct)

        return {
            "fact": fact,
            f"q{number}": {
                "question": question,
                "Options": letter_map,
                "Ans": correct_letter,
            },
        }


# ======================================================================
# Orchestration: phase 1 = verify ALL (1 call), phase 2 = generate ONE article at a time
# ======================================================================
def build_record(article: dict, category: str, quiz_and_fact: list[dict]) -> dict:
    return {
        "id": article["id"],
        "category": category,
        "title": article.get("title", ""),
        "source_url": article.get("source_url", ""),
        "QuizAndFact": quiz_and_fact,
    }


def run_generator(art_path: Path, last_id: int = 0) -> list[dict]:
    llm = GeminiJSONClient()
    verifier = ArticleVerifier(llm)
    generator = QuizGenerator(llm)

    with art_path.open(encoding="utf-8") as f:
        articles = [json.loads(line) for line in f if line.strip()]
    new_articles = [a for a in articles if a["id"] > last_id]
    if not new_articles:
        print("No new articles")
        return []

    # ---- Phase 1: verify everything in ONE prompt
    candidates = [a for a in new_articles if (a.get("content") or "").strip()]
    print(f"Phase 1: verifying {len(candidates)} articles in one prompt")
    try:
        verdicts = verifier.verify_batch(candidates)
    except AllModelsExhausted:
        print("Saare models ka quota khatam, kal dobara chalao")
        return []  # nothing saved, next run starts from the same last_id
    print(f"  valid: {sum(1 for v in verdicts.values() if v)} / {len(candidates)}")

    # ---- Phase 2: generate quizzes one by one (in article order)
    results = []
    for article in new_articles:
        aid = article["id"]
        category = verdicts.get(aid)

        if not category:
            print(f"{aid} skip: {verifier.reasons.get(aid) or 'empty content'}")
            save_new_gen_id(aid)
            continue

        print(f"{aid} generating ({category})")
        paragraph = article["content"].strip()[:MAX_CHARS]
        try:
            quiz_and_fact = generator.generate(category, paragraph)
        except AllModelsExhausted:
            print("Saare models ka quota khatam, kal dobara chalao")
            break  # id save NAHI hogi, kal yahin se resume (verify dobara hoga)

        if quiz_and_fact:
            if quiz_and_fact:
                record = build_record(article, category, quiz_and_fact)
                results.append(record)
                print(record)  # ab asal quiz print hogi
            else:
                print("  skip: no valid MCQs")
        else:
            print("  skip: no valid MCQs")
        save_new_gen_id(aid)  # har article ke baad progress save
        time.sleep(SLEEP_BETWEEN_ARTICLES)
    return results


if __name__ == "__main__":
    out = run_generator(art_path=ART_FILE, last_id=last_gen_id())
    print(f"Done: {len(out)} quizzes generated")