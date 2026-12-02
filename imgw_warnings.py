"""Official IMGW meteorological warnings for the city of Grudziądz."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import logging
from zoneinfo import ZoneInfo

from data_providers import get_json
from requests import RequestException


URL = "https://danepubliczne.imgw.pl/api/data/warningsmeteo"
TERYT = "0462"
WARSAW = ZoneInfo("Europe/Warsaw")


@dataclass(frozen=True)
class Warning:
    name: str
    degree: int
    start: datetime
    end: datetime


def local_stamp(value):
    parsed = datetime.fromisoformat(value)
    return (parsed if parsed.tzinfo else parsed.replace(tzinfo=WARSAW)).astimezone(timezone.utc)


def select_warnings(payload, now):
    if not isinstance(payload, list):
        raise ValueError("Invalid IMGW warning feed")
    current = now.astimezone(timezone.utc)
    horizon = current + timedelta(hours=12)
    warnings = set()
    for row in payload:
        if not isinstance(row, dict):
            continue
        area = row.get("teryt")
        if not isinstance(area, list) or TERYT not in area:
            continue
        try:
            name = row["nazwa_zdarzenia"].strip()
            degree = int(row["stopien"])
            start = local_stamp(row["obowiazuje_od"])
            end = local_stamp(row["obowiazuje_do"])
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
        if name and degree in (1, 2, 3) and start < end and current < end and start <= horizon:
            warnings.add(Warning(name, degree, start, end))
    return sorted(warnings, key=lambda w: (w.start > current, -w.degree, w.start, w.end, w.name))


def fetch_warnings(now):
    try:
        return select_warnings(get_json(URL), now)
    except (RequestException, ValueError):
        logging.warning("Ostrzeżenia meteorologiczne IMGW: źródło niedostępne")
        return []
