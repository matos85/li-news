"""Реальные новости через публичные RSS (без API-ключа).

При недоступности сети/лент возвращаем пустой список и явный статус ошибки.
Примерные (не реальные) новости не подмешиваются в ленту — только сообщение.
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import feedparser
import httpx

from .adaptation import get_weights, score_article, snapshot

# RSS без ключа. Теги используются для персонализации.
FEEDS: list[dict[str, Any]] = [
    {
        "source": "Hacker News",
        "url": "https://hnrss.org/frontpage",
        "tags": ["технологии", "наука"],
    },
    {
        "source": "BBC Technology",
        "url": "https://feeds.bbci.co.uk/news/technology/rss.xml",
        "tags": ["технологии"],
    },
    {
        "source": "BBC Business",
        "url": "https://feeds.bbci.co.uk/news/business/rss.xml",
        "tags": ["бизнес", "экономика"],
    },
    {
        "source": "BBC Science",
        "url": "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml",
        "tags": ["наука", "здоровье"],
    },
    {
        "source": "BBC Culture",
        "url": "https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml",
        "tags": ["культура"],
    },
    {
        "source": "BBC Sport",
        "url": "https://feeds.bbci.co.uk/sport/rss.xml",
        "tags": ["спорт"],
    },
]

TAG_KEYWORDS: dict[str, list[str]] = {
    "технологии": [
        "tech",
        "ai",
        "software",
        "app",
        "cyber",
        "digital",
        "chip",
        "robot",
        "startup",
        "гаджет",
        "код",
        "ии",
    ],
    "наука": [
        "science",
        "space",
        "research",
        "nasa",
        "climate",
        "physics",
        "биолог",
        "учен",
    ],
    "бизнес": ["business", "company", "market", "ceo", "deal", "startup", "бизнес"],
    "спорт": ["sport", "football", "match", "olympic", "nba", "goal", "спорт"],
    "культура": [
        "culture",
        "film",
        "music",
        "art",
        "book",
        "museum",
        "театр",
        "кино",
    ],
    "здоровье": ["health", "medical", "virus", "hospital", "fitness", "здоров"],
    "путешествия": ["travel", "tourism", "flight", "airport", "путешеств"],
    "игры": ["game", "gaming", "esport", "playstation", "xbox", "игр"],
    "политика": ["politic", "election", "government", "minister", "president", "политик"],
    "экономика": ["econom", "inflation", "bank", "finance", "gdp", "экономик"],
}


def _strip_html(text: str) -> str:
    clean = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", clean).strip()


def _article_id(link: str, title: str) -> str:
    return hashlib.sha1(f"{link}|{title}".encode("utf-8")).hexdigest()[:16]


def _parse_date(entry: dict) -> datetime | None:
    for key in ("published", "updated"):
        raw = entry.get(key)
        if not raw:
            continue
        try:
            dt = parsedate_to_datetime(raw)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except (TypeError, ValueError, IndexError):
            continue
    return None


def _infer_tags(title: str, summary: str, base: list[str]) -> list[str]:
    blob = f"{title} {summary}".lower()
    found = set(base)
    for tag, words in TAG_KEYWORDS.items():
        if any(w in blob for w in words):
            found.add(tag)
    return sorted(found)


def _freshness_bonus(published: datetime | None) -> float:
    if not published:
        return 0.0
    now = datetime.now(timezone.utc)
    age_hours = max(0.0, (now - published.astimezone(timezone.utc)).total_seconds() / 3600)
    if age_hours <= 6:
        return 0.4
    if age_hours <= 24:
        return 0.25
    if age_hours <= 72:
        return 0.1
    return 0.0


def fetch_raw_articles(timeout: float = 8.0) -> tuple[list[dict], str, str]:
    articles: list[dict] = []
    errors: list[str] = []
    ok_sources: list[str] = []

    headers = {"User-Agent": "LichnyyKalendar/1.0 (test-task; RSS reader)"}

    with httpx.Client(timeout=timeout, follow_redirects=True, headers=headers) as client:
        for feed in FEEDS:
            try:
                resp = client.get(feed["url"])
                resp.raise_for_status()
                parsed = feedparser.parse(resp.text)
                if getattr(parsed, "bozo", False) and not parsed.entries:
                    raise ValueError(str(getattr(parsed, "bozo_exception", "parse error")))
                count = 0
                for entry in parsed.entries[:12]:
                    title = (entry.get("title") or "").strip()
                    link = (entry.get("link") or "").strip()
                    if not title or not link:
                        continue
                    summary = _strip_html(entry.get("summary") or entry.get("description") or "")
                    published = _parse_date(entry)
                    tags = _infer_tags(title, summary, feed["tags"])
                    articles.append(
                        {
                            "id": _article_id(link, title),
                            "title": title,
                            "source": feed["source"],
                            "link": link,
                            "published": published.isoformat() if published else None,
                            "published_dt": published,
                            "summary": summary[:320],
                            "tags": tags,
                            "is_real": True,
                        }
                    )
                    count += 1
                if count:
                    ok_sources.append(feed["source"])
                else:
                    errors.append(f"{feed['source']}: пустая лента")
            except Exception as exc:  # noqa: BLE001 — собираем статус для UI
                errors.append(f"{feed['source']}: {exc}")

    # dedupe by id
    uniq: dict[str, dict] = {}
    for item in articles:
        uniq[item["id"]] = item
    articles = list(uniq.values())

    if articles and ok_sources:
        status = "ok" if not errors else "partial"
        message = (
            f"Загружено {len(articles)} реальных новостей из: {', '.join(ok_sources)}."
            + (f" Часть источников недоступна: {'; '.join(errors)}" if errors else "")
        )
        return articles, status, message

    status = "error"
    message = (
        "Источник новостей недоступен. Реальные новости не показаны "
        "(вымышленные материалы в ленту не подставляются). "
        + ("; ".join(errors) if errors else "Проверьте сеть и повторите позже.")
    )
    return [], status, message


def ranked_feed(db, profile_interests: list[str], feedback_map: dict[str, str]) -> dict:
    raw, status, message = fetch_raw_articles()
    weights = get_weights(db)
    items = []
    for art in raw:
        score, reasons = score_article(
            art["tags"],
            profile_interests,
            weights,
            freshness=_freshness_bonus(art.get("published_dt")),
        )
        items.append(
            {
                "id": art["id"],
                "title": art["title"],
                "source": art["source"],
                "link": art["link"],
                "published": art["published"],
                "summary": art["summary"],
                "tags": art["tags"],
                "score": round(score, 3),
                "reasons": reasons,
                "is_real": True,
                "feedback": feedback_map.get(art["id"]),
            }
        )

    items.sort(key=lambda x: x["score"], reverse=True)
    return {
        "items": items[:24],
        "source_status": status,
        "source_message": message,
        "adaptation_snapshot": snapshot(db),
        "ranking_explained": True,
    }
