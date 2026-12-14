"""Scheduled departures from the Grudziądz transport department's PDF tables."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta, timezone
from hashlib import sha256
import logging
import os
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree
import re
import subprocess
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup
import requests

from calendar_pl import public_holiday

ROOT = "https://transport.grudziadz.pl"
SCHEDULE = ROOT + "/rozklady-jazdy-2/"
# The page index is zero-based. Letters index the timetable's route variants.
LINES = {
    "2": (0, 0, "Chełmińska / Kraszewskiego", "Tarpno", {"A": "Dworzec Kolejowy", "B": "Tarpno"}),
    "12": (1, 0, "Śniadeckich", "Poniatowskiego", {}),
    "4": (2, 0, "Korczaka / Wyspiańskiego", "Lipowa", {"A": "Lipowa", "B": "Lipowa"}),
    "10": (2, 0, "Korczaka / Wyspiańskiego", "Tarpno", {"A": "Tarpno", "B": "Tarpno", "C": "Dębowa", "D": "Dębowa"}),
    "16": (2, 0, "Korczaka / Wyspiańskiego", "Tarpno", {}),
    "19": (2, 0, "Korczaka / Wyspiańskiego", "Poniatowskiego", {"A": "al. 23 Stycznia", "B": "Poniatowskiego", "C": "al. 23 Stycznia", "X": "Poniatowskiego"}),
    "21": (2, 0, "Korczaka / Wyspiańskiego", "Przychodnie", dict.fromkeys("ABCD", "Przychodnie")),
    "N": (2, 0, "Korczaka / Wyspiańskiego", "Poniatowskiego", {"A": "Poniatowskiego"}),
}
MONTHS = "stycznia lutego marca kwietnia maja czerwca lipca sierpnia września października listopada grudnia".split()


def get(url):
    target = urlsplit(url)
    if target.scheme != "https" or target.netloc != urlsplit(ROOT).netloc:
        raise ValueError("Nieznany host MZK")
    r = requests.get(url, timeout=(5, 10), allow_redirects=False)
    if r.status_code != 200:
        raise ValueError(f"HTTP {r.status_code}")
    return r


def versions(page):
    result = {}
    for box in page.select(".elementor-icon-box-content"):
        link = box.select_one("h3 a[href]")
        if not link:
            continue
        label = link.get_text(strip=True)
        match = re.fullmatch(r"Linia (?:(?:nr|nocna|sezonowa) )?([\dN]+)", label, re.I)
        if not match or match[1].upper() not in LINES:
            continue
        note = box.get_text(" ", strip=True).lower()
        url = urljoin(ROOT, link["href"])
        season = re.search(r"od (\d{1,2}) (\w+) do (\d{1,2}) (\w+) (\d{4})", note)
        dates = re.findall(r"(\d{1,2}) (" + "|".join(MONTHS) + r") (\d{4})", note)
        if season:
            a, b, c, d, y = season.groups()
            dates = [(a, b, y), (c, d, y)]
        if dates:
            interval = [datetime(int(y), MONTHS.index(m)+1, int(d)).date() for d, m, y in dates]
        else:
            dated = re.search(r"-(\d{2}-\d{2}-\d{4})", url)
            if not dated:
                continue
            interval = [datetime.strptime(dated[1], "%d-%m-%Y").date()]
        result.setdefault(match[1].upper(), []).append((interval[0], interval[-1] if len(interval)>1 else None, url))
    return result


def day_index(day):
    return 2 if day.weekday() == 6 or public_holiday(day) else 1 if day.weekday() == 5 else 0


def hourly_display():
    return os.getenv("KINDLE_HOURLY_DISPLAY") == "1"


# Warsaw wall time, matched by ALFA.sh and the private workflow (10 min lead).
LOCAL_DISPLAY_MINUTES = (0, 60, *range(330, 420, 60), *range(420, 1381, 30))


def local_display_slot(now):
    cron = os.getenv("KINDLE_SCHEDULE_CRON", "").split()
    if not cron:
        return now
    # Jobs can be late, including across midnight. Use the actual render
    # minute unless we are inside the lead time for the upcoming display.
    upcoming = next_local_display(now)
    if upcoming - now <= timedelta(minutes=10):
        return upcoming
    return now.replace(second=0, microsecond=0)


def next_local_display(now):
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return next(midnight + timedelta(days=day, minutes=minute)
                for day in (0, 1) for minute in LOCAL_DISPLAY_MINUTES
                if midnight + timedelta(days=day, minutes=minute) > now)


def departure_window_start(now):
    if os.getenv("KINDLE_LOCAL_DISPLAY") == "1":
        return local_display_slot(now)
    if hourly_display() and now.minute >= 50:
        utc = now.astimezone(timezone.utc)
        return (utc.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)).astimezone(now.tzinfo)
    return now


def refresh_minutes():
    if hourly_display():
        return (0,)
    try:
        minutes = tuple(sorted({int(value) for value in os.getenv("KINDLE_REFRESH_MINUTES_UTC", "25,55").split(",")}))
        if minutes and 0 <= minutes[0] <= minutes[-1] < 60:
            return minutes
    except ValueError:
        pass
    return 25, 55


def next_update(now):
    if os.getenv("KINDLE_LOCAL_DISPLAY") == "1":
        return next_local_display(now)
    utc = now.astimezone(timezone.utc)
    midnight = datetime.combine(utc.date(), time(), timezone.utc)
    hours = range(5, 24) if hourly_display() else range(4, 23)
    return next(midnight + timedelta(days=d, hours=h, minutes=m)
                for d in (0, 1) for h in hours for m in refresh_minutes()
                if midnight + timedelta(days=d, hours=h, minutes=m) > utc)


def parse_pdf(layout, bbox, line):
    _, page, stop, direction, variants = LINES[line]
    body = re.split(r"^ *TRASA I (?:ŚREDNI|MINIMALNY) CZAS PRZEJAZDU", layout,
                    flags=re.I | re.M)[page+1]
    stop_row = re.search(r"^ +"+re.escape(stop)+r" +((?:[\d-]+ +)*[\d-]+)", body, re.M)
    offsets = stop_row[1].split()[:1+len(variants)-("X" in variants)] if stop_row else []
    if line == "12" and re.search(r"^ +Śniadeckich *$", body, re.M):
        offsets = ["2"]  # PDF places the first three offsets on separate lines.
    if not offsets:
        raise ValueError("Brak potwierdzenia przystanku")
    hours = [22,23,0,2,3,4] if line == "N" else list(range(4,24))
    words = []
    for i, pdf_page in enumerate(ElementTree.fromstring(bbox).findall(".//{*}page")):
        for word in pdf_page.findall(".//{*}word"):
            x1, x2, y1 = (float(word.attrib[key]) for key in ("xMin", "xMax", "yMin"))
            words.append((y1+i*2000, x1, (x1+x2)/2, word.text or ""))
    rows = []
    for word in sorted(words):
        if not rows or word[0] - rows[-1][0][0] > 1.8:
            rows.append([])
        rows[-1].append(word)
    headers = []
    expected = [f"{h:02d}" for h in hours]
    for row in rows:
        row = sorted(row, key=lambda w: w[1])
        tokens = [w[3] for w in row]
        for i in range(len(tokens)-len(hours)+1):
            if tokens[i:i+len(hours)] == expected:
                headers.append((row[i][0], [w[2] for w in row[i:i+len(hours)]]))
    if len(headers) < 3*(page+1):
        raise ValueError("Nieobsługiwany układ godzin")
    days = []
    for idx in range(page*3, page*3+3):
        y, columns = headers[idx]
        end = headers[idx+1][0] if idx+1 < len(headers) else y+100
        trips = set()
        for row in rows:
            if not y+5 < row[0][0] < min(end-3, y+100):
                continue
            table = [w for w in row if columns[0]-7 <= w[2] <= columns[-1]+7]
            if not table:
                continue
            if any(not re.fullmatch(r"[0-5]\d[A-Z]?(?:[0-5]\d[A-Z]?)*", w[3]) for w in table):
                break
            for _, left, center, token in table:
                matches = list(re.finditer(r"([0-5]\d)([A-Z]?)", token))
                for i, match in enumerate(matches):
                    position = center if len(matches)==1 else left+5+i*16
                    col = min(range(len(columns)), key=lambda n: abs(columns[n]-position))
                    if abs(columns[col]-position) > 7:
                        raise ValueError("Niejasna kolumna godzin")
                    suffix = match[2]
                    variant = ord(suffix)-ord("A")+1 if suffix else 0
                    if line=="19" and suffix=="X" and offsets==["18","18","23","23"]:
                        offset = "12"  # Start at Szosa Toruńska / Magazynowa (6).
                    elif (not suffix or suffix in variants) and variant < len(offsets):
                        offset = offsets[variant]
                    else:
                        raise ValueError(f"Niepotwierdzony wariant {suffix}")
                    if offset != "-":
                        trips.add((hours[col]*60 + int(match[1]) + int(offset),
                                   variants.get(suffix, direction)))
        days.append(sorted(trips))
    if not any(days):
        raise ValueError("Pusta tabela")
    return days


# November line 21 is a raster PDF. Transcribed from its first (toward-centre)
# panel, checked visually against the printed columns and stop offsets.
NOVEMBER_21 = ROOT + "/wp-content/uploads/2026/10/21-01-11-2026-1.pdf"
NOVEMBER_21_SHA256 = "52d832e9f907bb3292d128ecdf9ba11867fc0f7588b5af22f9c5682852738175"


def november_21_rows():
    weekday = ("05:02A 05:57A 06:17 07:11D 08:17A 09:17 10:17 11:17 "
               "12:05 13:19A 14:16B 15:15B 16:17A 17:00 18:02 19:17 20:07A 21:19 22:17C")
    weekend = "05:02 06:02 " + " ".join(f"{h:02d}:{2 if h == 18 else 17:02d}" for h in range(7, 23))
    offsets = {"": 20, "A": 20, "B": 22, "C": 22, "D": 20}
    result = []
    for service in (weekday, weekend, weekend.replace("12:17", "12:15")):
        departures = []
        for value in service.split():
            hour, minute = int(value[:2]), int(value[3:5])
            departures.append((hour * 60 + minute + offsets[value[5:]], "Przychodnie"))
        result.append(sorted(departures))
    return result


def dated_stop_closures(document, tz):
    """Recognize the city's explicit date/time and list of closed stops."""
    closures = []
    for paragraph in document.find_all("p"):
        text = paragraph.get_text(" ", strip=True)
        if not re.search(r"z użytkowania zostaną wyłączone następujące przystanki\s+autobusowe", text, re.I):
            continue
        match = re.search(r"(\d{2}\.\d{2}\.\d{4})\s*r?\.?,?\s*w godzinach\s*(\d{2}:\d{2})\s*[-–—]\s*(\d{2}:\d{2})", text)
        listing = paragraph.find_next_sibling()
        if not match or listing is None or listing.name != "ul":
            continue
        try:
            day = datetime.strptime(match[1], "%d.%m.%Y").date()
            begin, end = (datetime.combine(day, time.fromisoformat(value), tz)
                          for value in match.groups()[1:])
        except ValueError:
            continue
        if end == begin:
            continue
        if end < begin:
            end += timedelta(days=1)
        for item in listing.find_all("li", recursive=False):
            label = item.get_text(" ", strip=True).removesuffix(".").casefold()
            for line, (group, _, stop, _, _) in LINES.items():
                if line == "2":
                    continue
                # Match a whole stop and an explicit city-bound or both-ways qualifier.
                expected = re.escape(stop.casefold())
                if re.fullmatch(expected + r"\s*[-–—]\s*(?:do centrum|w obu kierunkach)", label):
                    closures.append((group, begin, end))
    return list(set(closures))


def read_line(url, line):
    pdf = get(url).content
    if line == "21" and url == NOVEMBER_21 and sha256(pdf).hexdigest() == NOVEMBER_21_SHA256:
        return november_21_rows()
    texts = [subprocess.run(["pdftotext", mode, "-enc", "UTF-8", "-", "-"],
                            input=pdf, capture_output=True, timeout=8, check=True).stdout.decode()
             for mode in ("-layout", "-bbox-layout")]
    return parse_pdf(*texts, line)


def dated_line_detours(document, tz):
    """Only explicit line lists with one dated interval in the same paragraph."""
    number = r"(?:[0-9]{1,3}|N)\b"
    routes = re.compile(r"\blini(?:i|e|a|ach|ę)\s+(?:(?:autobusow|tramwajow)\w+\s+)?(?:nr\.?\s*)?("
                        + number + r"(?:\s*(?:,|oraz\b|i\b)\s*(?:nr\.?\s*)?" + number + r")*)", re.I)
    period = re.compile(r"\b(\d{1,2}\.\d{1,2}\.\d{4})\s*(?:r\.?)?,?\s*(?:w godz(?:inach|\.)?|od godz\.?)\s*"
                        r"(\d{1,2}:\d{2})\s*(?:[-–—]|do(?: godz\.?)?)\s*(\d{1,2}:\d{2})\b", re.I)
    result = []
    for p in document.find_all(["p", "li"]):
        text = " ".join(p.get_text(" ", strip=True).split())
        if not re.search(r"\bobjazd(?:em|ami|y)?\b", text, re.I):
            continue
        if re.search(r"\b(?:odwoł\w*|zakończ\w*|nie|bez|przywr\w*|koniec|kierunk\w*|wyjątkiem)\b", text, re.I):
            continue
        lines, windows = routes.findall(text), period.findall(text)
        if len(lines) != 1 or len(windows) != 1 or len(re.findall(r"\d+:\d+", text)) != 2:
            continue
        day, start, finish = windows[0]
        try:
            begin, end = (datetime.strptime(day+" "+t, "%d.%m.%Y %H:%M").replace(tzinfo=tz)
                          for t in (start, finish))
        except ValueError:
            continue
        if end == begin:
            continue
        if end < begin:
            end += timedelta(days=1)
        for line in re.findall(number, lines[0].upper()):
            if line in LINES:
                result.append((line, begin, end))
    return result


def recent_notices(now):
    feed = ElementTree.fromstring(get(ROOT+"/feed/").content)
    relevant = []
    detours = []
    replacements = {}
    closures = []
    for item in feed.findall("./channel/item"):
        title = item.findtext("title", "")
        try:
            published = parsedate_to_datetime(item.findtext("pubDate") or "")
        except (ValueError, TypeError, OverflowError):
            continue
        if published.tzinfo is None:
            continue
        if timedelta() <= now - published < timedelta(days=7) and re.search(
                r"objazd|remont|zamkni|zmian|utrudn", title, re.I):
            relevant.append(title)
            body = item.findtext("{http://purl.org/rss/1.0/modules/content/}encoded", "")
            documents = BeautifulSoup(body, "html.parser")
            detours.extend(dated_line_detours(documents, now.tzinfo))
            closures.extend(dated_stop_closures(documents, now.tzinfo))
            for anchor in documents.select("a[href]"):
                url = urljoin(ROOT, anchor["href"])
                address = urlsplit(url)
                if address.scheme != "https" or address.netloc != urlsplit(ROOT).netloc:
                    continue
                file = address.path.rsplit("/", 1)[-1]
                match = re.fullmatch(r"(T2|0?4|10|12|16|19|21|N)-(\d{2}-\d{2}-\d{4})(?:[_-][^/]*)?\.pdf", file, re.I)
                if match:
                    line = "2" if match[1].upper() == "T2" else match[1].upper().lstrip("0")
                    try:
                        start = datetime.strptime(match[2], "%d-%m-%Y").date()
                    except ValueError:
                        continue
                    # A notice-only document needs a new current publication after the feed window.
                    expires = published.astimezone(now.tzinfo).date() + timedelta(days=6)
                    if start <= expires:
                        replacements.setdefault(line, []).append((start, expires, url))
    return relevant, replacements, closures, detours


def departure_board(now):
    now = departure_window_start(now)
    end = next_update(now)
    current = now.astimezone(timezone.utc)
    minutes = refresh_minutes()
    intervals = zip(minutes, (*minutes[1:], minutes[0] + 60))
    short_end = (end if os.getenv("KINDLE_LOCAL_DISPLAY") == "1" else
                 min(end, current + timedelta(minutes=max(b - a for a, b in intervals))))
    # Keep the overnight bus visible even if the midnight publication is late.
    if os.getenv("KINDLE_LOCAL_DISPLAY") == "1" and now.hour in (23, 0):
        morning = now.date() + timedelta(days=int(now.hour == 23))
        end = datetime.combine(morning, time(5, 30), tzinfo=now.tzinfo)
    result = [[], [], []]
    unavailable = [False, False, False]
    try:
        index = versions(BeautifulSoup(get(SCHEDULE).content, "html.parser"))
        if not index:
            raise ValueError("Brak indeksu rozkładów")
    except (ValueError, requests.RequestException) as exc:
        logging.warning("Indeks MZK: %s", exc)
        return result, [True, True, True], True
    try:
        notices, replacements, closures, detours = recent_notices(now)
        for line, updates in replacements.items():
            published = {row[0] for row in index.get(line, [])}
            index.setdefault(line, []).extend(row for row in updates if row[0] not in published)
    except (ElementTree.ParseError, TypeError, ValueError, requests.RequestException) as exc:
        logging.warning("Komunikaty MZK: %s", exc)
        notices = ["Brak weryfikacji komunikatów"]
        closures, detours = [], []
    if not any(row[0] == date(2026, 11, 1) for row in index.get("21", [])):
        index.setdefault("21", []).append((date(2026, 11, 1), date(2026, 11, 30), NOVEMBER_21))
    active_closures = [(group, begin, finish) for group, begin, finish in closures
                       if begin < (end if group == LINES["N"][0] else short_end) and finish > current]
    alerts = {"stops": {group for group, _, _ in active_closures}, "lines": set(), "trips": set()}
    for title in notices:
        logging.info("Komunikat MZK do sprawdzenia: %s", title)
    first = now.date() - timedelta(days=1)
    # The upper bound is exclusive. A new timetable starting at midnight
    # must not mark the previous evening as incomplete.
    last = (end.astimezone(timezone.utc) - timedelta(microseconds=1)).astimezone(now.tzinfo).date()
    with ThreadPoolExecutor(max_workers=8) as pool:
        scans = {}
        active = []
        for line, (group, *_) in LINES.items():
            line_last = last if line == "N" else (
                short_end.astimezone(timezone.utc) - timedelta(microseconds=1)).astimezone(now.tzinfo).date()
            for n in range((line_last - first).days + 1):
                day = first + timedelta(days=n)
                candidates = [v for v in index.get(line, [])
                              if v[0] <= day and (v[1] is None or day <= v[1])]
                if not candidates:
                    if day >= now.date():
                        unavailable[group] = True
                    continue
                url = max(candidates, key=lambda version: version[0])[2]
                if (url, line) not in scans:
                    scans[url, line] = pool.submit(read_line, url, line)
                active.append((line, group, day, scans[url, line]))
        for line, group, day, scan in active:
            try:
                rows = scan.result()[day_index(day)]
                for offset, headsign in rows:
                    if line == "2" and headsign != "Tarpno":
                        continue
                    wall = datetime.combine(day, time()) + timedelta(minutes=offset)
                    departure = wall.replace(tzinfo=now.tzinfo).astimezone(timezone.utc)
                    if not current <= departure < (end if line == "N" else short_end):
                        continue
                    if departure.astimezone(now.tzinfo).replace(tzinfo=None) != wall:
                        unavailable[group] = True
                        continue
                    if any(group == closed and begin <= departure < finish
                           for closed, begin, finish in active_closures):
                        continue
                    if any(line == route and begin <= departure < finish
                           for route, begin, finish in detours):
                        alerts["lines"].add(line)
                        alerts["trips"].add((line, departure))
                    result[group].append((departure, line, headsign))
            except (ValueError, OSError, IndexError, KeyError, ElementTree.ParseError,
                    requests.RequestException, subprocess.SubprocessError) as exc:
                logging.warning("Rozkład linii %s: %s", line, exc)
                unavailable[group] = True
    return [sorted(set(group)) for group in result], unavailable, alerts
