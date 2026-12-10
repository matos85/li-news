"""Развлекательные тексты: установка, гороскоп, Таро, кубик.

Правила повторного получения:
- Установка и гороскоп детерминированы по дате (и знаку) — меняются при смене дня.
- Таро: одна карта на выбранный день; повторный запрос в тот же день возвращает
  сохранённый результат (можно «перетянуть» только на другой день).
- Кубик: один бросок на выбранный день; повтор в тот же день показывает
  сохранённый результат.
"""

from __future__ import annotations

import hashlib
import json
import random
from datetime import date

from sqlalchemy.orm import Session

from ..models import EntertainmentLog

DISCLAIMER = (
    "Развлекательный контент. Установка, гороскоп и Таро не являются прогнозом "
    "и не заменяют профессиональные консультации."
)

AFFIRMATIONS = [
    "Сегодня я делаю маленький шаг — и этого достаточно.",
    "Я замечаю прогресс, даже если он тихий.",
    "Моё внимание — мой главный ресурс дня.",
    "Я выбираю спокойствие вместо спешки.",
    "Мне можно начинать с неидеального.",
    "Я берегу силы и распределяю их умно.",
    "Каждая привычка — голос заботы о себе.",
    "Я учусь на действиях, а не на ожиданиях.",
]

HOROSCOPE_TEMPLATES = [
    "День хорош для коротких дел и ясных формулировок. Не обещайте лишнего.",
    "Полезно пересмотреть список задач и оставить только важное.",
    "Лёгкий день для общения: задавайте вопросы и слушайте ответы.",
    "Энергия лучше идёт на привычки, которые вы уже начали.",
    "Стоит отложить спор и сначала собрать факты.",
    "Удачный момент для обучения или короткой практики.",
    "День мягких договорённостей: фиксируйте детали письменно.",
]

TAROT_CARDS = [
    ("Шут", "Новый старт и лёгкость без лишнего плана."),
    ("Маг", "Есть инструменты — пора действовать точечно."),
    ("Жрица", "Прислушайтесь к интуиции, не спешите с выводами."),
    ("Императрица", "Забота о себе и окружении принесёт плоды."),
    ("Император", "Порядок и рамки помогут удержать результат."),
    ("Иерофант", "Опора на проверенные правила и наставничество."),
    ("Влюблённые", "Выбор между вариантами — смотрите на ценности."),
    ("Колесница", "Движение вперёд при ясной цели."),
    ("Сила", "Мягкая настойчивость сильнее давления."),
    ("Отшельник", "Пауза для ясности лучше шумных советов."),
    ("Колесо Фортуны", "Перемены уже идут — ловите удобный момент."),
    ("Справедливость", "Честный обмен и баланс ожиданий."),
    ("Повешенный", "Смена угла зрения откроет решение."),
    ("Смерть", "Завершение этапа, чтобы освободить место новому."),
    ("Умеренность", "Смешивайте темп: не всё сразу."),
    ("Дьявол", "Проверьте, что держит вас по привычке."),
    ("Башня", "Резкая ясность: лучше правда, чем иллюзия."),
    ("Звезда", "Надежда и восстановление после шума."),
    ("Луна", "Не всё ясно — не принимайте решений в тумане."),
    ("Солнце", "Ясность, тепло и видимый прогресс."),
    ("Суд", "Итоги и перезапуск с новым уровнем."),
    ("Мир", "Завершённый цикл и чувство целостности."),
]

ENTERTAINMENT_RULES = {
    "affirmation": "Детерминирована выбранной датой: один и тот же текст в течение дня.",
    "horoscope": "Детерминирован датой и знаком зодиака профиля. Развлечение, не прогноз.",
    "tarot": (
        "Карта появляется только после нажатия. Один результат на выбранный день; "
        "повторный клик показывает ту же карту. Новая карта — на другой день."
    ),
    "dice": (
        "Результат появляется только после броска. Один бросок на выбранный день; "
        "повтор в тот же день возвращает сохранённое значение."
    ),
}


def _seed_int(*parts: str) -> int:
    raw = "|".join(parts).encode("utf-8")
    return int(hashlib.sha256(raw).hexdigest()[:12], 16)


def affirmation_for(day: date) -> dict:
    idx = _seed_int("aff", day.isoformat()) % len(AFFIRMATIONS)
    return {
        "kind": "affirmation",
        "label": "Установка дня",
        "text": AFFIRMATIONS[idx],
        "entertainment": True,
    }


def horoscope_for(day: date, zodiac: str) -> dict:
    idx = _seed_int("horo", day.isoformat(), zodiac) % len(HOROSCOPE_TEMPLATES)
    return {
        "kind": "horoscope",
        "label": f"Гороскоп · {zodiac}",
        "text": HOROSCOPE_TEMPLATES[idx],
        "entertainment": True,
        "zodiac": zodiac,
    }


def _load_log(db: Session, kind: str, day: date) -> dict | None:
    row = (
        db.query(EntertainmentLog)
        .filter(EntertainmentLog.kind == kind, EntertainmentLog.day == day)
        .first()
    )
    if not row:
        return None
    return json.loads(row.payload)


def _save_log(db: Session, kind: str, day: date, payload: dict) -> dict:
    row = (
        db.query(EntertainmentLog)
        .filter(EntertainmentLog.kind == kind, EntertainmentLog.day == day)
        .first()
    )
    blob = json.dumps(payload, ensure_ascii=False)
    if row:
        row.payload = blob
    else:
        db.add(EntertainmentLog(kind=kind, day=day, payload=blob))
    db.commit()
    return payload


def get_tarot(db: Session, day: date, draw: bool) -> dict | None:
    existing = _load_log(db, "tarot", day)
    if existing:
        existing["cached"] = True
        return existing
    if not draw:
        return None
    rng = random.Random(_seed_int("tarot-draw", day.isoformat(), str(random.random())))
    name, meaning = rng.choice(TAROT_CARDS)
    payload = {
        "kind": "tarot",
        "label": "Карта Таро",
        "card": name,
        "meaning": meaning,
        "entertainment": True,
        "cached": False,
        "rule": ENTERTAINMENT_RULES["tarot"],
    }
    return _save_log(db, "tarot", day, payload)


def get_dice(db: Session, day: date, roll: bool) -> dict | None:
    existing = _load_log(db, "dice", day)
    if existing:
        existing["cached"] = True
        return existing
    if not roll:
        return None
    value = random.randint(1, 6)
    payload = {
        "kind": "dice",
        "label": "Виртуальный кубик",
        "value": value,
        "entertainment": True,
        "cached": False,
        "rule": ENTERTAINMENT_RULES["dice"],
    }
    return _save_log(db, "dice", day, payload)


def bundle(
    db: Session,
    day: date,
    zodiac: str,
    *,
    draw_tarot: bool = False,
    roll_dice: bool = False,
) -> dict:
    return {
        "day": day,
        "disclaimer": DISCLAIMER,
        "affirmation": affirmation_for(day),
        "horoscope": horoscope_for(day, zodiac),
        "tarot": get_tarot(db, day, draw_tarot),
        "dice": get_dice(db, day, roll_dice),
        "rules": ENTERTAINMENT_RULES,
    }
