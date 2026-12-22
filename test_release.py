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

    def test_meteor_expiry(self):
        import sky_events as sky
        # Always-visible sky isolates the calendar from local weather.
        ephem = SimpleNamespace(J2000=0, FixedBody=lambda: SimpleNamespace(
            alt=1, compute=lambda site: None), Sun=lambda site: SimpleNamespace(alt=-1),
            Moon=lambda site: SimpleNamespace(alt=-1, phase=0))

        def names(stamp):
            now = dt.datetime.fromisoformat(stamp).astimezone(dt.timezone.utc)
            return [e[0] for e in sky.meteor_events(now, lambda t: t, ephem, lambda t: 0)]

        self.assertIn("Geminidy", names("2026-12-14T15:00:00+01:00"))
        for stamp in ("2026-12-14T15:01:00+01:00", "2026-12-16T18:21:00+01:00"):
            self.assertNotIn("Geminidy", names(stamp))
        self.assertIn("Perseidy", names("2026-08-13T05:59:00+02:00"))
        self.assertNotIn("Perseidy", names("2026-08-13T06:00:00+02:00"))
        self.assertIn("Orionidy", names("2026-10-21T23:59:00+02:00"))
        self.assertNotIn("Orionidy", names("2026-10-22T00:00:00+02:00"))
        self.assertIn("Leonidy", names("2026-11-18T00:44:00+01:00"))
        self.assertNotIn("Leonidy", names("2026-11-18T00:46:00+01:00"))
        self.assertNotIn("Geminidy", names("2027-12-15T00:01:00+01:00"))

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

    def test_midnight_stop_closure(self):
        from bs4 import BeautifulSoup
        from transit import dated_stop_closures
        body = ("<p>31.12.2026 r., w godzinach 23:30–01:20, z użytkowania zostaną "
                "wyłączone następujące przystanki autobusowe:</p>"
                "<ul><li>Śniadeckich – w obu kierunkach</li></ul>")
        self.assertEqual(dated_stop_closures(BeautifulSoup(body, "html.parser"), TZ),
                         [(1, dt.datetime(2026, 12, 31, 23, 30, tzinfo=TZ),
                           dt.datetime(2027, 1, 1, 1, 20, tzinfo=TZ))])

    def test_invalid_rss_entry_does_not_discard_other_detours(self):
        import transit
        feed = """<rss><channel><item><title>Zmiana</title></item>
          <item xmlns:content="http://purl.org/rss/1.0/modules/content/">
          <title>Objazd</title><pubDate>Mon, 14 Dec 2026 10:00:00 +0100</pubDate>
          <content:encoded><![CDATA[<p>14.12.2026 w godzinach 23:30–01:00 linie 19 i N pojadą objazdem.</p>]]></content:encoded>
          </item></channel></rss>"""
        with patch.object(transit, "get", return_value=SimpleNamespace(content=feed.encode())):
            changes = transit.recent_notices(dt.datetime(2026, 12, 14, 14, tzinfo=TZ))[3]
        self.assertEqual([(line, end.day) for line, _, end in changes], [("19", 15), ("N", 15)])

    def test_display_plan_all_slots(self):
        import transit
        expected = tuple(range(0, 61, 30)) + tuple(range(330, 1440, 30))
        self.assertEqual(transit.LOCAL_DISPLAY_MINUTES, expected)
        self.assertEqual(len(expected), 40)
        for date in (dt.date(2027, 3, 28), dt.date(2027, 10, 31)):
            start = dt.datetime.combine(date, dt.time(), TZ)
            for minute in transit.LOCAL_DISPLAY_MINUTES:
                slot = start + dt.timedelta(minutes=minute)
                with patch.dict("os.environ", {"KINDLE_LOCAL_DISPLAY":"1", "KINDLE_SCHEDULE_CRON":"scheduled"}):
                    self.assertEqual(transit.departure_window_start(slot-dt.timedelta(minutes=7)), slot)
                    gap = 270 if minute == 60 else 30
                    self.assertEqual(transit.next_update(slot), slot + dt.timedelta(minutes=gap))

    def test_midnight_expiry_and_overnight_n(self):
        import transit
        now = dt.datetime(2026, 12, 31, 23, tzinfo=TZ)
        index = {line: [(now.date(), None if line == "N" else now.date(), line)]
                 for line in transit.LINES}
        def scan(url, line):
            return [[(40, "Poniatowskiego"), (330, "Poniatowskiego")]]*3 if line == "N" else [[],[],[]]
        with patch.dict("os.environ", {"KINDLE_LOCAL_DISPLAY":"1","KINDLE_SCHEDULE_CRON":""}), \
             patch.object(transit, "get", return_value=SimpleNamespace(content=b"x")), \
             patch.object(transit, "versions", return_value=index), \
             patch.object(transit, "recent_notices", return_value=([],{},[],[])), \
             patch.object(transit, "read_line", side_effect=scan):
            groups, unavailable, _ = transit.departure_board(now)
        self.assertFalse(any(unavailable))
        self.assertEqual(groups[2], [(dt.datetime(2027, 1, 1, 0, 40, tzinfo=TZ), "N", "Poniatowskiego")])

    def test_blank_render_preserves_previous_board(self):
        from PIL import Image
        import weather_station
        def blank(command, **kwargs):
            path = next(x.split("=", 1)[1] for x in command if x.startswith("--screenshot="))
            Image.new("L", (800,600), 255).save(path)
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", {"CHROMIUM_BIN":"mock"}), \
             patch.object(weather_station.subprocess, "run", side_effect=blank):
            target = Path(tmp, "previous.png")
            target.write_bytes(b"previous")
            with self.assertRaises(ValueError):
                weather_station.render_png(target)
            self.assertEqual(target.read_bytes(), b"previous")

    def test_missing_lunar_texture_keeps_phase(self):
        from weather_station import realistic_moon_img
        with patch("weather_station.Image.open", side_effect=OSError):
            crescent = realistic_moon_img(20, True, 60)
            self.assertIn('width="60"', crescent)
            self.assertNotEqual(crescent, realistic_moon_img(20, False, 60))

    def test_battery_thresholds(self):
        from weather_station import sensor_battery_icon
        for pct in (11, 80, 100):
            self.assertEqual(sensor_battery_icon("Salon", (pct, None)), "")
        for pct in (4, 10):
            self.assertIn("Słaba bateria", sensor_battery_icon("Salon", (pct, None)))
        for pct in (0, 3):
            self.assertIn("Wymień baterię", sensor_battery_icon("Salon", (pct, None)))

    def test_calendar_priorities(self):
        from calendar_pl import occasions
        from data_providers import SPECIAL_DAYS
        with patch("calendar_pl.daily_extra", return_value="Święto dodatkowe") as remote:
            for month, day, label in [(9,26,"Światowy Dzień Królika"), (12,14,"Dzień Małpy"), (5,26,"Dzień Matki"),
                                      (5,3,"Święto Konstytucji 3 Maja"), (4,5,"Wielkanoc"),
                                      (6,23,"Dzień Ojca"), (12,24,"Wigilia")]:
                self.assertEqual(occasions(dt.datetime(2026,month,day,tzinfo=TZ), SPECIAL_DAYS, None), label)
            remote.assert_not_called()
            self.assertEqual(occasions(dt.datetime(2026,2,2,tzinfo=TZ),SPECIAL_DAYS,None),"Święto dodatkowe")

    def test_daily_calendar_cache(self):
        from calendar_pl import daily_extra
        page = '<h3>Nietypowe święta:</h3><a>Dzień Herbaty</a><h3>Inne</h3><a>Dzień X</a>'
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", {"ALFA_OCCASIONS_CACHE":tmp+"/cal.json"}), patch("requests.get") as fetch:
            fetch.return_value.content = page
            self.assertEqual(daily_extra(dt.date(2026,12,15)), "Dzień Herbaty")
            self.assertEqual(daily_extra(dt.date(2026,12,15)), "Dzień Herbaty")
            self.assertEqual(fetch.call_count,1)
            daily_extra(dt.date(2026,12,16))
            self.assertEqual(fetch.call_count,2)

    def test_wiki_backup(self):
        from calendar_pl import daily_extra
        page = """<h2><span>Święta</span></h2><ul><li>Jemen – Dzień B</li>
        <li>Międzynarodowe<ul><li>Europejski Dzień Języków</li></ul></li>
        <li>Polska<ul><li>Ogólnopolski Dzień Aptekarza<sup>[2]</sup> (opis)</li></ul></li>
        </ul><h2>Wydarzenia</h2><li>Polska – Dzień A</li>"""
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", {"ALFA_OCCASIONS_CACHE":tmp+"/cal.json"}), patch("requests.get") as fetch:
            fetch.return_value.content = page.encode()
            for _ in range(2):
                self.assertEqual(daily_extra(dt.date(2026,9,26)), "Ogólnopolski Dzień Aptekarza")
            self.assertEqual(fetch.call_count, 2)
            self.assertIn("26_września", fetch.call_args.args[0])

    def test_wiki_scope(self):
        from calendar_pl import parse_wikipedia
        self.assertEqual(parse_wikipedia("<h2>Święta</h2><li>Polska – Dzień Testowy</li>"), "Dzień Testowy")
        self.assertEqual(parse_wikipedia("<h2>Święta</h2><li>Jemen – Dzień Testowy</li>"), "")


    def test_calendar_rejects_malformed_cached_names(self):
        from calendar_pl import daily_extra
        day = dt.date(2027, 9, 25)
        page = '<h3>Nietypowe święta:</h3><a>Dzień Testowy</a>'
        for invalid in ("   ", "x"*69, "abc", "Dzień\nTestowy"):
            with self.subTest(invalid=invalid), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp, "cal.json")
                path.write_text(json.dumps({"date": day.isoformat(), "name": invalid}))
                with patch.dict("os.environ", {"ALFA_OCCASIONS_CACHE": str(path)}), patch("requests.get") as fetch:
                    fetch.return_value.content = page
                    self.assertEqual(daily_extra(day), "Dzień Testowy")
                    self.assertIn("kartka-z-kalendarza-25-wrzesnia-2027", fetch.call_args.args[0])
                    self.assertEqual(daily_extra(day), "Dzień Testowy")
                    self.assertEqual(fetch.call_count, 1)

    def test_daily_calendar_requests_explicit_year(self):
        from calendar_pl import daily_extra
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", {"ALFA_OCCASIONS_CACHE":tmp+"/cal.json"}), patch("requests.get") as fetch:
            fetch.return_value.content = '<h3>Nietypowe święta:</h3><a>Dzień Testowy</a>'
            self.assertEqual(daily_extra(dt.date(2027, 1, 2)), "Dzień Testowy")
            self.assertIn("kartka-z-kalendarza-2-stycznia-2027", fetch.call_args.args[0])


    def test_rabbit_day_moves_with_year(self):
        from calendar_pl import occasions
        with patch("calendar_pl.daily_extra", return_value=""):
            for year, day in ((2026, 26), (2027, 25), (2028, 30)):
                self.assertEqual(occasions(dt.datetime(year, 9, day, tzinfo=TZ), {}, None),
                                 "Światowy Dzień Królika")
            self.assertEqual(occasions(dt.datetime(2027, 9, 26, tzinfo=TZ), {}, None), "")
            self.assertEqual(occasions(dt.datetime(2028, 9, 23, tzinfo=TZ), {}, None), "")

    def test_calendar_ticks_and_sparse_labels(self):
        from weather_station import conditions_strip
        for days in (7, 28, 29, 30, 31):
            for snow in range(days+1):
                for rain in range(days-snow+1):
                    dry = days-snow-rain
                    bar = conditions_strip("Test", (dry, rain, snow), "Test")
                    self.assertEqual(bar.count('<i style='), days-1)
                    self.assertEqual(bar.count('height:6px'), (days-1)//5)
                    self.assertEqual(bar.count('data-count='), sum(n>0 for n in (dry,rain,snow)))
        bar = conditions_strip("Test", (26,4,1), "Test")
        self.assertIn('<span></span>', bar)
        self.assertIn('<span>4</span>', bar)
        self.assertIn('<span>Sucho 26</span>', bar)

    def test_wind_pointer(self):
        from weather_station import wind_pointer
        for i, label in enumerate("N NE E SE S SW W NW".split()):
            self.assertIn("</svg>"+label+"</aside>", wind_pointer(45*i, 15))
        self.assertEqual(wind_pointer(None, 15), "")
        self.assertEqual(wind_pointer(90, 0), "")
        self.assertIn("</svg>N</aside>", wind_pointer(359, 15))

    def test_solar_day_and_twilight(self):
        import data_providers as dp
        if not dp.ephem:
            self.skipTest("ephem")
        now=dt.datetime(2026,12,22,12,tzinfo=TZ)
        s=dp.solar_panel(now)
        self.assertTrue(s['daylight'])
        self.assertLess(s['dawn'],s['rise'])
        self.assertLess(s['golden'],s['setting'])
        self.assertLess(s['setting'],s['blue'])
        self.assertLess(s['blue'],s['dusk'])
        self.assertTrue(dp.solar_panel(now.replace(hour=21))['tomorrow'])

    def test_optional_values_and_dst(self):
        import data_providers as dp
        for month,day,total in [(3,29,23),(10,25,25),(12,22,24)]:
            now=dt.datetime(2026,month,day,12,tzinfo=TZ)
            times=[now.astimezone(dp.UTC)+dt.timedelta(hours=i) for i in range(-24,48)]
            h={'sunshine_duration':[60]*72,'temperature_2m':list(range(72))}
            c={'time':now.isoformat(),'shortwave_radiation_instant':0,'snow_depth':-1,'wind_gusts_10m':None}
            data=dp.adaptive_forecast(now,c,h,times,24)
            self.assertEqual((data['sun0'],data['sun1'],data['trend'],data['watts']),(total,24,3,0))
            self.assertNotIn('gust',data)
            self.assertNotIn('depth',data)
            h['sunshine_duration'][24]=None
            self.assertNotIn('sun0',dp.adaptive_forecast(now,{},h,times,24))
            h['sunshine_duration']=[0]*72
            self.assertEqual(dp.adaptive_forecast(now,{},h,times,24)['sun0'],0)

    def test_hourly_intervals(self):
        import data_providers as dp
        now=dt.datetime(2026,12,22,12,30,tzinfo=TZ)
        h={'time':[(now.replace(minute=0)+dt.timedelta(hours=i)).isoformat() for i in range(6)],'weather_code':[3,61,61,3,3,3]}
        self.assertIn('13:00',dp.rain_label(now,[0,1,1,0,0],h,3))
        self.assertIn('15:00',dp.rain_label(now,[1,1,1,0,0],h,61))
        self.assertEqual(dp.rain_label(now,[None,0,1,0,0],h,61),'Opady 5 h')

    def test_open_meteo_optional_fields(self):
        import data_providers as dp
        now=dt.datetime(2026,12,22,12,tzinfo=TZ)
        hours=[(now.astimezone(dp.UTC)+dt.timedelta(hours=i)).isoformat() for i in range(-24,216)]
        h={'time':hours,'weather_code':[3]*240,'sunshine_duration':[600]*240}
        c={'time':now.isoformat(),'shortwave_radiation_instant':14,'wind_gusts_10m':34,'snow_depth':0.04}
        with patch.object(dp,'get_json',return_value={'current':c,'hourly':h}) as fetch:
            data=dp.open_meteo(now)['adaptive']
            self.assertEqual(fetch.call_count,1)
            self.assertIn('shortwave_radiation_instant',fetch.call_args.kwargs['params']['current'])
            self.assertEqual((data['watts'],data['gust'],data['depth'],data['sun0']),(14,34,.04,240))

    def test_temperature_trend(self):
        from weather_station import temperature_trend
        for value, text, level in [(1.2, "+1,2°C", 4), (-0.2, "−0,2°C", 13),
                                    (0, "Bez zmian", 8.5), (-0.01, "Bez zmian", 8.5)]:
            tag = temperature_trend(value)
            self.assertIn(f"M6.5 {level}V16.5", tag)
            self.assertIn(f"<b>{text}</b> w 3 h", tag)
        for missing in (None, float('nan'), float('inf')):
            self.assertEqual(temperature_trend(missing), "")
