from datetime import datetime
from typing import Literal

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

class CategoryCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    slug: str = Field(min_length=2, max_length=100)
    quiz_eligible: bool = True


class CategoryUpdate(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=100)
    slug: str | None = Field(None, min_length=2, max_length=100)
    quiz_eligible: bool | None = None


class UserUpdate(BaseModel):
    username: str | None = Field(None, min_length=3, max_length=50)
    email: EmailStr | None = None
    password: str | None = Field(None, min_length=8)


class Login(BaseModel):
    email: EmailStr
    password: str


class ArticleCreate(BaseModel):
    url: str = Field(min_length=5, max_length=700)
    title: str = Field(min_length=3, max_length=500)
    content: str = Field(min_length=5)
    category: str
    published_at: datetime | None = None


class ArticleUpdate(BaseModel):
    title: str | None = Field(None, min_length=3, max_length=500)
    content: str | None = Field(None, min_length=5)
    category: str | None = None
    published_at: datetime | None = None


class FactUpdate(BaseModel):
    fact_text: str | None = Field(None, min_length=5)
    category: str | None = None
    source_url: str | None = Field(None, max_length=500)


class QuizUpdate(BaseModel):
    question: str | None = Field(None, min_length=5)
    explanation: str | None = None
    category: str | None = None
    status: Literal["valid", "skipped"] | None = None
    fact_id: int | None = None


class OptionsReplace(BaseModel):
    options: dict[str, str]             # exactly 4: {"A": "...", ...}
    answer: str


class OptionUpdate(BaseModel):
    text: str = Field(min_length=1, max_length=500)
