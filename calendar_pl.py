from datetime import date, timedelta
from functools import lru_cache
import json
from pathlib import Path

PUBLIC_FIXED = {(1, 1), (1, 6), (5, 1), (5, 3), (8, 15), (11, 1),
                (11, 11), (12, 25), (12, 26)}


def easter(year):
    """Gregorian Meeus/Jones/Butcher algorithm."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return date(year, month, day + 1)


def public_holiday(day):
    fixed = (day.month, day.day)
    return (fixed in PUBLIC_FIXED or (fixed == (12, 24) and day.year >= 2025)
            or (day - easter(day.year)).days in (0, 1, 49, 60))


def occasions(now, fixed_days, ephem):
    day = now.date()
    year = day.year
    fixed = (day.month, day.day)
    usual = {**fixed_days, (8, 15): "Wniebowzięcie Najświętszej Maryi Panny / Święto Wojska Polskiego",
             (8, 19): "Dzień Fotografii", (10, 1): "Dzień Kawy", (10, 31): "Halloween"}
    moving = {-52: "Tłusty Czwartek", -47: "Ostatki", -46: "Środa Popielcowa",
              0: "Wielkanoc", 1: "Poniedziałek Wielkanocny",
              49: "Zielone Świątki", 60: "Boże Ciało"}
    names = [moving.get((day - easter(year)).days), usual.get(fixed)]
    thanksgiving = date(year, 11, 22)
    thanksgiving += timedelta(days=(3 - thanksgiving.weekday()) % 7)
    for target, label in ((thanksgiving + timedelta(days=1), "Black Friday"),
                          (thanksgiving + timedelta(days=4), "Cyber Monday")):
        if day == target:
            names.append(label)
    if day.month == 1 and 15 <= day.day <= 21 and day.weekday() == 0:
        names.append("Blue Monday")
    if ephem and day.month in (3, 6, 9, 12):
        equinox = day.month in (3, 9)
        event = ephem.next_equinox if equinox else ephem.next_solstice
        when = event((year, day.month, 1)).datetime()
        from datetime import timezone
        if when.replace(tzinfo=timezone.utc).astimezone(now.tzinfo).date() == day:
            names.append({3: "Astr. wiosna", 6: "Astr. lato", 9: "Astr. jesień",
                          12: "Astr. zima"}[day.month])
    return " / ".join(filter(None, names))


@lru_cache(maxsize=1)
def name_days():
    path = Path(__file__).with_name("imieniny_pl.json")
    return json.loads(path.read_text(encoding="utf-8"))["days"]


def names_for(day):
    names = name_days()[f"{day:%m-%d}"]["names"]
    # Prefer short entries to fit two names in the existing bar.
    return ", ".join(sorted(names, key=len)[:2])
