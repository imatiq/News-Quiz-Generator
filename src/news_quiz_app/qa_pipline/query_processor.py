"""Step 2 - Process: clean the query, pick the route (news / local), extract date + category."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4, "april": 4,
    "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9, "oct": 10, "october": 10, "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}
_MON = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"

RE_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
RE_DAY_MON = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+{_MON}\b(?:,?\s+(\d{{4}}))?", re.I)
RE_MON_DAY = re.compile(rf"\b{_MON}\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?:,?\s+(\d{{4}}))?", re.I)
RE_TODAY = re.compile(r"\b(today(?:'?s)?|aaj|aj)\b", re.I)
RE_YESTERDAY = re.compile(r"\b(yesterday|kal|kl)\b", re.I)

# Only EXPLICIT category words filter results (a wrong guess would hide good articles).
CATEGORY_WORDS = {
    "Political Affairs": re.compile(r"\b(political affairs|politics|siasat|siyasat)\b", re.I),
    "Current Affairs": re.compile(r"\bcurrent affairs\b", re.I),
    "International Affairs": re.compile(r"\b(international affairs|international news|world news)\b", re.I),
}

# Words that make a query a NEWS query no matter what.
NEWS_HINTS = re.compile(
    r"\b(news|khabar|khabrein|headline|report(?:ed)?|announce[ds]?|minister|government|parliament|"
    r"election|president|prime minister|army|attack|court|police|iran|israel|gaza|pakistan|"
    r"india|afghan\w*|usa|trump|balochistan|punjab|sindh|kpk|economy|budget|price)\b",
    re.I,
)
# Small talk / general-knowledge patterns -> local LLM.
GREETING = re.compile(
    r"^\s*(hi|hello|hey|salam|assalam[\w\-\s]*|aoa|good\s+(morning|evening|afternoon|night)|"
    r"how are you|thanks?|thank you|shukriya|bye|who are you|what can you do|help)\b",
    re.I,
)
GENERAL = re.compile(
    r"\b(joke|poem|recipe|translate|write (?:a |an )?(?:code|program|function|essay|story)|"
    r"python|javascript|sql|c\+\+|html|css|"
    r"pick (?:any |a |me )?(?:number|colou?r|word)|random number)\b",
    re.I,
)
# Questions addressed to the assistant itself ("who made you", "what do you know").
ABOUT_BOT = re.compile(r"\b(you|your|yourself|quizzie|tum|aap)\b", re.I)

# "latest news / summary / highlights" -> newest articles, not a similarity search.
LATEST = re.compile(r"\b(latest|recent|summary|summari[sz]e|highlights?|headlines?|top stories|what'?s new)\b", re.I)
NEWS_WORD = re.compile(r"\b(news|khabar\w*|headlines?|highlights?|updates?|stories)\b", re.I)


@dataclass
class ProcessedQuery:
    text: str
    route: str                      # "news" (sure) | "auto" (decide after retrieval) | "local"
    mode: str = "search"            # "search" | "latest"
    date_from: date | None = None
    date_to: date | None = None
    category: str | None = None


def _safe_date(y: int, m: int, d: int) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def extract_date(text: str, today: date | None = None) -> date | None:
    today = today or datetime.now(timezone.utc).date()
    if m := RE_ISO.search(text):
        return _safe_date(int(m[1]), int(m[2]), int(m[3]))
    if m := RE_DAY_MON.search(text):
        return _safe_date(int(m[3] or today.year), MONTHS[m[2].lower()], int(m[1]))
    if m := RE_MON_DAY.search(text):
        return _safe_date(int(m[3] or today.year), MONTHS[m[1].lower()], int(m[2]))
    if RE_YESTERDAY.search(text):
        return today - timedelta(days=1)
    if RE_TODAY.search(text):
        return today
    return None


def extract_category(text: str) -> str | None:
    for name, rx in CATEGORY_WORDS.items():
        if rx.search(text):
            return name
    return None


def process_query(raw: str, category: str | None = None, today: date | None = None) -> ProcessedQuery:
    text = re.sub(r"\s+", " ", raw or "").strip()
    day = extract_date(text, today)
    category = category or extract_category(text)

    strong_news = bool(category or NEWS_HINTS.search(text))
    if not strong_news and (GREETING.search(text) or GENERAL.search(text) or ABOUT_BOT.search(text)):
        route = "local"          # chit-chat / general / about the bot: never needs the news DB
    elif strong_news:
        route = "news"
    else:
        route = "auto"           # unclear: retrieval score decides (news answer or local LLM)
    mode = "latest" if (LATEST.search(text) and NEWS_WORD.search(text)) else "search"
    if mode == "latest" and route == "local":
        route = "news"
    return ProcessedQuery(text=text, route=route, mode=mode, date_from=day, date_to=day, category=category)