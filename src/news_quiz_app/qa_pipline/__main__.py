"""Run:  cd src && python -m news_quiz_app.qa_pipline      (QA_DEBUG=1 shows scores)"""
from news_quiz_app.qa_pipline.pipeline import QAPipeline


def main() -> None:
    qa = QAPipeline()
    while True:
        question = input("Question (or 'exit'): ").strip()
        if not question or question.lower() in {"exit", "quit"}:
            break
        r = qa.ask(question)
        print(f"\n[{r.route}]\n{r.answer}\n")
        for w in r.warnings:
            print(f"WARNING: {w}")


if __name__ == "__main__":
    main()
