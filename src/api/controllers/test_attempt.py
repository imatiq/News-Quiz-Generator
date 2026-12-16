from api.controllers.quizz_attempts import attempt_quiz, get_questions
from config.db_config import MYSQL


def main():
    with MYSQL() as conn:
        cur = conn.cursor()
        try:
            questions = get_questions(cur, limit=5)

            answers = []
            for q in questions:
                options = q.get("options") or []
                if not options:
                    print(f"Skipping question {q.get('quiz_id')}: no options")
                    continue
                answers.append({
                    "quiz_id": q["quiz_id"],
                    "option_id": options[0]["option_id"],
                    "time_taken_sec": 5,
                })

            if not answers:
                print("No valid answers to submit")
                return

            result = attempt_quiz(cur, user_id=1, answers=answers)
            conn.commit()
            print(result)

        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()


if __name__ == "__main__":
    main()