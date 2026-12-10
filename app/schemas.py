from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator


ALLOWED_INTERESTS = [
    "технологии",
    "наука",
    "бизнес",
    "спорт",
    "культура",
    "здоровье",
    "путешествия",
    "игры",
    "политика",
    "экономика",
]


class ProfileIn(BaseModel):
    name: str = Field(default="Гость", min_length=1, max_length=120)
    birth_date: date
    interests: list[str] = Field(default_factory=list)

    @field_validator("birth_date")
    @classmethod
    def validate_birth_date(cls, value: date) -> date:
        today = date.today()
        if value > today:
            raise ValueError("Дата рождения не может быть в будущем")
        if value.year < 1900:
            raise ValueError("Дата рождения слишком ранняя")
        age = today.year - value.year - (
            (today.month, today.day) < (value.month, value.day)
        )
        if age > 120:
            raise ValueError("Проверьте дату рождения: возраст больше 120 лет")
        return value

    @field_validator("interests")
    @classmethod
    def normalize_interests(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in value:
            tag = item.strip().lower()
            if tag and tag not in cleaned:
                cleaned.append(tag)
        return cleaned


class ProfileOut(BaseModel):
    name: str
    birth_date: date
    interests: list[str]
    age: int
    zodiac: str
    zodiac_emoji: str


class HabitIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class HabitOut(BaseModel):
    id: int
    title: str
    done_today: bool = False
    done_on_day: bool = False
    streak: int = 0
    history_count: int = 0


class HabitToggleIn(BaseModel):
    day: date
    done: bool = True


class AdaptationState(BaseModel):
    weights: dict[str, float]
    positive_votes: dict[str, int]
    negative_votes: dict[str, int]
    feedback_count: int
    initial_weight: float = 1.0
    rules: list[str]


class NewsItemOut(BaseModel):
    id: str
    title: str
    source: str
    link: str
    published: str | None = None
    summary: str = ""
    tags: list[str] = Field(default_factory=list)
    score: float = 0.0
    reasons: list[str] = Field(default_factory=list)
    is_real: bool = True
    feedback: str | None = None


class NewsFeedOut(BaseModel):
    items: list[NewsItemOut]
    source_status: str
    source_message: str
    adaptation_snapshot: AdaptationState
    ranking_explained: bool = True


class FeedbackIn(BaseModel):
    article_id: str
    title: str
    tags: list[str] = Field(default_factory=list)
    verdict: str

    @field_validator("verdict")
    @classmethod
    def check_verdict(cls, value: str) -> str:
        if value not in {"interested", "not_interested"}:
            raise ValueError("verdict must be interested or not_interested")
        return value


class EntertainmentBundle(BaseModel):
    day: date
    disclaimer: str
    affirmation: dict[str, Any]
    horoscope: dict[str, Any]
    tarot: dict[str, Any] | None = None
    dice: dict[str, Any] | None = None
    rules: dict[str, str]


class DayStateOut(BaseModel):
    day: date
    habits: list[HabitOut]
    entertainment: EntertainmentBundle


class MetaOut(BaseModel):
    allowed_interests: list[str]
    adaptation_rules: list[str]
    entertainment_rules: dict[str, str]
    storage: str
