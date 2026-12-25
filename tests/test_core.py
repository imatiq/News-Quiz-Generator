from news_quiz_app.api.controllers.user_controller import hash_password, verify_password
from news_quiz_app.embeddings.chunker import chunk_text
from news_quiz_app.generator.Quizgenerator import QuizGenerator
from news_quiz_app.qa_pipline.query_processor import process_query


def test_password_hashing():
    stored = hash_password("password123")
    assert verify_password("password123", stored)
    assert not verify_password("wrong-password", stored)


def test_chunking_keeps_all_words():
    words = [f"w{i}" for i in range(1000)]
    chunks = chunk_text(" ".join(words))
    assert len(chunks) > 1
    assert set(" ".join(chunks).split()) == set(words)


def test_mcq_is_built_with_correct_answer():
    item = QuizGenerator(llm=None)._build_item(1, {
        "fact": "Islamabad is the capital.",
        "question": "What is the capital?",
        "options": ["Lahore", "Islamabad", "Karachi", "Quetta"],
        "correct_answer": "islamabad",
    })
    q = item["q1"]
    assert q["Options"][q["Ans"]] == "Islamabad"


def test_greeting_goes_to_local_model():
    assert process_query("hello").route == "local"


def test_news_question_goes_to_news_route():
    assert process_query("latest news about economy").route == "news"
