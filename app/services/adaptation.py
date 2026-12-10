"""Адаптация подборки новостей по интересам и отметкам пользователя.

Начальные параметры:
- вес каждого тега = 1.0
- профильные интересы получают стартовый бонус +0.35 к весу при ранжировании

Сигналы:
- «интересно» → weight += 0.25 (потолок 3.0), positive_votes += 1
- «не интересно» → weight -= 0.25 (пол 0.15), negative_votes += 1

Сброс: все веса → 1.0, счётчики голосов → 0, история feedback очищается.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from ..models import InterestWeight, NewsFeedback
from ..schemas import ALLOWED_INTERESTS

INITIAL_WEIGHT = 1.0
STEP = 0.25
MIN_WEIGHT = 0.15
MAX_WEIGHT = 3.0
PROFILE_BONUS = 0.35

ADAPTATION_RULES = [
    f"Начальный вес тега: {INITIAL_WEIGHT}.",
    f"«Интересно»: вес += {STEP} (макс. {MAX_WEIGHT}).",
    f"«Не интересно»: вес -= {STEP} (мин. {MIN_WEIGHT}).",
    f"Интересы профиля дают бонус +{PROFILE_BONUS} к скорингу совпадающих тегов.",
    "Итоговый score = сумма весов тегов новости (+ бонус профиля) + небольшой "
    "бонус свежести; порядок ленты пересчитывается после каждой отметки и смены интересов.",
    "Сброс адаптации возвращает веса к 1.0 и очищает историю отметок.",
]


def ensure_tags(db: Session, tags: list[str] | None = None) -> None:
    wanted = tags or ALLOWED_INTERESTS
    existing = {row.tag for row in db.query(InterestWeight).all()}
    for tag in wanted:
        if tag not in existing:
            db.add(InterestWeight(tag=tag, weight=INITIAL_WEIGHT))
    db.commit()


def get_weights(db: Session) -> dict[str, InterestWeight]:
    ensure_tags(db)
    return {row.tag: row for row in db.query(InterestWeight).all()}


def snapshot(db: Session) -> dict:
    weights = get_weights(db)
    feedback_count = db.query(NewsFeedback).count()
    return {
        "weights": {k: round(v.weight, 3) for k, v in sorted(weights.items())},
        "positive_votes": {k: v.positive_votes for k, v in sorted(weights.items())},
        "negative_votes": {k: v.negative_votes for k, v in sorted(weights.items())},
        "feedback_count": feedback_count,
        "initial_weight": INITIAL_WEIGHT,
        "rules": ADAPTATION_RULES,
    }


def apply_feedback(db: Session, tags: list[str], verdict: str) -> dict:
    ensure_tags(db, tags)
    rows = get_weights(db)
    for tag in tags:
        row = rows.get(tag)
        if not row:
            row = InterestWeight(tag=tag, weight=INITIAL_WEIGHT)
            db.add(row)
            db.flush()
            rows[tag] = row
        if verdict == "interested":
            row.weight = min(MAX_WEIGHT, row.weight + STEP)
            row.positive_votes += 1
        else:
            row.weight = max(MIN_WEIGHT, row.weight - STEP)
            row.negative_votes += 1
    db.commit()
    return snapshot(db)


def reset(db: Session) -> dict:
    db.query(NewsFeedback).delete()
    for row in db.query(InterestWeight).all():
        row.weight = INITIAL_WEIGHT
        row.positive_votes = 0
        row.negative_votes = 0
    db.commit()
    return snapshot(db)


def score_article(
    tags: list[str],
    profile_interests: list[str],
    weights: dict[str, InterestWeight],
    freshness: float = 0.0,
) -> tuple[float, list[str]]:
    reasons: list[str] = []
    score = 0.0
    profile_set = {t.lower() for t in profile_interests}

    if not tags:
        reasons.append("Нет тегов — базовый score 0.1")
        return 0.1 + freshness, reasons

    for tag in tags:
        w = weights.get(tag)
        weight = w.weight if w else INITIAL_WEIGHT
        score += weight
        reasons.append(f"тег «{tag}»: вес {weight:.2f}")
        if tag in profile_set:
            score += PROFILE_BONUS
            reasons.append(f"совпадение с интересом профиля «{tag}»: +{PROFILE_BONUS}")

    if freshness:
        score += freshness
        reasons.append(f"свежесть: +{freshness:.2f}")

    return score, reasons
