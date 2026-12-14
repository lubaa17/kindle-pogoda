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


# Local entries are always available, including when the daily source is offline.
EXTRA_DAYS = {
    (1, 21): "Dzień Babci", (1, 22): "Dzień Dziadka",
    (2, 9): "Dzień Pizzy", (2, 17): "Dzień Kota",
    (3, 10): "Dzień Mężczyzn", (4, 1): "Prima Aprilis",
    (5, 15): "Dzień Rodziny", (6, 3): "Dzień Roweru",
    (7, 1): "Dzień Psa", (8, 19): "Dzień Fotografii",
    (9, 30): "Dzień Chłopaka", (10, 1): "Dzień Kawy", (10, 31): "Halloween",
    (11, 25): "Dzień Pluszowego Misia", (12, 14): "Dzień Małpy",
    (12, 15): "Dzień Herbaty", (12, 16): "Dzień Pojednania",
    (12, 17): "Dzień Braci Wright", (12, 18): "Dzień Migrantów",
}
MONTH_SLUGS = "stycznia lutego marca kwietnia maja czerwca lipca sierpnia wrzesnia pazdziernika listopada grudnia".split()


def parse_daily(page):
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(page, "html.parser")
    for header in soup.find_all(["h2", "h3", "h4"]):
        if header.get_text(" ", strip=True).rstrip(":").casefold() != "nietypowe święta":
            continue
        options = []
        for tag in header.find_all_next(["h1", "h2", "h3", "h4", "a"]):
            if tag.name != "a":
                break
            name = " ".join(tag.stripped_strings)
            name = " ".join(name.split())
            if 5 <= len(name) <= 68 and any(word in name.casefold() for word in ("dzień ", "święto ", "noc ")):
                options.append(name)
        return min(options, key=len, default="")
    return ""


def parse_wikipedia(page):
    """Read only Polish and international observances in the Święta section."""
    import re
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(page, "html.parser")
    for tag in soup.select("sup, .mw-editsection"):
        tag.decompose()
    header = next((h for h in soup.find_all("h2")
                   if h.get_text(" ", strip=True) == "Święta"), None)
    if not header:
        return ""
    options = []
    for item in header.find_all_next(["h2", "li"]):
        if item.name == "h2":
            break
        if item.find(["ul", "ol"]):
            continue
        parent = item.find_parent("li")
        text = " ".join(item.get_text(" ", strip=True).split())
        if parent:
            group = parent.get_text(" ", strip=True).split(text, 1)[0].strip(" :–-")
            group = group.split()[0].strip(":") if group else ""
        else:
            matched = re.match(r"^(Polska|Międzynarodowe|Międzynarodowy)\s*[:–—-]\s*(.+)", text)
            if not matched:
                continue
            group, text = matched.groups()
        if group not in ("Polska", "Międzynarodowe", "Międzynarodowy"):
            continue
        name = re.split(r"[(,;]| [–—] ", text)[0].strip(" .")
        if 5 <= len(name) <= 68 and re.match(r"^(?:(?:Polski|Ogólnopolski|Światowy|Europejski|Międzynarodowy|Narodowy) )?(?:Dzień|Święto|Noc) ", name):
            options.append((group != "Polska", len(name), name))
    return min(options)[2] if options else ""


def daily_extra(day):
    import os
    import time
    import requests
    cache = os.getenv("ALFA_OCCASIONS_CACHE")
    if not cache:
        return ""
    path = Path(cache)
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        if (isinstance(record, dict) and record.get("date") == day.isoformat()
                and isinstance(record.get("name"), str)
                and (record["name"] == "" or (5 <= len(record["name"]) <= 68
                     and record["name"] == " ".join(record["name"].split())
                     and any(word in record["name"].casefold() for word in ("dzień ", "święto ", "noc "))))
                and (record["name"] or 0 <= time.time() - path.stat().st_mtime < 14400)):
            return record["name"]
    except (OSError, ValueError):
        pass
    name = ""
    try:
        url = f"https://www.kalbi.pl/kartka-z-kalendarza-{day.day}-{MONTH_SLUGS[day.month-1]}-{day.year}"
        response = requests.get(url, timeout=(2, 3))
        response.raise_for_status()
        name = parse_daily(response.content)
    except requests.RequestException:
        pass
    if not name:
        month = "stycznia lutego marca kwietnia maja czerwca lipca sierpnia września października listopada grudnia".split()[day.month-1]
        try:
            response = requests.get(
                f"https://pl.wikipedia.org/wiki/{day.day}_{month}",
                headers={"User-Agent": "AlfaCalendar/1.0 (https://github.com/lubaa17/kindle-pogoda)"},
                timeout=(1.5, 2))
            response.raise_for_status()
            name = parse_wikipedia(response.content.decode("utf-8", errors="replace"))
        except requests.RequestException:
            pass
    try:
        path.write_text(json.dumps({"date": day.isoformat(), "name": name}), encoding="utf-8")
    except OSError:
        pass
    return name


def occasions(now, fixed_days, ephem):
    day = now.date()
    year = day.year
    fixed = (day.month, day.day)
    usual = {**fixed_days, (5, 3): "Święto Konstytucji 3 Maja",
             (8, 15): "Święto Wojska Polskiego"}
    moving = {-52: "Tłusty Czwartek", -47: "Ostatki", -46: "Środa Popielcowa",
              0: "Wielkanoc", 1: "Poniedziałek Wielkanocny",
              49: "Zielone Świątki", 60: "Boże Ciało"}
    move = moving.get((day - easter(year)).days)
    # National and public holidays precede family dates, then other occasions.
    if public_holiday(day):
        return (usual.get(fixed) or move or "") if fixed in PUBLIC_FIXED or fixed == (12, 24) else (move or "")
    if fixed in {(1, 21), (1, 22), (5, 26), (6, 1), (6, 23)}:
        return usual.get(fixed) or EXTRA_DAYS.get(fixed, "")
    if move:
        return move
    # The founding organization observes the last Saturday of September.
    if day.month == 9 and day.weekday() == 5 and day.day >= 24:
        return "Światowy Dzień Królika"
    if fixed in usual and not (ephem and fixed in {(3, 21), (6, 21), (9, 23), (12, 22)}):
        return usual[fixed]
    names = []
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
    if names:
        return names[-1]
    return EXTRA_DAYS.get(fixed) or daily_extra(day)


@lru_cache(maxsize=1)
def name_days():
    path = Path(__file__).with_name("imieniny_pl.json")
    return json.loads(path.read_text(encoding="utf-8"))["days"]


def names_for(day):
    names = name_days()[f"{day:%m-%d}"]["names"]
    # Prefer short entries to fit two names in the existing bar.
    return ", ".join(sorted(names, key=len)[:2])
