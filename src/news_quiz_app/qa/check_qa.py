"""
Runs 10 test questions through QA.py and checks the answers against your sample articles
(ids 139, 140, 141, 142/187, 168 from tribune.com.pk, 10 Dec 2026).

A case PASSES when the answer contains at least one of its expected keywords
(or, for the "not found" case, when the model refuses). Always read the answers too: keywords are a rough check.

Run (same folder as QA.py):
    python check_qa.py
"""

import time

try:  # package layout (src/news_quiz_app/qa/...)
    try:
        from news_quiz_app.qa.QA import NOT_FOUND, AnswerModelsExhausted, EmbeddingsExhausted, NewsQA
    except ImportError:  # file saved in lower case
        from news_quiz_app.qa.qa import NOT_FOUND, AnswerModelsExhausted, EmbeddingsExhausted, NewsQA
except ImportError:  # same-folder layout
    try:
        from news_quiz_app.qa.QA import NOT_FOUND, AnswerModelsExhausted, EmbeddingsExhausted, NewsQA
    except ImportError:
        from news_quiz_app.qa.QA import NOT_FOUND, AnswerModelsExhausted, EmbeddingsExhausted, NewsQA

# (question, expected keywords: any one is enough, what it tests)
CASES = [
    ("What was the vote count on Al Green's resolution to impeach Trump?",
     ["232", "149"], "numbers, article 139"),
    ("What interest rate range did the Federal Reserve set on Wednesday?",
     ["4.00", "4.25"], "numbers, article 140"),
    ("Has JD Vance decided whether he will run for president in 2028?",
     ["not decided", "hasn't decided", "has not decided", "don't know", "new year"], "yes/no style, article 141"),
    ("What did Abbas Araghchi say about US hegemony in the region?",
     ["ended", "end", "once and for all"], "quote paraphrase, article 142/187"),
    ("How much are the liabilities of PIA Holding Company?",
     ["817"], "numbers, article 168"),
    ("Who headed the Cabinet Committee on State-Owned Enterprises meeting?",
     ["aurangzeb"], "who question, article 168"),
    ("What does the Democrats' NDAA amendment on Iran propose?",
     ["prohibit", "restrict", "funds", "funding"], "multi-point answer, article 142/187"),
    ("PIA group ko ek board ke neeche kyun laya ja raha hai?",
     ["board", "consolidat", "cost", "loss", "losses"], "Roman Urdu question"),
    ("Give me a summary of the latest news",
     ["trump", "pia", "fed", "iran"], "latest/summary mode"),
    ("Who won the FIFA World Cup?",
     [NOT_FOUND.lower()], "must refuse (not in the articles)"),
]


def main() -> None:
    qa = NewsQA()
    rows, passed = [], 0
    for i, (question, keywords, what) in enumerate(CASES, 1):
        try:
            result = qa.ask(question)
        except (EmbeddingsExhausted, AnswerModelsExhausted):
            print("Quota khatam, baqi tests kal chalao.")
            break
        answer = result["answer"].lower()
        ok = any(k.lower() in answer for k in keywords)
        passed += ok
        titles = "; ".join(dict.fromkeys(h["title"][:35] for h in result["sources"])) or "-"
        rows.append((i, "PASS" if ok else "FAIL", what, titles))
        print(f"\n[{i}] {question}\n{result['answer']}\n-> {'PASS' if ok else 'FAIL'} | {result.get('note', '')}")
        time.sleep(2)  # stay under per-minute limits

    print("\n| # | Result | Tests | Sources used |\n|---|---|---|---|")
    for i, res, what, titles in rows:
        print(f"| {i} | {res} | {what} | {titles} |")
    print(f"\n{passed}/{len(rows)} passed")


if __name__ == "__main__":
    main()