from datetime import date

# Inclusive ranges; Capricorn crosses the year boundary.
_ZODIAC_RANGES: list[tuple[str, str, tuple[int, int], tuple[int, int]]] = [
    ("Козерог", "♑", (12, 22), (1, 19)),
    ("Водолей", "♒", (1, 20), (2, 18)),
    ("Рыбы", "♓", (2, 19), (3, 20)),
    ("Овен", "♈", (3, 21), (4, 19)),
    ("Телец", "♉", (4, 20), (5, 20)),
    ("Близнецы", "♊", (5, 21), (6, 20)),
    ("Рак", "♋", (6, 21), (7, 22)),
    ("Лев", "♌", (7, 23), (8, 22)),
    ("Дева", "♍", (8, 23), (9, 22)),
    ("Весы", "♎", (9, 23), (10, 22)),
    ("Скорпион", "♏", (10, 23), (11, 21)),
    ("Стрелец", "♐", (11, 22), (12, 21)),
]


def calc_age(birth: date, on_day: date | None = None) -> int:
    day = on_day or date.today()
    years = day.year - birth.year
    if (day.month, day.day) < (birth.month, birth.day):
        years -= 1
    return years


def _in_range(md: tuple[int, int], start: tuple[int, int], end: tuple[int, int]) -> bool:
    if start <= end:
        return start <= md <= end
    return md >= start or md <= end


def zodiac_sign(birth: date) -> tuple[str, str]:
    md = (birth.month, birth.day)
    for name, emoji, start, end in _ZODIAC_RANGES:
        if _in_range(md, start, end):
            return name, emoji
    return "Козерог", "♑"
