"""Read the four Tuya sensors and keep rotating credentials in private GitHub storage."""
import argparse
import base64
from datetime import datetime, timedelta, timezone
from getpass import getpass
import json
import logging
import math
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import webbrowser

import requests


CLIENT_ID = "HA_3y9q4ak7g4ephrvke"  # Public Tuya integration identifier used by Home Assistant.
SENSORS = {"Balkon": "outdoor", "Salon": "living",
           "Sypialnia": "bedroom", "Sypialnia dziecka": "child"}
STATE_FILE = "tuya-session.json"


class PrivateState:
    def __init__(self, repository, token):
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
            raise ValueError("Format repozytorium: użytkownik/nazwa")
        self.url = f"https://api.github.com/repos/{repository}"
        self.session = requests.Session()
        self.session.headers.update({"Authorization": f"Bearer {token}",
                                     "Accept": "application/vnd.github+json"})
        self.sha = None
        info = self.request("GET", "")
        if info.status_code != 200 or info.json().get("visibility") != "private":
            raise ValueError("Wymagane osobne prywatne repozytorium GitHub")

    def request(self, method, path, **kwargs):
        return self.session.request(method, self.url + path, timeout=(5, 15),
                                    allow_redirects=False, **kwargs)

    def load(self, allow_missing=False):
        response = self.request("GET", f"/contents/{STATE_FILE}")
        if allow_missing and response.status_code == 404:
            return None
        if response.status_code != 200:
            raise ValueError(f"Odczyt prywatnej sesji: HTTP {response.status_code}")
        document = response.json()
        self.sha = document["sha"]
        return json.loads(base64.b64decode(document["content"]))

    def save(self, data):
        content = base64.b64encode(json.dumps(data).encode()).decode()
        body = {"message": "Update Tuya session", "content": content}
        if self.sha:
            body["sha"] = self.sha
        response = self.request("PUT", f"/contents/{STATE_FILE}", json=body)
        if response.status_code not in (200, 201):
            raise ValueError(f"Zapis prywatnej sesji: HTTP {response.status_code}")
        self.sha = response.json()["content"]["sha"]


class TokenCapture:
    renewed = None

    def update_token(self, token):
        self.renewed = token


def pairing():
    import qrcode
    from tuya_sharing import LoginControl

    user_code = getpass("Kod użytkownika Smart Life: ").strip()
    if not user_code:
        raise ValueError("Brak kodu użytkownika Smart Life")
    login = LoginControl()
    response = login.qr_code(CLIENT_ID, "haauthorize", user_code)
    if not response.get("success"):
        raise ValueError("Tuya nie wygenerowała QR")
    qr_token = response["result"]["qrcode"]
    with TemporaryDirectory() as folder:
        qr = Path(folder, "tuya-qr.png")
        qrcode.make(f"tuyaSmart--qrLogin?token={qr_token}").save(qr)
        webbrowser.open(qr.as_uri())
        input("Zeskanuj QR w Smart Life, zatwierdź dostęp i naciśnij Enter. ")
        success, session = login.login_result(qr_token, CLIENT_ID, user_code)
    if not success:
        raise ValueError("Tuya nie potwierdziła dostępu")
    return {"user_code": user_code, "terminal_id": session["terminal_id"],
            "endpoint": session["endpoint"],
            "token": {key: session[key] for key in
                      ("t", "uid", "expire_time", "access_token", "refresh_token")}}


def measured_value(device, code, units):
    value = device.status.get(code)
    spec = device.status_range.get(code)
    if type(value) not in (int, float) or not math.isfinite(value) or not spec:
        return None
    try:
        details = json.loads(spec.values)
        unit, scale = details.get("unit", ""), details["scale"]
        if unit in units and type(scale) is int and 0 <= scale <= 6:
            return value / 10**scale
    except (TypeError, ValueError, KeyError):
        pass
    return None


def battery_status(device):
    for code in ("battery_percentage", "va_battery", "battery_value"):
        units = ("%", "") if code == "battery_percentage" else ("%",)
        percent = measured_value(device, code, units)
        if code == "battery_percentage" and not device.status_range.get(code):
            percent = device.status.get(code)
        if type(percent) in (int, float) and 0 <= percent <= 100:
            return {"battery_pct": percent}
    state = device.status.get("battery_state")
    if isinstance(state, str) and state.casefold() in ("low", "middle", "high"):
        return {"battery_state": state.casefold()}
    return {}


def report_time(stamp):
    if type(stamp) not in (int, float) or not math.isfinite(stamp) or stamp <= 0:
        return None
    try:
        seconds = stamp / 1000 if stamp >= 100_000_000_000 else stamp
        return datetime.fromtimestamp(seconds, timezone.utc).isoformat()
    except (ValueError, OverflowError, OSError):
        return None


def reading_times(response):
    return {
        device["id"]: {point["code"]: when for point in device.get("status", [])
                       if point.get("code") in ("va_temperature", "va_humidity", "battery_percentage")
                       and (when := report_time(point.get("time")))}
        for device in response.get("result", [])
        if device.get("name") in SENSORS and "id" in device
    } if response.get("success") else {}


def readings(devices, times=None):
    result = {}
    seen = set()
    for device in devices:
        role = SENSORS.get(device.name)
        if not role:
            continue
        if role in seen:
            raise ValueError("W Smart Life przypisano tę samą nazwę kilku czujnikom")
        seen.add(role)
        if not device.online:
            continue
        timestamps = times.get(device.id, {}) if times else {}
        reported = report_time(getattr(device, "update_time", None))
        if not (reported or timestamps):
            continue
        row = {"measured_at": reported, **battery_status(device)}
        for code, field in (("va_temperature", "temperature_at"), ("va_humidity", "humidity_at"),
                            ("battery_percentage", "battery_at")):
            if code in timestamps:
                row[field] = timestamps[code]
        temp = measured_value(device, "va_temperature", ("℃", "°C"))
        humidity = measured_value(device, "va_humidity", ("%",))
        if temp is not None:
            row["temperature_c"] = temp
        if humidity is not None:
            row["humidity_pct"] = humidity
        if any(field in row for field in ("temperature_c", "humidity_pct", "battery_pct", "battery_state")):
            result[role] = row
    return result


def collect(storage, state):
    from tuya_sharing import Manager
    from tuya_sharing.device import DeviceRepository

    times = {}

    class TimestampedDeviceRepository(DeviceRepository):
        def _query_devices(self, response):
            times.update(reading_times(response))
            return super()._query_devices(response)

    capture = TokenCapture()
    manager = Manager(CLIENT_ID, state["user_code"], state["terminal_id"],
                      state["endpoint"], state["token"], listener=capture)
    manager.device_repository = TimestampedDeviceRepository(manager.customer_api)
    try:
        manager.update_device_cache()
    finally:
        if capture.renewed:
            state["token"] = capture.renewed
            storage.save(state)
    return readings(manager.device_map.values(), times)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pair", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    logging.getLogger("tuya_sharing").disabled = True
    repository = os.getenv("TUYA_STATE_REPO")
    token = os.getenv("TUYA_STATE_PAT")
    if args.pair:
        repository = repository or input("Prywatne repozytorium (użytkownik/nazwa): ").strip()
        token = token or getpass("Token GitHub do prywatnego repozytorium: ").strip()
    elif not (repository and token and args.output):
        parser.error("Wymagane TUYA_STATE_REPO, TUYA_STATE_PAT i --output")

    storage = PrivateState(repository, token)
    state = storage.load(allow_missing=args.pair)
    if args.pair:
        storage.save(pairing())
        print("Zapisano sesję w prywatnym repozytorium.")
    else:
        data = collect(storage, state)
        now = datetime.now(timezone.utc)
        for row in data.values():
            row["snapshot_at"] = now.isoformat()
        args.output.write_text(json.dumps(data), encoding="utf-8")
        print(f"Tuya: dostępne wartości z {len(data)}/4 czujników.")
        for label, field, stamp in (("temperatura", "temperature_c", "temperature_at"),
                                    ("wilgotność", "humidity_pct", "humidity_at")):
            found = [row for row in data.values() if field in row]
            observed = [row.get(stamp, row["measured_at"]) for row in found]
            valid = sum(timedelta() <= now - datetime.fromisoformat(when) <= timedelta(hours=2)
                        for when in observed if when)
            dated = sum(stamp in row for row in found)
            print(f"Tuya: {label} — odczytano {len(found)}/4, aktualne {valid}/4, własny czas {dated}/4.")
        for name, role in SENSORS.items():
            row = data.get(role, {})
            mode = "procent" if "battery_pct" in row else "stan" if "battery_state" in row else "brak danych"
            print(f"Tuya: format baterii — {name}: {mode}.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, requests.RequestException, EOFError) as error:
        # External errors may include authorization data or a URL containing a token.
        raise SystemExit(f"Tuya: konfiguracja lub odczyt nie powiodły się ({type(error).__name__}).") from None
