from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Habit, HabitCheck, NewsFeedback, Profile
from ..schemas import (
    ALLOWED_INTERESTS,
    AdaptationState,
    DayStateOut,
    EntertainmentBundle,
    FeedbackIn,
    HabitIn,
    HabitOut,
    HabitToggleIn,
    MetaOut,
    NewsFeedOut,
    ProfileIn,
    ProfileOut,
)
from ..services import adaptation, entertainment, news
from ..services.entertainment import ENTERTAINMENT_RULES
from ..services.zodiac import calc_age, zodiac_sign

router = APIRouter(prefix="/api")


def _profile_row(db: Session) -> Profile | None:
    return db.query(Profile).order_by(Profile.id.asc()).first()


def _interests_list(raw: str) -> list[str]:
    return [x.strip() for x in (raw or "").split(",") if x.strip()]


def _profile_out(row: Profile) -> ProfileOut:
    zodiac, emoji = zodiac_sign(row.birth_date)
    return ProfileOut(
        name=row.name,
        birth_date=row.birth_date,
        interests=_interests_list(row.interests),
        age=calc_age(row.birth_date),
        zodiac=zodiac,
        zodiac_emoji=emoji,
    )


def _habit_out(db: Session, habit: Habit, day: date) -> HabitOut:
    check = (
        db.query(HabitCheck)
        .filter(HabitCheck.habit_id == habit.id, HabitCheck.day == day)
        .first()
    )
    history_count = (
        db.query(HabitCheck)
        .filter(HabitCheck.habit_id == habit.id, HabitCheck.done.is_(True))
        .count()
    )
    streak = 0
    cursor = day
    while True:
        row = (
            db.query(HabitCheck)
            .filter(
                HabitCheck.habit_id == habit.id,
                HabitCheck.day == cursor,
                HabitCheck.done.is_(True),
            )
            .first()
        )
        if not row:
            break
        streak += 1
        cursor -= timedelta(days=1)

    done = bool(check and check.done)
    return HabitOut(
        id=habit.id,
        title=habit.title,
        done_today=done if day == date.today() else False,
        done_on_day=done,
        streak=streak,
        history_count=history_count,
    )


@router.get("/meta", response_model=MetaOut)
def meta():
    return MetaOut(
        allowed_interests=ALLOWED_INTERESTS,
        adaptation_rules=adaptation.ADAPTATION_RULES,
        entertainment_rules=ENTERTAINMENT_RULES,
        storage="SQLite файл data/app.db (локально). Сброс адаптации: POST /api/adaptation/reset. "
        "Полный сброс данных: удалите data/app.db и перезапустите сервер.",
    )


@router.get("/profile", response_model=ProfileOut | None)
def get_profile(db: Session = Depends(get_db)):
    row = _profile_row(db)
    return _profile_out(row) if row else None


@router.put("/profile", response_model=ProfileOut)
def upsert_profile(payload: ProfileIn, db: Session = Depends(get_db)):
    unknown = [i for i in payload.interests if i not in ALLOWED_INTERESTS]
    if unknown:
        raise HTTPException(
            status_code=400,
            detail=f"Неизвестные интересы: {', '.join(unknown)}. Допустимы: {', '.join(ALLOWED_INTERESTS)}",
        )
    row = _profile_row(db)
    interests = ",".join(payload.interests)
    if row:
        row.name = payload.name.strip() or "Гость"
        row.birth_date = payload.birth_date
        row.interests = interests
    else:
        row = Profile(
            name=payload.name.strip() or "Гость",
            birth_date=payload.birth_date,
            interests=interests,
        )
        db.add(row)
    db.commit()
    db.refresh(row)
    adaptation.ensure_tags(db, payload.interests)
    return _profile_out(row)


@router.get("/habits", response_model=list[HabitOut])
def list_habits(
    day: date = Query(default_factory=date.today),
    db: Session = Depends(get_db),
):
    habits = (
        db.query(Habit)
        .filter(Habit.archived.is_(False))
        .order_by(Habit.id.asc())
        .all()
    )
    return [_habit_out(db, h, day) for h in habits]


@router.post("/habits", response_model=HabitOut)
def create_habit(payload: HabitIn, db: Session = Depends(get_db)):
    title = payload.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Название привычки пустое")
    habit = Habit(title=title)
    db.add(habit)
    db.commit()
    db.refresh(habit)
    return _habit_out(db, habit, date.today())


@router.post("/habits/{habit_id}/toggle", response_model=HabitOut)
def toggle_habit(habit_id: int, payload: HabitToggleIn, db: Session = Depends(get_db)):
    habit = db.query(Habit).filter(Habit.id == habit_id, Habit.archived.is_(False)).first()
    if not habit:
        raise HTTPException(status_code=404, detail="Привычка не найдена")
    row = (
        db.query(HabitCheck)
        .filter(HabitCheck.habit_id == habit_id, HabitCheck.day == payload.day)
        .first()
    )
    if row:
        row.done = payload.done
    else:
        db.add(HabitCheck(habit_id=habit_id, day=payload.day, done=payload.done))
    db.commit()
    return _habit_out(db, habit, payload.day)


@router.delete("/habits/{habit_id}")
def delete_habit(habit_id: int, db: Session = Depends(get_db)):
    habit = db.query(Habit).filter(Habit.id == habit_id).first()
    if not habit:
        raise HTTPException(status_code=404, detail="Привычка не найдена")
    habit.archived = True
    db.commit()
    return {"ok": True}


@router.get("/day", response_model=DayStateOut)
def day_state(
    day: date = Query(default_factory=date.today),
    db: Session = Depends(get_db),
):
    profile = _profile_row(db)
    zodiac = zodiac_sign(profile.birth_date)[0] if profile else "Водолей"
    habits = (
        db.query(Habit)
        .filter(Habit.archived.is_(False))
        .order_by(Habit.id.asc())
        .all()
    )
    bundle = entertainment.bundle(db, day, zodiac)
    return DayStateOut(
        day=day,
        habits=[_habit_out(db, h, day) for h in habits],
        entertainment=EntertainmentBundle(**bundle),
    )


@router.post("/entertainment/tarot", response_model=EntertainmentBundle)
def draw_tarot(
    day: date = Query(default_factory=date.today),
    db: Session = Depends(get_db),
):
    profile = _profile_row(db)
    zodiac = zodiac_sign(profile.birth_date)[0] if profile else "Водолей"
    bundle = entertainment.bundle(db, day, zodiac, draw_tarot=True)
    return EntertainmentBundle(**bundle)


@router.post("/entertainment/dice", response_model=EntertainmentBundle)
def roll_dice(
    day: date = Query(default_factory=date.today),
    db: Session = Depends(get_db),
):
    profile = _profile_row(db)
    zodiac = zodiac_sign(profile.birth_date)[0] if profile else "Водолей"
    bundle = entertainment.bundle(db, day, zodiac, roll_dice=True)
    return EntertainmentBundle(**bundle)


@router.get("/news", response_model=NewsFeedOut)
def get_news(db: Session = Depends(get_db)):
    profile = _profile_row(db)
    interests = _interests_list(profile.interests) if profile else []
    feedback_rows = (
        db.query(NewsFeedback).order_by(NewsFeedback.created_at.desc()).all()
    )
    feedback_map: dict[str, str] = {}
    for row in feedback_rows:
        if row.article_id not in feedback_map:
            feedback_map[row.article_id] = row.verdict
    feed = news.ranked_feed(db, interests, feedback_map)
    return NewsFeedOut(**feed)


@router.post("/news/feedback", response_model=AdaptationState)
def news_feedback(payload: FeedbackIn, db: Session = Depends(get_db)):
    db.add(
        NewsFeedback(
            article_id=payload.article_id,
            title=payload.title[:500],
            tags=",".join(payload.tags),
            verdict=payload.verdict,
        )
    )
    db.commit()
    return AdaptationState(**adaptation.apply_feedback(db, payload.tags, payload.verdict))


@router.get("/adaptation", response_model=AdaptationState)
def get_adaptation(db: Session = Depends(get_db)):
    return AdaptationState(**adaptation.snapshot(db))


@router.post("/adaptation/reset", response_model=AdaptationState)
def reset_adaptation(db: Session = Depends(get_db)):
    return AdaptationState(**adaptation.reset(db))
