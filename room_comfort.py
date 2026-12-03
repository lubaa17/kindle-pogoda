"""Informational temperature and humidity indicators for the three rooms."""

from datetime import date
from html import escape
import os


ICONS = {
    "hot": '<path d="M5 10V4a2 2 0 0 1 4 0v6a3 3 0 1 1-4 0Zm2-3v5m4-6h5m-2.5-2.5v5"/>',
    "cold": '<path d="M5 10V4a2 2 0 0 1 4 0v6a3 3 0 1 1-4 0Zm2 1v1m4-6h5"/>',
    "dry": '<path d="M8 2C5 6 3.5 8 3.5 10.5a4.5 4.5 0 0 0 9 0C12.5 8 11 6 8 2Zm-2 8.5h4"/>',
    "wet": '<path d="M8 2C5 6 3.5 8 3.5 10.5a4.5 4.5 0 0 0 9 0C12.5 8 11 6 8 2Zm-2 8.5h4m-2-2v4"/>',
}


def comfort_flags(role, temperature, humidity, today, birth_date=None):
    low, high = (20, 26) if role == "living" else (18, 23)
    if role == "child" and birth_date is not None:
        age_years = today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))
        if age_years == 0:
            low, high = 16, 20
    flags = []
    if temperature is not None and temperature < low:
        flags.append(("cold", "Za chłodno"))
    if temperature is not None and temperature > high:
        flags.append(("hot", "Za ciepło" if role == "living" else "Ciepło do snu"))
    if humidity is not None and humidity < 30:
        flags.append(("dry", "Za sucho"))
    if humidity is not None and humidity >= 60:
        flags.append(("wet", "Za wilgotno"))
    return flags


def room_alerts(role, reading, today):
    try:
        birth = date.fromisoformat(os.getenv("KINDLE_CHILD_BIRTH_DATE", ""))
    except ValueError:
        birth = None
    flags = comfort_flags(role, *reading, today, birth)
    badges = [
        '<span class="room-alert"><svg viewBox="0 0 17 17" aria-hidden="true"'
        ' fill="none" stroke="currentColor" stroke-width="1.25"'
        f' stroke-linecap="round" stroke-linejoin="round">{ICONS[kind]}</svg>{escape(label)}</span>'
        for kind, label in flags
    ]
    return '<div class="room-alerts">' + "".join(badges) + '</div>' if badges else ""
