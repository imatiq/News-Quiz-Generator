"""Tests for generator/ + storage/save_quizzes + main.py. They need a MySQL server (DB_HOST, DB_PORT,
DB_USER, DB_PASSWORD from .env or the environment) and use a throw-away database, dropped at the end."""
import os
import subprocess
import sys
from pathlib import Path

import mysql.connector
import pytest

from news_quiz_app import utils
from news_quiz_app.generator import generate_quizzes as gq
from news_quiz_app.generator import get_articles, last_quiz_gen_id
from news_quiz_app.models import category_slug
from news_quiz_app.storage import save_quizzes
from news_quiz_app.storage.insert_article import insert_article_in_db

ROOT = Path(__file__).resolve().parents[1]
TEST_DB = "news_quiz_test"
TABLES = ["attempt_answers", "quiz_attempts", "quiz_options", "quizzes", "facts", "articles", "users"]


def _statements(path):
    lines = [ln.split("--", 1)[0] for ln in path.read_text(encoding="utf-8").splitlines()]
    out = [s.strip() for s in "\n".join(lines).split(";") if s.strip()]
    return [s for s in out if not s.upper().startswith(("CREATE DATABASE", "USE ", "DELETE"))]


def _raw(database=None):
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"), port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER", "root"), password=os.getenv("DB_PASSWORD", ""),
        **({"database": database} if database else {}),
    )


@pytest.fixture(scope="module", autouse=True)
def test_db():
    mp = pytest.MonkeyPatch()
    try:
        conn = _raw()
    except mysql.connector.Error as e:
        pytest.skip(f"MySQL not available: {e}")
    cur = conn.cursor()
    cur.execute(f"DROP DATABASE IF EXISTS {TEST_DB}")
    cur.execute(f"CREATE DATABASE {TEST_DB} CHARACTER SET utf8mb4")
    cur.execute(f"USE {TEST_DB}")
    for stmt in _statements(ROOT / "scripts" / "schema.sql") + _statements(ROOT / "scripts" / "seed.sql"):
        cur.execute(stmt)
    conn.commit()
    mp.setenv("DB_NAME", TEST_DB)
    yield
    cur.execute(f"DROP DATABASE IF EXISTS {TEST_DB}")
    conn.close()
    mp.undo()


@pytest.fixture(autouse=True)
def clean(tmp_path, monkeypatch):
    conn = _raw(TEST_DB)
    cur = conn.cursor()
    cur.execute("SET FOREIGN_KEY_CHECKS = 0")
    for t in TABLES:
        cur.execute(f"TRUNCATE TABLE {t}")
    cur.execute("UPDATE categories SET quiz_eligible = 1")
    cur.execute("SET FOREIGN_KEY_CHECKS = 1")
    conn.commit()
    conn.close()
    monkeypatch.setattr(utils, "LQG_FILE", tmp_path / "last_quiz_gen_id.json")  # never touch the real file
    monkeypatch.setattr(gq.time, "sleep", lambda s: None)


def count(table, where="1=1"):
    conn = _raw(TEST_DB)
    cur = conn.cursor()
    cur.execute(f"SELECT COUNT(*) FROM {table} WHERE {where}")
    n = cur.fetchone()[0]
    conn.close()
    return n


def add_article(n, category="Political Affairs"):
    return insert_article_in_db({
        "category": category, "title": f"Title {n}", "content": f"Body of article {n}.",
        "source_url": f"https://tribune.com.pk/story/{n}", "publish_date": "2026-12-11 05:06:23+00:00",
    })[0]


def items(n_facts=2, tag="x"):
    return [{"fact": f"Fact {i} {tag}", f"q{i}": {"question": f"Question {i} {tag}?",
             "Options": {"A": "one", "B": "two", "C": "three", "D": "four"}, "Ans": "C"}}
            for i in range(1, n_facts + 1)]


class FakeGenerator:
    def __init__(self, behaviour=None):
        self.calls = []
        self.behaviour = behaviour or {}

    def generate(self, category, paragraph):
        self.calls.append((category, paragraph))
        action = self.behaviour.get(len(self.calls))
        if isinstance(action, Exception):
            raise action
        return items(2, tag=str(len(self.calls))) if action is None else action


# ---------------------------------------------------------------- imports / mapping
def test_importing_get_articles_has_no_side_effects():
    env = {**os.environ, "DB_HOST": "127.0.0.1", "DB_PORT": "1", "PYTHONPATH": f"{ROOT / 'src'}:{ROOT}"}
    r = subprocess.run([sys.executable, "-c", "import news_quiz_app.generator.get_articles"],
                       capture_output=True, text=True, env=env, cwd=ROOT)
    assert r.returncode == 0 and r.stdout == "" and r.stderr == ""


@pytest.mark.parametrize("name,slug", [
    ("Political Affairs", "political"), ("Political affairs of Pakistan", "political"), ("political", "political"),
    ("Current Affairs", "current-affairs-pk"), ("current-affairs-pk", "current-affairs-pk"),
    ("International Affairs", "international"),
])
def test_category_slug(name, slug):
    assert category_slug(name) == slug


@pytest.mark.parametrize("bad", ["Ads", "Irrelevant", "", None])
def test_category_slug_rejects_others(bad):
    with pytest.raises(ValueError):
        category_slug(bad)


# ---------------------------------------------------------------- articles + progress
def test_insert_article_accepts_display_name_and_is_repeatable():
    first = add_article(1)
    again = add_article(1)
    assert first == again and count("articles") == 1
    with pytest.raises(ValueError):
        add_article(2, category="Ads")


def test_fetch_articles_after_id_and_only_eligible():
    ids = [add_article(1), add_article(2, "International Affairs"), add_article(3, "Current Affairs")]
    assert [a["id"] for a in get_articles.fetch_articles(0)] == ids
    assert [a["id"] for a in get_articles.fetch_articles(ids[0])] == ids[1:]
    assert len(get_articles.fetch_articles(0, limit=1)) == 1
    conn = _raw(TEST_DB)
    conn.cursor().execute("UPDATE categories SET quiz_eligible = 0 WHERE slug = 'international'")
    conn.commit()
    conn.close()
    got = get_articles.fetch_articles(0)
    assert [a["category"] for a in got] == ["political", "current-affairs-pk"]
    assert got[0]["publish_date"] is not None and got[0]["source_url"].endswith("/1")


def test_stale_progress_file_is_ignored():
    add_article(1)
    utils.save_new_gen_id(999)  # file says 999 but only article 1 exists (tables were reset)
    assert last_quiz_gen_id.get_id() == 0


# ---------------------------------------------------------------- store_quiz
def record(article_id, category="political", quiz_and_fact=None):
    return {"article_id": article_id, "category": category, "date": "2026-12-11 05:06:23",
            "QuizAndFact": quiz_and_fact if quiz_and_fact is not None else items()}


def test_store_quiz_saves_facts_quizzes_options():
    aid = add_article(1)
    assert save_quizzes.store_quiz(record(aid)) == 2
    assert (count("facts"), count("quizzes", "status='draft'"), count("quiz_options")) == (2, 2, 8)
    assert count("quiz_options", "is_correct = 1") == 2
    assert count("facts", f"article_id = {aid}") == 2


def test_store_quiz_twice_creates_no_duplicates():
    aid = add_article(1)
    save_quizzes.store_quiz(record(aid))
    save_quizzes.store_quiz(record(aid))
    assert (count("facts"), count("quizzes"), count("quiz_options")) == (2, 2, 8)


def test_store_quiz_skips_bad_items_but_saves_good_ones():
    aid = add_article(1)
    good, bad_answer, bad_opts = items(3)
    bad_answer["q2"]["Ans"] = "Z"
    del bad_opts["q3"]["Options"]["D"]
    assert save_quizzes.store_quiz(record(aid, quiz_and_fact=[good, bad_answer, bad_opts])) == 1
    assert save_quizzes.store_quiz(record(aid, quiz_and_fact=[bad_answer, {"fact": "no question"}])) == 0
    assert count("quizzes") == 1


def test_store_quiz_is_all_or_nothing(monkeypatch):
    aid = add_article(1)
    real = save_quizzes.save_quiz_options
    calls = []

    def flaky(cur, **kw):
        calls.append(1)
        if len(calls) == 2:
            raise mysql.connector.Error("boom")
        return real(cur, **kw)

    monkeypatch.setattr(save_quizzes, "save_quiz_options", flaky)
    with pytest.raises(mysql.connector.Error):
        save_quizzes.store_quiz(record(aid))
    assert (count("facts"), count("quizzes"), count("quiz_options")) == (0, 0, 0)


def test_store_quiz_errors_for_bad_records():
    with pytest.raises(ValueError):
        save_quizzes.store_quiz(record(add_article(1), category="Ads"))
    with pytest.raises(ValueError):
        save_quizzes.store_quiz(record(12345))  # article id that does not exist


def test_store_quiz_inserts_a_new_article_only_with_content():
    rec = {"category": "International Affairs", "source_url": "https://x.pk/1", "title": "T",
           "QuizAndFact": items(1)}
    with pytest.raises(ValueError):
        save_quizzes.store_quiz(rec)          # no content: must not save an empty article
    assert count("articles") == 0
    assert save_quizzes.store_quiz({**rec, "content": "Some body"}) == 1
    assert count("articles") == 1


def test_save_quiz_options_can_change_the_answer():
    aid = add_article(1)
    save_quizzes.store_quiz(record(aid, quiz_and_fact=items(1)))
    conn = _raw(TEST_DB)
    cur = conn.cursor()
    cur.execute("SELECT id FROM quizzes")
    qid = cur.fetchone()[0]
    save_quizzes.save_quiz_options(cur, quiz_id=qid, options={"A": "a", "B": "b", "C": "c", "D": "d"}, answer="A")
    conn.commit()
    cur.execute("SELECT label FROM quiz_options WHERE quiz_id = %s AND is_correct = 1", (qid,))
    assert cur.fetchall() == [("A",)]
    conn.close()


# ---------------------------------------------------------------- run_generator
def test_run_generator_saves_everything_and_does_not_repeat():
    ids = [add_article(1), add_article(2, "Current Affairs"), add_article(3, "International Affairs")]
    gen = FakeGenerator()
    out = gq.run_generator(generator=gen)
    assert len(out) == 3
    assert [c[0] for c in gen.calls] == [
        "Political Affairs of Pakistan", "Current Affairs of Pakistan", "International Affairs"]
    assert (count("facts"), count("quizzes"), count("quiz_options")) == (6, 6, 24)
    assert last_quiz_gen_id.get_id() == ids[-1]

    again = FakeGenerator()
    assert gq.run_generator(generator=again) == [] and again.calls == []


def test_article_without_mcqs_is_not_retried():
    ids = [add_article(1), add_article(2)]
    gen = FakeGenerator({2: []})  # article 2: Gemini finds no valid MCQ
    gq.run_generator(generator=gen)
    assert count("facts", f"article_id = {ids[1]}") == 0
    assert last_quiz_gen_id.get_id() == ids[1]
    again = FakeGenerator()
    gq.run_generator(generator=again)
    assert again.calls == []


def test_article_skipped_moves_on():
    add_article(1)
    add_article(2)
    gen = FakeGenerator({1: gq.ArticleSkipped("bad")})
    out = gq.run_generator(generator=gen)
    assert len(out) == 1 and len(gen.calls) == 2


def test_quota_exhausted_stops_and_next_run_resumes_at_that_article():
    ids = [add_article(1), add_article(2), add_article(3)]
    gq.run_generator(generator=FakeGenerator({2: gq.AllModelsExhausted("quota")}))
    assert last_quiz_gen_id.get_id() == ids[0]
    nxt = FakeGenerator()
    gq.run_generator(generator=nxt)
    assert len(nxt.calls) == 2 and last_quiz_gen_id.get_id() == ids[2]


def test_database_failure_stops_without_moving_progress(monkeypatch):
    ids = [add_article(1), add_article(2)]
    real = save_quizzes.store_quiz

    def store(rec):
        if rec["article_id"] == ids[1]:
            raise mysql.connector.Error("MySQL gone away")
        return real(rec)

    monkeypatch.setattr(save_quizzes, "store_quiz", store)
    gq.run_generator(generator=FakeGenerator())
    assert last_quiz_gen_id.get_id() == ids[0]


def test_record_problem_skips_that_article_instead_of_blocking(monkeypatch):
    ids = [add_article(1), add_article(2)]
    real = save_quizzes.store_quiz

    def store(rec):
        if rec["article_id"] == ids[0]:
            raise ValueError("bad record")
        return real(rec)

    monkeypatch.setattr(save_quizzes, "store_quiz", store)
    gq.run_generator(generator=FakeGenerator())
    assert last_quiz_gen_id.get_id() == ids[1] and count("facts") == 2


def test_dry_run_saves_nothing_and_keeps_progress():
    add_article(1)
    out = gq.run_generator(save_db=False, generator=FakeGenerator())
    assert len(out) == 1 and count("facts") == 0 and last_quiz_gen_id.get_id() == 0


# ---------------------------------------------------------------- main.py
def test_main_imports_cleanly_and_runs_the_new_generator(monkeypatch):
    for name in [m for m in sys.modules if "embedd_articles" in m]:
        del sys.modules[name]
    from news_quiz_app import main
    assert not any("embedd_articles" in m for m in sys.modules), "embeddings must load inside step_embed"

    quiz_step = next(s for s in main.STEPS if s.name == "quiz")
    assert quiz_step.needs is None and quiz_step.output is None

    seen = {}
    monkeypatch.setattr(gq, "run_generator", lambda save_db=True, **kw: seen.update(save_db=save_db) or [{}, {}])
    assert main.step_quiz(main.parse_args([])) == 2 and seen["save_db"] is True
    main.step_quiz(main.parse_args(["--no-save-db"]))
    assert seen["save_db"] is False
    assert main.parse_args(["--save-db"]).save_db is True  # old command still accepted
