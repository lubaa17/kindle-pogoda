import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

from calendar_pl import easter, names_for, public_holiday
from device_readings import device_readings
from transit import next_update, day_index

TZ = ZoneInfo("Europe/Warsaw")


class ReleaseTests(unittest.TestCase):
    def test_room_comfort_uses_child_profile_only_during_first_year(self):
        from room_comfort import comfort_flags

        birthday = dt.date(2027, 3, 3)
        first_year = dt.date(2028, 3, 2)
        self.assertEqual(comfort_flags("child", 21, 60, first_year, birthday),
                         [("hot", "Ciepło do snu"), ("wet", "Za wilgotno")])
        self.assertEqual(comfort_flags("bedroom", 21, 50, first_year, birthday), [])
        self.assertEqual(comfort_flags("child", 21, 50, dt.date(2028, 3, 3), birthday), [])
        self.assertEqual(comfort_flags("child", 21, 50, dt.date(2027, 2, 20), birthday), [])

    def test_daily_forecast_uses_matching_local_dates(self):
        from data_providers import blank, fill_daily

        now = dt.datetime(2026, 12, 3, 10, tzinfo=TZ)
        daily = blank(now)["daily"]
        daily["temperature_2m_max"][0] = 4
        fill_daily(daily, {"time": ["2026-12-02", "2026-12-03", "2026-12-04"],
                           "temperature_2m_max": [12, None, 3], "precipitation_sum": [2, 0, 0.4]},
                   now.date(), replace=True)
        self.assertEqual(daily["temperature_2m_max"][:3], [4, 3, None])
        self.assertEqual(daily["precipitation_sum"][:3], [0, 0.4, None])

    def test_tuya_cloud_snapshot_does_not_replace_a_known_stale_measurement(self):
        now = dt.datetime(2026, 12, 3, 10, tzinfo=TZ)
        old = (now - dt.timedelta(hours=3)).isoformat()
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp, "tuya.json")
            row = {"measured_at": old, "snapshot_at": now.isoformat(),
                   "temperature_c": 24.7, "humidity_pct": 45}
            src.write_text(json.dumps({"outdoor": row,
                                       "living": {**row, "temperature_at": old, "humidity_at": old}}))
            with patch.dict("os.environ", {"TUYA_READINGS_FILE": str(src)}, clear=True):
                sensors, _, _, cloud_only = device_readings(now, with_cloud_status=True)
        self.assertEqual(sensors, {"outdoor": (24.7, 45)})
        self.assertEqual(cloud_only, {"outdoor"})

    def test_calendar_month_conditions_replace_estimate_and_ignore_next_month(self):
        from data_providers import month_conditions
        from weather_station import precipitation_overview

        first = dt.date(2028, 2, 1)
        codes = {first.replace(day=day).isoformat(): 3 for day in range(1, 17)}
        counts, estimated = month_conditions(first, codes)
        self.assertEqual((counts, estimated), ((21, 5, 3), 13))
        ring = precipitation_overview(first, (counts, estimated), ())
        self.assertIn("<strong>Luty</strong>", ring)
        self.assertIn("Szacunek", ring)

        codes.update({first.replace(day=day).isoformat(): 99 for day in range(17, 30)})
        codes["2028-03-01"] = 61
        complete = month_conditions(first.replace(day=29), codes)
        self.assertEqual(complete, ((16, 0, 13), 0))
        self.assertNotIn("Szacunek", precipitation_overview(first, complete, ()))

        del codes["2028-02-02"]
        missing = month_conditions(first.replace(day=29), codes)
        self.assertIsNone(missing)
        self.assertIn("<strong>7 dni</strong>", precipitation_overview(first, missing, [3] * 7))

    def test_imgw_warnings_city_scope_and_local_hours(self):
        from imgw_warnings import select_warnings
        from weather_station import render_warnings

        now = dt.datetime(2026, 12, 2, 22, tzinfo=TZ)
        alert = {"nazwa_zdarzenia": "Opady marznące", "stopien": "1", "teryt": ["0462"],
                 "obowiazuje_od": "2026-12-03 01:00:00", "obowiazuje_do": "2026-12-03 12:00:00"}
        active = dict(alert, nazwa_zdarzenia="Burze", stopien="2",
                      obowiazuje_od="2026-12-02 21:00:00")
        distant = dict(alert, obowiazuje_od="2026-12-03 11:00:00")
        expired = dict(alert, obowiazuje_do="2026-12-02 22:00:00",
                       obowiazuje_od="2026-12-02 20:00:00")
        warnings = select_warnings([alert, alert, active, distant, expired,
                                    dict(alert, teryt=["0406"]), {}], now)
        self.assertEqual([w.name for w in warnings], ["Burze", "Opady marznące"])
        strip, hero = render_warnings(warnings, now)
        self.assertIn("od <strong>03.12 01:00</strong>", strip)
        self.assertIn("do <strong>03.12 12:00</strong>", strip)
        self.assertIn('aria-label="Burze"', hero)
        self.assertEqual(render_warnings([], now), ("", ""))

    def test_hydro_scope_and_open_ended_notice(self):
        from imgw_warnings import select_hydro
        from weather_station import render_warnings
        area = {"wojewodztwo": "kujawsko-pomorskie", "kod_zlewni": ["R_G_KP_2_C"]}
        row = {"obszary": [area], "zdarzenie": "Susza hydrologiczna", "stopień": "-1",
               "data_od": "2026-07-01 10:00:00", "data_do": "9999-12-31 23:59:59"}
        now = dt.datetime(2026, 12, 3, 12, tzinfo=TZ)
        other = dict(area, kod_zlewni=["R_G_KP_2_B"], opis="kujawsko-pomorskie, Wisła od Włocławka do Torunia (rz)")
        local = dict(area, kod_zlewni=[], opis="kujawsko-pomorskie, Wisła od Torunia do Tczewa (zl), wezbranie")
        self.assertFalse(select_hydro([dict(row, obszary=[other]), dict(row, data_do="2026-12-02 18:00")], now))
        found = select_hydro([row, dict(row, obszary=[local])], now)
        self.assertEqual(len(found), 1)
        strip, _ = render_warnings(list(found), now)
        self.assertIn("Dolina Dolnej Wisły · susza hydrologiczna", strip)
        self.assertIn("do odwołania", strip)
        self.assertNotIn("notice-degree", strip)

    def test_daytime_mist_and_sun_shading(self):
        from weather_station import weather_svg, wmo_info
        from weather_symbols import om_context

        def context(visibility, humidity=96, day=1, clouds=30, code=1):
            return om_context(code, 0, 0, 0, day, clouds, visibility, humidity)

        for visibility, color in [(1000, '#555'), (2000, '#777'), (3500, '#999'), (5000, '#999')]:
            detail = context(visibility)
            self.assertEqual(wmo_info(1, detail)[0], 'Możliwe zamglenie')
            for size in (34, 192):
                self.assertIn(f'stroke="{color}"', weather_svg(1, 21, size, detail))
        for detail in (context(999), context(5001), context(None), context(2000, humidity=94),
                       context(2000, day=0), context(2000, clouds=75), context(2000, code=45),
                       context(2000, code=48), context(2000, code=61)):
            self.assertNotIn('mist_visibility', detail)
        for temp, color in [(17, '#fff'), (18, '#aaa'), (30, '#555')]:
            self.assertIn(f'fill="{color}"', weather_svg(0, temp))
            self.assertIn(f'fill="{color}"', weather_svg(1, temp, context=context(2000)))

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

    def test_private_hourly_schedule(self):
        start = dt.datetime(2026, 12, 3, 10, 20, tzinfo=TZ)
        with patch.dict("os.environ", {"KINDLE_REFRESH_MINUTES_UTC": "17"}):
            self.assertEqual(next_update(start).astimezone(TZ), start.replace(hour=11, minute=17))

    def test_display_hour_departure_window(self):
        from transit import departure_window_start

        with patch.dict("os.environ", {"KINDLE_HOURLY_DISPLAY": "1"}):
            winter = dt.datetime(2026, 12, 3, 11, 50, tzinfo=TZ)
            self.assertEqual(departure_window_start(winter), winter.replace(hour=12, minute=0))
            self.assertEqual(next_update(departure_window_start(winter)).astimezone(TZ),
                             winter.replace(hour=13, minute=0))
            summer = dt.datetime(2026, 7, 3, 23, 50, tzinfo=TZ)
            midnight = summer.replace(hour=0, minute=0) + dt.timedelta(days=1)
            self.assertEqual(departure_window_start(summer), midnight)
            self.assertEqual(next_update(midnight).astimezone(TZ), midnight.replace(hour=1))
            self.assertEqual(next_update(midnight.replace(hour=1)).astimezone(TZ), midnight.replace(hour=7))

    def test_device_validation(self):
        from weather_station import sensor_battery_icon

        now = dt.datetime(2026, 11, 29, 17, tzinfo=TZ)
        current = now.isoformat()
        old = (now - dt.timedelta(hours=3)).isoformat()
        expired = (now - dt.timedelta(hours=13)).isoformat()
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp, "devices.json")
            src.write_text(json.dumps({
                "outdoor": {"measured_at": current, "temperature_c": 0, "battery_pct": 10},
                "living": {"measured_at": old, "temperature_c": 23, "battery_state": "low"},
                "bedroom": {"measured_at": current, "temperature_c": 23, "humidity_pct": 101,
                            "battery_pct": 3, "battery_at": expired},
                "child": {"measured_at": current, "battery_pct": 0},
                "kindle": {"measured_at": current, "battery_pct": 0},
            }))
            with patch.dict("os.environ", {"DEVICE_READINGS_FILE": str(src)}, clear=True):
                sensors, battery, sensor_batteries = device_readings(now)
        self.assertEqual(sensors, {"outdoor": (0, None), "bedroom": (23, None)})
        self.assertEqual(battery, 0)
        self.assertEqual(sensor_batteries, {"outdoor": (10, None), "living": (None, "low"),
                                            "child": (0, None)})
        self.assertIn("Słaba bateria (10%)", sensor_battery_icon("Balkon", sensor_batteries["outdoor"]))
        self.assertIn("Słaba bateria", sensor_battery_icon("Salon", (None, "low")))
        self.assertIn("Wymień baterię (3%)", sensor_battery_icon("Salon", (3, None)))
        self.assertIn("Wymień baterię (0%)", sensor_battery_icon("Pokój dziecka", sensor_batteries["child"]))
        self.assertEqual(sensor_battery_icon("Salon", (11, "low")), "")
        self.assertEqual(sensor_battery_icon("Salon", (None, "middle")), "")

    def test_tuya_battery_percent_or_device_state(self):
        from tuya_readings import readings

        stamp = dt.datetime(2026, 12, 3, 0, tzinfo=TZ).timestamp()
        percent_spec = SimpleNamespace(values='{"unit": "%", "scale": 1}')
        voltage_spec = SimpleNamespace(values='{"unit": "mV", "scale": 0}')
        devices = [
            SimpleNamespace(name="Balkon", online=True, update_time=stamp,
                            status={"battery_percentage": 0}, status_range={}),
            SimpleNamespace(name="Salon", online=True, update_time=stamp,
                            status={"va_battery": 95}, status_range={"va_battery": percent_spec}),
            SimpleNamespace(name="Sypialnia", online=True, update_time=stamp,
                            status={"battery_value": 3, "battery_state": "LOW"},
                            status_range={"battery_value": voltage_spec}),
            SimpleNamespace(name="Sypialnia dziecka", online=False, update_time=stamp,
                            status={"battery_state": "low"}, status_range={}),
        ]
        result = readings(devices)
        self.assertEqual(result["outdoor"]["battery_pct"], 0)
        self.assertEqual(result["living"]["battery_pct"], 9.5)
        self.assertNotIn("battery_pct", result["bedroom"])
        self.assertEqual(result["bedroom"]["battery_state"], "low")
        self.assertNotIn("child", result)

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

    def test_november_21_verified_departures(self):
        from transit import november_21_rows

        weekday, saturday, sunday = november_21_rows()
        self.assertEqual([len(day) for day in (weekday, saturday, sunday)], [19, 18, 18])
        self.assertIn((7 * 60 + 31, "Przychodnie"), weekday)
        self.assertIn((22 * 60 + 39, "Przychodnie"), weekday)
        self.assertIn((12 * 60 + 35, "Przychodnie"), sunday)

    def test_moon_times_stay_within_warsaw_day(self):
        from data_providers import moon_times

        # This UTC instant is already December 1 in Warsaw.
        rise, setting, visible = moon_times(dt.datetime(2026, 11, 30, 23, 30,
                                                        tzinfo=dt.timezone.utc))
        self.assertIsNone(rise)
        self.assertEqual(setting.date(), dt.date(2026, 12, 1))
        self.assertEqual(setting.tzinfo, TZ)
        self.assertEqual(visible, setting - setting.replace(hour=0, minute=0, second=0, microsecond=0))

        rise, setting, visible = moon_times(dt.datetime(2026, 12, 2, 20, tzinfo=TZ))
        self.assertEqual(rise.date(), setting.date())
        self.assertEqual(rise.hour, 0)
        self.assertEqual(visible, setting - rise)

        rise, setting, visible = moon_times(dt.datetime(2026, 6, 23, 20, tzinfo=TZ))
        self.assertLess(setting, rise)
        start = dt.datetime(2026, 6, 23, tzinfo=TZ)
        self.assertEqual(visible, setting - start + (start + dt.timedelta(days=1) - rise))

    def test_dew_point(self):
        from data_providers import dew_point

        self.assertAlmostEqual(dew_point(20, 50), 9.3, places=1)
        self.assertAlmostEqual(dew_point(-12, 100), -12)
        self.assertIsNone(dew_point(20, 0))
        self.assertIsNone(dew_point(None, 50))

    def test_timetable_index_excludes_line_r(self):
        from bs4 import BeautifulSoup
        from transit import LINES, ROOT, versions

        page = BeautifulSoup("""
            <div class="elementor-icon-box-content">
                <h3><a href="/R-01-07-2026.pdf">Linia sezonowa R</a></h3>
                <p>od 1 lipca do 31 sierpnia 2026</p>
            </div>
            <div class="elementor-icon-box-content">
                <h3><a href="/N-01-07-2026.pdf">Linia nocna N</a></h3>
            </div>
        """, "html.parser")
        self.assertNotIn("R", LINES)
        self.assertEqual(versions(page), {
            "N": [(dt.date(2026, 7, 1), None, ROOT + "/N-01-07-2026.pdf")],
        })

    def test_dated_closure_only_for_affected_stop_and_direction(self):
        from bs4 import BeautifulSoup
        from transit import dated_stop_closures

        html = ("<p>30.11.2026 r., w godzinach 08:00–15:00, z użytkowania zostaną "
                "wyłączone następujące PRZYSTANKI AUTOBUSOWE:</p><ul>"
                "<li>Korczaka / Wyspiańskiego – do centrum</li>"
                "<li>Śniadeckich – z centrum</li>"
                "<li>Chełmińska / Kraszewskiego – w obu kierunkach</li></ul>")
        closures = dated_stop_closures(BeautifulSoup(html, "html.parser"), TZ)
        self.assertEqual(closures, [(2, dt.datetime(2026, 11, 30, 8, tzinfo=TZ),
                                    dt.datetime(2026, 11, 30, 15, tzinfo=TZ))])

    def test_ovation_requires_temporal_match(self):
        from data_providers import stamp
        from sky_events import ovation_index

        now = dt.datetime(2026, 11, 30, 20, tzinfo=dt.timezone.utc)
        payload = {"Observation Time": "2026-11-30T19:50Z",
                   "Forecast Time": "2026-11-30T20:25Z",
                   "coordinates": [[19, 53, 8]]}
        def fetch(url):
            return payload
        self.assertEqual(ovation_index(now, 53.4, 18.7, fetch, stamp, now), 8)
        self.assertIsNone(ovation_index(now, 53.4, 18.7, fetch, stamp,
                                        now + dt.timedelta(hours=3)))


    def test_iss_alert_rejects_low_short_eclipsed_and_distant_passes(self):
        from sky_events import next_observable_iss_pass

        def simulate(peak_time, height=60, falloff=0.25, eclipsed=False, sun=-10, now=900):
            def sample(seconds):
                return height - abs(seconds - peak_time) * falloff, sun, eclipsed
            return next_observable_iss_pass(sample, now)

        self.assertIsNone(simulate(4700))
        self.assertIsNone(simulate(1800, height=39, falloff=0.10))
        self.assertIsNone(simulate(1800, falloff=1))
        self.assertIsNone(simulate(1800, eclipsed=True))
        self.assertIsNone(simulate(1800, sun=-3))
        self.assertIsNone(simulate(1800, now=1930))
        begin, finish, peak, height = simulate(1800)
        self.assertGreaterEqual(finish-begin, 120)
        self.assertAlmostEqual(peak, 1800, delta=1)
        self.assertGreaterEqual(height, 59)
        self.assertIsNotNone(simulate(4639))

    def test_storm_forms_survive_normalization_and_render(self):
        from weather_symbols import met_context, om_context
        from weather_station import precipitation_bar, weather_svg, wmo_info
        for kind, word in [('rain', 'deszczem'), ('snow', 'śnieżna'), ('sleet', 'śniegiem')]:
            context = met_context(kind + 'andthunder')
            self.assertIn(word, wmo_info(95, context)[0])
            self.assertIn('bar-' + kind, precipitation_bar(95, context))
            self.assertNotEqual(weather_svg(95, context=context), weather_svg(95))
        self.assertEqual(wmo_info(97)[0], 'Silna burza')
        self.assertEqual(om_context(97, 0, 0, 2, 0, 98)['kind'], 'snow')
        self.assertIsNone(om_context(95, 1, None, 0, 1, 90)['kind'])
        self.assertNotEqual(weather_svg(95), weather_svg(97))
        self.assertNotEqual(weather_svg(45), weather_svg(48))
        self.assertNotEqual(weather_svg(80, context=met_context('rainshowers_day')),
                            weather_svg(80, context=met_context('rainshowers_night')))

    def test_precipitation_drop_uses_current_code_intensity(self):
        from weather_station import precipitation_icon
        from xml.etree import ElementTree as ET

        for codes, top in [((0, 45), None), ((51, 61, 66, 80), "13"),
                           ((53, 63, 81), "9.5"), ((55, 65, 67, 82), "0")]:
            for code in codes:
                icon = ET.fromstring(precipitation_icon(code))
                self.assertEqual(icon.tag, "svg")
                fill = icon.find("svg")
                self.assertEqual(fill.get("y") if fill is not None else None, top)
        for code in (None, 68, 95, 97, 99):
            self.assertEqual(ET.fromstring(precipitation_icon(code)).text, "—")
