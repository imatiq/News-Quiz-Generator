def user_progress(cur, user_id: int) -> dict | None:
    """User ki saari attempts ka progress report. User na mile to None."""
    cur.execute("SELECT id, username FROM users WHERE id = %s", (user_id,))
    user = cur.fetchone()
    if user is None:
        return None

    cur.execute(
        "SELECT a.id, c.name, a.total_questions, a.score, a.started_at, "
        "       COALESCE(SUM(aa.selected_option_id IS NULL), 0), "
        "       COALESCE(SUM(aa.time_taken_sec), 0) "
        "FROM quiz_attempts a "
        "LEFT JOIN categories c ON c.id = a.category_id "
        "LEFT JOIN attempt_answers aa ON aa.attempt_id = a.id "
        "WHERE a.user_id = %s GROUP BY a.id, c.name ORDER BY a.id",
        (user_id,),
    )
    attempts = []
    for aid, cat, total, score, started, skipped, secs in cur.fetchall():
        skipped, secs = int(skipped), int(secs)
        attempts.append({
            "attempt_id": aid,
            "category": cat or "All categories",
            "total": total,
            "correct": score,
            "wrong": total - score - skipped,
            "skipped": skipped,
            "percentage": round(score * 100 / total, 1) if total else 0.0,
            "time_sec": secs,
            "started_at": started,
        })

    cur.execute(
        "SELECT c.name, COUNT(*), COALESCE(SUM(aa.is_correct), 0) "
        "FROM attempt_answers aa "
        "JOIN quiz_attempts a ON a.id = aa.attempt_id "
        "JOIN quizzes q ON q.id = aa.quiz_id "
        "JOIN categories c ON c.id = q.category_id "
        "WHERE a.user_id = %s GROUP BY c.id, c.name ORDER BY c.id",
        (user_id,),
    )
    by_category = [
        {"category": name, "answered": n, "correct": int(ok),
         "percentage": round(int(ok) * 100 / n, 1) if n else 0.0}
        for name, n, ok in cur.fetchall()
    ]

    total_q = sum(a["total"] for a in attempts)
    total_ok = sum(a["correct"] for a in attempts)
    pcts = [a["percentage"] for a in attempts]
    trend = round(pcts[-1] - pcts[-2], 1) if len(pcts) >= 2 else None

    return {
        "user": {"id": user[0], "username": user[1]},
        "overall": {
            "attempts": len(attempts),
            "questions": total_q,
            "correct": total_ok,
            "accuracy": round(total_ok * 100 / total_q, 1) if total_q else 0.0,
            "best": max(pcts) if pcts else 0.0,
            "average": round(sum(pcts) / len(pcts), 1) if pcts else 0.0,
            "trend": trend,
            "total_time_sec": sum(a["time_sec"] for a in attempts),
        },
        "attempts": attempts,
        "by_category": by_category,
    }



def attempt_summary(cur, attempt_id: int, user_id: int) -> dict | None:
    cur.execute(
        "SELECT total_questions, score FROM quiz_attempts WHERE id = %s AND user_id = %s",
        (attempt_id, user_id),
    )
    row = cur.fetchone()
    if row is None:
        return None
    total, score = row

    cur.execute(
        "SELECT q.question, so.text, co.text, aa.is_correct, "
        "       aa.time_taken_sec, f.fact_text, COALESCE(f.source_url, ar.url) "
        "FROM attempt_answers aa "
        "JOIN quizzes q ON q.id = aa.quiz_id "
        "LEFT JOIN quiz_options so ON so.id = aa.selected_option_id "
        "LEFT JOIN quiz_options co ON co.quiz_id = q.id AND co.is_correct = 1 "
        "LEFT JOIN facts f ON f.id = q.fact_id "
        "LEFT JOIN articles ar ON ar.id = f.article_id "
        "WHERE aa.attempt_id = %s ORDER BY aa.id",
        (attempt_id,),
    )
    details, skipped, total_time = [], 0, 0
    for question, picked, correct, ok, secs, fact, url in cur.fetchall():
        if picked is None:
            skipped += 1
        total_time += int(secs or 0)
        details.append({
            "question": question,
            "your_answer": picked,          # None agar skip kiya
            "correct_answer": correct,
            "is_correct": bool(ok),
            "fact": fact,
            "source_url": url,
        })

    return {
        "attempt_id": attempt_id,
        "total": total,
        "correct": score,
        "wrong": total - score - skipped,
        "skipped": skipped,
        "percentage": round(score * 100 / total, 1) if total else 0.0,
        "total_time_sec": total_time,
        "avg_time_sec": round(total_time / total, 1) if total else 0.0,
        "details": details,
    }