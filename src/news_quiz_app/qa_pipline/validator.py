"""Step 9 - Answer validator: every URL in the answer must exist in the context."""
from __future__ import annotations

import re

RE_URL = re.compile(r"https?://[^\s)\]>\"']+")


def find_unknown_urls(answer: str, allowed_urls: list[str]) -> list[str]:
    allowed = set(allowed_urls)
    found = {u.rstrip(".,;") for u in RE_URL.findall(answer)}
    return sorted(u for u in found if u not in allowed)
