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