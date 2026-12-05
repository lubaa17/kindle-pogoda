"""Official IMGW weather and hydrological warnings for the city of Grudziądz."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import logging
from zoneinfo import ZoneInfo

from data_providers import get_json
from requests import RequestException


URL = "https://danepubliczne.imgw.pl/api/data/warningsmeteo"
HYDRO_URL = "https://danepubliczne.imgw.pl/api/data/warningshydro"
TERYT = "0462"
WARSAW = ZoneInfo("Europe/Warsaw")


@dataclass(frozen=True)
class Warning:
    name: str
    degree: int
    start: datetime
    end: datetime
    area: str = ""


def local_stamp(value):
    parsed = datetime.fromisoformat(value)
    return (parsed if parsed.tzinfo else parsed.replace(tzinfo=WARSAW)).astimezone(timezone.utc)


def ordered_warnings(warnings, now):
    current = now.astimezone(timezone.utc)
    next_refresh = current + timedelta(hours=1)
    return sorted(warnings, key=lambda w: (
        w.degree == 0, w.start > next_refresh, -w.degree,
        w.start > current, w.start, w.end, w.name, w.area,
    ))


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
    return ordered_warnings(warnings, now)


def local_hydro_area(area):
    if not isinstance(area, dict) or area.get("wojewodztwo") != "kujawsko-pomorskie":
        return False
    codes = area.get("kod_zlewni")
    if isinstance(codes, list) and "R_G_KP_2_C" in codes:
        return True
    # IMGW also distinguishes the river (rz) and catchment (zl) by name.
    names = {part.strip().casefold() for part in str(area.get("opis", "")).split(",")}
    return bool(names & {"wisła od torunia do tczewa", "wisła od torunia do tczewa (rz)",
                         "wisła od torunia do tczewa (zl)"})


def select_hydro(payload, now):
    if not isinstance(payload, list):
        raise ValueError("Invalid IMGW hydrological feed")
    warnings = set()
    for row in payload:
        areas = row.get("obszary") if isinstance(row, dict) else None
        if not isinstance(areas, list) or not any(map(local_hydro_area, areas)):
            continue
        try:
            name = row["zdarzenie"].strip()
            degree = int(row["stopień"])
            start = local_stamp(row["data_od"])
            end = local_stamp(row["data_do"])
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
        if name and degree in (-1, 0, 1, 2, 3) and start < end and now < end and start <= now + timedelta(hours=12):
            warnings.add(Warning(name, max(0, degree), start, end, "Dolina Dolnej Wisły"))
    return warnings


def fetch_warnings(now):
    warnings = set()
    for url, select in ((URL, select_warnings), (HYDRO_URL, select_hydro)):
        try:
            warnings.update(select(get_json(url), now))
        except (RequestException, ValueError):
            logging.warning("Ostrzeżenia IMGW: niedostępne źródło %s", url)
    return ordered_warnings(warnings, now)
