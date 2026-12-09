"""Accuracy test for TitleClassifier. Category names come from your models.py.

    uv run python scripts/test_classifier.py
    uv run python scripts/test_classifier.py --csv labeled.csv   # columns: title,expected   (alternatives: "a|b")
Requires `ollama serve` running and the model pulled.
"""
import argparse
import csv
import time
from collections import defaultdict

from news_quiz_app.classifier.title_classifier import ADS, CUR, INTL, IRR, POL, TitleClassifier
from news_quiz_app.models import ALL_CATEGORIES, RELEVANT_CATEGORIES

# expected may be one label or a tuple of acceptable labels (for genuinely ambiguous headlines)
SAMPLES = [
    ("National Assembly passes budget amid opposition walkout", POL),
    ("PTI announces nationwide protest movement", POL),
    ("Senate committee summons interior minister over bill", POL),
    ("PM Shehbaz meets coalition partners to finalise reforms", POL),
    ("Supreme Court reserves verdict in election petition", (POL, CUR)),  # ambiguous
    ("SBP keeps policy rate unchanged", CUR),
    ("Heavy rains lash Gilgit-Baltistan, roads blocked", CUR),
    ("Karachi police arrest suspects in street crime crackdown", CUR),
    ("Petrol price cut by Rs5 per litre", CUR),
    ("Wheat flour price drops in Punjab markets", CUR),
    ("US and China hold trade talks in Geneva", INTL),
    ("UN Security Council debates Gaza ceasefire resolution", INTL),
    ("Pakistan, Iran agree to boost border trade", INTL),
    ("EU leaders meet to discuss Ukraine aid", INTL),
    ("Saudi crown prince visits Islamabad", INTL),
    ("Buy one get one free on all mobile phones this Eid", ADS),
    ("Sponsored: Get 50% off your first online order", ADS),
    ("Apply now for zero-percent instalment car financing", ADS),
    ("Babar Azam hits century in third ODI", IRR),
    ("Lollywood actress announces new drama serial", IRR),
    ("Five tips for a healthier winter diet", IRR),
    ("Weather: Lahore to remain cold and foggy", (IRR, CUR)),  # ambiguous
]


def load(path):
    if not path:
        return SAMPLES
    with open(path, newline="", encoding="utf-8") as f:
        return [(r["title"], tuple(r["expected"].split("|"))) for r in csv.DictReader(f)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv")
    ap.add_argument("--min-accuracy", type=float, default=0.8)
    args = ap.parse_args()

    print("Categories in use:", ALL_CATEGORIES)
    clf = TitleClassifier()
    rows, per_cat = [], defaultdict(lambda: [0, 0])
    for title, expected in load(args.csv):
        accept = (expected,) if isinstance(expected, str) else tuple(expected)
        t0 = time.perf_counter()
        res = clf.classify(title)
        dt = time.perf_counter() - t0
        ok = res.category in accept
        per_cat[accept[0]][0] += ok
        per_cat[accept[0]][1] += 1
        rows.append((title, "|".join(accept), res.category, res.confidence, dt, ok, accept))

    print(f"\n{'OK':<3} {'Conf':<5} {'Sec':<5} {'Expected':<30} {'Got':<28} Title")
    for title, exp, got, conf, dt, ok, _ in rows:
        print(f"{'Y' if ok else 'N':<3} {conf:<5.2f} {dt:<5.1f} {exp[:29]:<30} {got:<28} {title[:55]}")

    n_ok = sum(r[5] for r in rows)
    dropped = sum(1 for r in rows if r[6][0] in RELEVANT_CATEGORIES and r[2] not in RELEVANT_CATEGORIES)
    leaked = sum(1 for r in rows if r[6][0] not in RELEVANT_CATEGORIES and r[2] in RELEVANT_CATEGORIES)
    print("\nPer category (first expected label):")
    for cat, (ok, n) in per_cat.items():
        print(f"  {cat:<30} {ok}/{n}")
    print(f"\nAccuracy: {n_ok}/{len(rows)} = {n_ok / len(rows):.0%}")
    print(f"Avg latency: {sum(r[4] for r in rows) / len(rows):.1f}s")
    print(f"Relevant news wrongly dropped: {dropped} | Junk wrongly kept: {leaked}")
    raise SystemExit(0 if n_ok / len(rows) >= args.min_accuracy else 1)


if __name__ == "__main__":
    main()