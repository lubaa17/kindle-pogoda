"""Local readings or a private HTTPS bridge. Credentials stay in the runner."""
from datetime import datetime, timedelta, timezone
import json
import logging
import math
import os
from pathlib import Path
from urllib.parse import urlsplit

import requests


def _bounded(value, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value if math.isfinite(value) and low <= value <= high else None


def _fresh(row, now, maximum_age, field="measured_at"):
    try:
        measured = datetime.fromisoformat(row[field] if field in row else row["measured_at"])
        return (measured.tzinfo is not None
                and timedelta() <= now - measured <= maximum_age)
    except (TypeError, KeyError, ValueError):
        return False


def device_readings(now):
    url = os.getenv("DEVICE_READINGS_URL")
    path = os.getenv("DEVICE_READINGS_FILE")
    token = os.getenv("DEVICE_READINGS_TOKEN")
    data = {}
    try:
        if path:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        elif url:
            if urlsplit(url).scheme != "https" or not token:
                raise ValueError("HTTPS and token required")
            response = requests.get(url, headers={"Authorization": f"Bearer {token}"},
                                    timeout=(4, 8), allow_redirects=False)
            if response.status_code != 200:
                raise ValueError("Unexpected status")
            data = response.json()
        if not isinstance(data, dict):
            raise ValueError("Expected an object")
    except (OSError, ValueError, requests.RequestException):
        logging.warning("Odczyty urządzeń niedostępne")
        data = {}

    tuya_path = os.getenv("TUYA_READINGS_FILE")
    if tuya_path and Path(tuya_path).is_file():
        try:
            tuya = json.loads(Path(tuya_path).read_text(encoding="utf-8"))
            if not isinstance(tuya, dict):
                raise ValueError("Expected an object")
            for name in ("outdoor", "living", "bedroom", "child"):
                if isinstance(tuya.get(name), dict):
                    data[name] = tuya[name]
        except (OSError, ValueError):
            logging.warning("Odczyty Tuya niedostępne")

    readings = {}
    sensor_batteries = {}
    for name in ("outdoor", "living", "bedroom", "child"):
        row = data.get(name)
        if isinstance(row, dict):
            maximum_age = timedelta(hours=2)
            temperature = (_bounded(row.get("temperature_c"), -50, 65)
                           if _fresh(row, now, maximum_age, "temperature_at") else None)
            humidity = (_bounded(row.get("humidity_pct"), 0, 100)
                        if _fresh(row, now, maximum_age, "humidity_at") else None)
            if temperature is not None or humidity is not None:
                readings[name] = (temperature, humidity)
            if _fresh(row, now, timedelta(hours=12), "battery_at"):
                percent = _bounded(row.get("battery_pct"), 0, 100)
                state = row.get("battery_state")
                if percent is not None or state in ("low", "middle", "high"):
                    sensor_batteries[name] = (percent, state)
    row = data.get("kindle")
    battery = None
    if isinstance(row, dict) and _fresh(row, now, timedelta(hours=12)):
        raw = row.get("battery_pct")
        battery = _bounded(raw, 0, 100) if isinstance(raw, int) else None
    if battery is None and not (path or url):
        try:
            battery = _bounded(int(os.getenv("KINDLE_BAT", "")), 0, 100)
        except ValueError:
            pass
    return readings, battery, sensor_batteries
