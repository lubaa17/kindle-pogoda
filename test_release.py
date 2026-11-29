import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from calendar_pl import easter, names_for, public_holiday
from device_readings import device_readings
from transit import next_update, day_index

TZ = ZoneInfo("Europe/Warsaw")


class ReleaseTests(unittest.TestCase):
    def test_calendar(self):
        start = dt.date(2024, 1, 1)
        for i in range(366):
            self.assertEqual(len(names_for(start + dt.timedelta(days=i)).split(", ")), 2)
        self.assertEqual(easter(2027), dt.date(2027, 3, 28))
        self.assertTrue(public_holiday(dt.date(2027, 5, 27)))
        self.assertEqual(day_index(dt.date(2026, 12, 24)), 2)

    def test_overnight_window_and_dst(self):
        for day, hour in ((dt.date(2026, 3, 28), 6), (dt.date(2026, 10, 24), 5)):
            start = dt.datetime.combine(day, dt.time(22, 58), dt.timezone.utc)
            end = next_update(start)
            self.assertEqual(end.astimezone(TZ).hour, hour)
            self.assertEqual(end.minute, 25)

    def test_device_validation(self):
        now = dt.datetime(2026, 11, 29, 17, tzinfo=TZ)
        current = now.isoformat()
        old = (now - dt.timedelta(hours=3)).isoformat()
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp, "devices.json")
            src.write_text(json.dumps({
                "outdoor": {"measured_at": current, "temperature_c": 0},
                "living": {"measured_at": old, "temperature_c": 23},
                "bedroom": {"measured_at": current, "temperature_c": 23, "humidity_pct": 101},
                "kindle": {"measured_at": current, "battery_pct": 0},
            }))
            with patch.dict("os.environ", {"DEVICE_READINGS_FILE": str(src)}, clear=True):
                sensors, battery = device_readings(now)
        self.assertEqual(sensors, {"outdoor": (0, None), "bedroom": (23, None)})
        self.assertEqual(battery, 0)

    def test_local_eclipse(self):
        import ephem
        from sky_events import geometric_events

        now = dt.datetime(2026, 8, 12, 12, tzinfo=TZ)

        def observer(when):
            site = ephem.Observer()
            site.lat, site.lon = "53.4578", "18.7556"
            site.date = when.astimezone(dt.timezone.utc).replace(tzinfo=None)
            return site

        events = geometric_events(now, 53.4578, 18.7556, observer, ephem, lambda when: None)
        eclipse = next(event for event in events if event[0] == "Zaćmienie Słońca")
        self.assertIn("filtr słoneczny", eclipse[1])
        self.assertLess(eclipse[2]["observation_start"], eclipse[2]["observation_end"])
