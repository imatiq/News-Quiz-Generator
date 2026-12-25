from news_quiz_app.storage.save_quizzes import get_category_id


def get_questions(cur, slug: str | None = None, limit: int = 10) -> list[dict]:
    """Random valid quizzes options ke saath (is_correct bahar nahi bhejta)."""
    sql = "SELECT q.id, q.question FROM quizzes q WHERE q.status = 'valid'"
    params: list = []
    if slug:
        sql += " AND q.category_id = %s"
        params.append(get_category_id(cur, slug))
    sql += " ORDER BY RAND() LIMIT %s"
    params.append(limit)

    cur.execute(sql, params)
    questions = [{"quiz_id": qid, "question": text, "options": []} for qid, text in cur.fetchall()]

    for q in questions:
        cur.execute(
            "SELECT id, label, text FROM quiz_options WHERE quiz_id = %s ORDER BY label",
            (q["quiz_id"],),
        )
        q["options"] = [{"option_id": i, "label": l, "text": t} for i, l, t in cur.fetchall()]
    return questions


def attempt_quiz(cur, user_id: int, answers: list[dict], slug: str | None = None) -> dict:
    """Ek quiz attempt save karta hai aur result wapas deta hai.

    answers = [{"quiz_id": 5, "option_id": 18, "time_taken_sec": 7}, ...]
    (option_id None ho to sawal skip mana jayega, galat ginega)
    """
    if not answers:
        raise ValueError("No answers submitted")

    quiz_ids = [a["quiz_id"] for a in answers]
    if len(set(quiz_ids)) != len(quiz_ids):
        raise ValueError("Same quiz answered twice in one attempt")

    cur.execute("SELECT id FROM users WHERE id = %s", (user_id,))
    if cur.fetchone() is None:
        raise ValueError(f"User {user_id} not found")

    marks = ",".join(["%s"] * len(quiz_ids))
    cur.execute(f"SELECT id FROM quizzes WHERE id IN ({marks})", quiz_ids)
    missing = set(quiz_ids) - {row[0] for row in cur.fetchall()}
    if missing:
        raise ValueError(f"Quiz not found: {sorted(missing)}")

    # Chuney hue options ki asliyat check karein (sahi quiz ka hai ya nahi, sahi hai ya nahi)
    option_ids = [a["option_id"] for a in answers if a.get("option_id") is not None]
    options: dict[int, tuple[int, bool]] = {}
    if option_ids:
        marks = ",".join(["%s"] * len(option_ids))
        cur.execute(
            f"SELECT id, quiz_id, is_correct FROM quiz_options WHERE id IN ({marks})",
            option_ids,
        )
        options = {oid: (qid, bool(ok)) for oid, qid, ok in cur.fetchall()}

    rows = []
    score = 0
    for a in answers:
        oid = a.get("option_id")
        if oid is None:
            is_correct = False
        else:
            if oid not in options or options[oid][0] != a["quiz_id"]:
                raise ValueError(f"Option {oid} does not belong to quiz {a['quiz_id']}")
            is_correct = options[oid][1]
        score += is_correct
        rows.append((a["quiz_id"], oid, is_correct, a.get("time_taken_sec")))

    category_id = get_category_id(cur, slug) if slug else None
    cur.execute(
        "INSERT INTO quiz_attempts (user_id, category_id, total_questions, score, finished_at) "
        "VALUES (%s, %s, %s, %s, NOW())",
        (user_id, category_id, len(answers), score),
    )
    attempt_id = cur.lastrowid

    cur.executemany(
        "INSERT INTO attempt_answers "
        "(attempt_id, quiz_id, selected_option_id, is_correct, time_taken_sec) "
        "VALUES (%s, %s, %s, %s, %s)",
        [(attempt_id, *r) for r in rows],
    )

    return {
        "attempt_id": attempt_id,
        "score": score,
        "total": len(answers),
        "percentage": round(score * 100 / len(answers), 1),
    }



# conn = get_connection()
# cur = conn.cursor()
# try:
#     questions = get_questions(cur, slug="international", limit=10)
#
#     # user ke jawab (UI se aate hain), yahan pehla option chun rahe hain
#     answers = [
#         {"quiz_id": q["quiz_id"], "option_id": q["options"][2]["option_id"], "time_taken_sec": 6}
#         for q in questions
#     ]
#
#     result = attempt_quiz(cur, user_id=2, answers=answers, slug="international")
#     conn.commit()
#     print(result)   # {'attempt_id': 1, 'score': 2, 'total': 5, 'percentage': 40.0}
# except Exception:
#     conn.rollback()
#     raise
# finally:
#     cur.close()
#     conn.close()