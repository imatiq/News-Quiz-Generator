from pydantic import BaseModel, EmailStr, Field


class FactCreate(BaseModel):
    fact_text: str = Field(min_length=5)
    category: str                       # slug, jaise "international"
    source_url: str | None = None


class QuizCreate(BaseModel):
    category: str
    question: str = Field(min_length=5)
    options: dict[str, str]             # {"A": "...", "B": "...", "C": "...", "D": "..."}
    answer: str                         # "A" / "B" / "C" / "D"
    fact_id: int | None = None
    explanation: str | None = None


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    email: EmailStr
    password: str = Field(min_length=8)


class Answer(BaseModel):
    quiz_id: int
    option_id: int | None = None        # None = skip
    time_taken_sec: int | None = None


class Submission(BaseModel):
    user_id: int
    category: str | None = None
    answers: list[Answer]