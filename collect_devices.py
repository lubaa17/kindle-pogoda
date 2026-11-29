"""Collect Home Assistant states into an atomic local dashboard input."""
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import quote

import requests


def state(session, root, entity):
    if not entity:
        return None
    response = session.get(f"{root}/api/states/{quote(entity, safe='')}",
                           timeout=(4, 8), allow_redirects=False)
    if response.status_code != 200:
        return None
    row = response.json()
    try:
        return float(row["state"]), row["last_updated"], row["attributes"]["unit_of_measurement"]
    except (KeyError, ValueError, TypeError):
        return None


def collect(root, token):
    snapshot = {}
    with requests.Session() as session:
        session.headers["Authorization"] = f"Bearer {token}"
        for room in ("outdoor", "living", "bedroom", "child"):
            temperature = state(session, root, os.getenv(f"HA_{room.upper()}_TEMPERATURE"))
            humidity = state(session, root, os.getenv(f"HA_{room.upper()}_HUMIDITY"))
            # Different sensors may update at different times.
            reading = {}
            if temperature and temperature[2] == "°C":
                reading.update(temperature_c=temperature[0], temperature_at=temperature[1])
            if humidity and humidity[2] == "%":
                reading.update(humidity_pct=humidity[0], humidity_at=humidity[1])
            if reading:
                snapshot[room] = reading
        battery = state(session, root, os.getenv("HA_KINDLE_BATTERY"))
        if battery and battery[2] == "%" and 0 <= battery[0] <= 100:
            snapshot["kindle"] = {"battery_pct": round(battery[0]), "measured_at": battery[1]}
    return snapshot


if __name__ == "__main__":
    target = Path(os.environ["DEVICE_READINGS_FILE"])
    readings = collect(os.environ["HA_URL"].rstrip("/"), os.environ["HA_TOKEN"])
    with NamedTemporaryFile(mode="w", dir=target.parent, delete=False, encoding="utf-8") as file:
        temporary = Path(file.name)
        try:
            json.dump(readings, file, allow_nan=False)
            file.close()
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
