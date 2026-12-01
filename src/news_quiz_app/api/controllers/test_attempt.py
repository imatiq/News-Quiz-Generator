from news_quiz_app.api.controllers.quizz_attempts import (
    get_connection, get_questions, attempt_quiz,
)


def main():
    conn = get_connection()
    cur = conn.cursor()
    try:
        questions = get_questions(cur, limit=5)
        answers = [
            {"quiz_id": q["quiz_id"], "option_id": q["options"][0]["option_id"], "time_taken_sec": 5}
            for q in questions
        ]
        result = attempt_quiz(cur, user_id=1, answers=answers)
        conn.commit()
        print(result)
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()