"""Old name, kept so old commands still work. The code lives in generate_quizzes.py."""
from news_quiz_app.generator.generate_quizzes import *  # noqa: F401,F403
from news_quiz_app.generator.generate_quizzes import main

if __name__ == "__main__":
    raise SystemExit(main())
