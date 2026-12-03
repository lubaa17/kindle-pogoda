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


def device_readings(now, *, with_cloud_status=False):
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
    tuya_roles = set()
    if tuya_path and Path(tuya_path).is_file():
        try:
            tuya = json.loads(Path(tuya_path).read_text(encoding="utf-8"))
            if not isinstance(tuya, dict):
                raise ValueError("Expected an object")
            for name in ("outdoor", "living", "bedroom", "child"):
                if isinstance(tuya.get(name), dict):
                    data[name] = tuya[name]
                    tuya_roles.add(name)
        except (OSError, ValueError):
            logging.warning("Odczyty Tuya niedostępne")

    readings = {}
    sensor_batteries = {}
    cloud_only = set()
    for name in ("outdoor", "living", "bedroom", "child"):
        row = data.get(name)
        if isinstance(row, dict):
            maximum_age = timedelta(hours=2)
            recent_snapshot = (name in tuya_roles and "snapshot_at" in row
                               and _fresh(row, now, maximum_age, "snapshot_at"))
            climate = []
            for value_key, date_key, low, high in (
                ("temperature_c", "temperature_at", -50, 65),
                ("humidity_pct", "humidity_at", 0, 100),
            ):
                value = _bounded(row.get(value_key), low, high)
                if value is not None and not _fresh(row, now, maximum_age, date_key):
                    if recent_snapshot and date_key not in row:
                        cloud_only.add(name)
                    else:
                        value = None
                climate.append(value)
            temperature, humidity = climate
            if temperature is not None or humidity is not None:
                readings[name] = (temperature, humidity)
            if (_fresh(row, now, timedelta(hours=12), "battery_at")
                    or (recent_snapshot and "battery_at" not in row)):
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
    result = readings, battery, sensor_batteries
    return (*result, cloud_only) if with_cloud_status else result
