"""Local visibility from fresh orbital elements and geometric ephemerides."""
from datetime import timedelta, timezone
import math

import requests

from lunar_conjunctions import minimum, windows


def next_observable_iss_pass(sample, now_offset):
    """Select a near-term pass with a sustained, high, sunlit arc."""
    lead = 60 * 60
    minimum_altitude, peak_altitude = 25, 40

    def state(seconds):
        altitude, sun_altitude, eclipsed = sample(seconds)
        # windows() uses a shared 5° elevation cutoff and −6° solar cutoff.
        elevation = altitude - minimum_altitude + 5
        return (9 if eclipsed else 0, elevation, elevation, sun_altitude)

    # A pass starting just inside the alert window may end several minutes later.
    end = now_offset + lead + 15 * 60
    for begin, finish in windows(state, 0, end, step=5):
        if begin > now_offset + lead:
            break
        if finish - begin < 120 or finish - max(begin, now_offset) < 60:
            continue
        peak, negative_altitude = minimum(lambda t: (-sample(t)[0],), begin,
                                          max(begin, finish-1), step=10)
        if -negative_altitude >= peak_altitude:
            return begin, finish, peak, -negative_altitude
    return None


def _iss_orbit(now, ephem):
    """Reuse a validated TLE for 6 h. Never extend the epoch limit on failure."""
    from pathlib import Path
    from datetime import datetime
    cache = Path("iss-orbit.tle")
    utc = now.astimezone(timezone.utc)

    def decode(text):
        name, first, second = text.strip().splitlines()
        if first[2:7] != "25544" or second[2:7] != "25544":
            raise ValueError("Nieprawidłowy identyfikator ISS")
        iss = ephem.readtle(name, first, second)
        epoch = iss._epoch.datetime().replace(tzinfo=timezone.utc)
        if abs(utc - epoch) > timedelta(days=3):
            raise ValueError("Nieaktualna orbita ISS")
        return iss

    saved = None
    try:
        stamp, data = cache.read_text("ascii").split("\n", 1)
        age = utc - datetime.fromtimestamp(int(stamp), timezone.utc)
        if timedelta() <= age <= timedelta(days=3):
            saved = decode(data)
            if age < timedelta(hours=6):
                return saved
    except (OSError, ValueError, OverflowError, RuntimeError):
        pass
    try:
        response = requests.get(
            "https://celestrak.org/NORAD/elements/gp.php",
            params={"CATNR": 25544, "FORMAT": "TLE"}, timeout=(4, 8))
        response.raise_for_status()
        orbit = decode(response.text)
    except (requests.RequestException, ValueError, RuntimeError) as exc:
        if saved is not None:
            print("ISS: wykorzystano sprawdzoną kopię orbity")
            return saved
        raise ValueError("Brak aktualnej orbity ISS") from exc
    try:
        pending = cache.with_suffix(".tmp")
        pending.write_text(f"{int(utc.timestamp())}\n{response.text}", encoding="ascii")
        pending.replace(cache)
    except (OSError, UnicodeError):
        print("ISS: nie zapisano kopii orbity")
    return orbit


def iss_events(now, observer_at, ephem, clouds):
    # The visibility filter requires the Sun below -6 degrees. Check the
    # whole search interval including the 15 minute margins before fetching.
    if all(float(ephem.Sun(observer_at(now + timedelta(minutes=m))).alt) > 0
           for m in range(-15, 76, 15)):
        return []
    iss = _iss_orbit(now, ephem)
    origin = now.astimezone(timezone.utc)
    start = origin - timedelta(minutes=15)

    def sample(seconds):
        when = start + timedelta(seconds=seconds)
        observer = observer_at(when)
        iss.compute(observer)
        return (math.degrees(float(iss.alt)),
                math.degrees(float(ephem.Sun(observer).alt)),
                iss.eclipsed)

    selected = next_observable_iss_pass(sample, (origin-start).total_seconds())
    if selected is None:
        return []
    a, b, peak, altitude = selected
    begin, finish = (start+timedelta(seconds=x) for x in (a,b))
    peak_time = start + timedelta(seconds=peak)
    cover = clouds(peak_time)
    suffix = " · chmury" if cover is not None and cover >= 75 else ""
    return [("ISS", f"{altitude:.0f}°{suffix}", {
        "observation_start": begin, "observation_end": finish, "peak_time": peak_time,
    })]


def observable_window(start, end, predicate, step=60):
    """Find the first visible subinterval, refining horizon crossings."""
    if end <= start:
        return None
    previous = start
    active = start if predicate(start) else None
    while previous < end:
        current = min(end, previous + timedelta(seconds=step))
        visible = predicate(current)
        if visible != (active is not None):
            lo, hi = previous, current
            while hi - lo > timedelta(seconds=1):
                middle = lo + (hi-lo)/2
                if predicate(middle) == visible:
                    hi = middle
                else:
                    lo = middle
            if active is not None:
                return active, hi
            active = hi
        previous = current
    return (active, end) if active is not None and active < end else None


def geometric_events(now, lat, lon, observer_at, ephem, clouds):
    import astronomy as a

    now = now.astimezone(timezone.utc)
    start, end = now - timedelta(days=1), now + timedelta(hours=18)
    time = a.Time(start.strftime("%Y-%m-%dT%H:%M:%SZ"))
    site = a.Observer(lat, lon, 0)
    events = []

    def utc(value):
        return value.Utc().replace(tzinfo=timezone.utc)

    def above(body, when, minimum_alt=0):
        return math.degrees(float(body(observer_at(when)).alt)) >= minimum_alt

    def record(title, label, window, peak):
        if not window or window[1] <= now or window[0] >= end:
            return
        begin, finish = window
        timing = {"observation_start": begin, "observation_end": finish}
        if begin <= peak < finish:
            timing["peak_time"] = peak
            label += f" · max {peak.astimezone(local_tz):%H:%M}"
        cover = clouds(max(begin, now))
        if cover is not None and cover >= 75:
            label += " · chmury"
        events.append((title, label, timing))

    from zoneinfo import ZoneInfo
    local_tz = ZoneInfo("Europe/Warsaw")
    lunar = a.SearchLunarEclipse(time)
    peak = utc(lunar.peak)
    if start <= peak <= end + timedelta(hours=6):
        half = timedelta(minutes=lunar.sd_partial or lunar.sd_penum)
        window = observable_window(max(start, peak-half), peak+half, lambda t: above(ephem.Moon,t))
        labels = {a.EclipseKind.Total: "Całkowite", a.EclipseKind.Partial: "Częściowe",
                  a.EclipseKind.Penumbral: "Półcieniowe"}
        record("Zaćmienie Księżyca", labels[lunar.kind], window, peak)

    # Solar eclipses only occur at new moon. Avoid searching distant local eclipses every run.
    new = ephem.next_new_moon(start.replace(tzinfo=None)).datetime().replace(tzinfo=timezone.utc)
    if new <= end + timedelta(hours=6):
        solar = a.SearchLocalSolarEclipse(time, site)
        peak = utc(solar.peak.time)
        if start <= peak <= end + timedelta(hours=6):
            window = observable_window(utc(solar.partial_begin.time), utc(solar.partial_end.time),
                                       lambda t: above(ephem.Sun,t))
            label = f"{solar.obscuration:.0%} · filtr słoneczny"
            record("Zaćmienie Słońca", label, window, peak)
    for body, planet in ((a.Body.Mercury, "Merkurego"), (a.Body.Venus, "Wenus")):
        transit = a.SearchTransit(body, time)
        peak = utc(transit.peak)
        if start <= peak <= end + timedelta(hours=8):
            window = observable_window(utc(transit.start), utc(transit.finish),
                                       lambda t: above(ephem.Sun,t))
            record("Tranzyt "+planet, "Filtr słoneczny", window, peak)

    for name, title in (("Mars","Marsa"), ("Jupiter","Jowisza"), ("Saturn","Saturna"),
                        ("Uranus","Urana"), ("Neptune","Neptuna")):
        peak = utc(a.SearchRelativeLongitude(getattr(a.Body,name), 0, time))
        if peak.astimezone(local_tz).date() != now.astimezone(local_tz).date():
            continue
        planet = getattr(ephem, name)
        window = observable_window(now, now+timedelta(hours=24),
                                   lambda t: above(planet,t,5) and not above(ephem.Sun,t,-6),
                                   step=300)
        observer = observer_at(peak)
        mag = planet(observer).mag
        record("Opozycja "+title, f"{mag:.1f} mag", window, peak)
    return events


# Selected annual maxima and radiants (degrees), IMO 2026/2027 calendars, Table 5.
# UTC, IMO cal2026.pdf and cal2027.pdf (individual shower sections).
# A pair of times is a published window. Never infer an hour from a date.
SHOWER_UTC = {
    2026: {"Kwadrantydy": ("21:00",), "Lirydy": ("19:40",),
           "Perseidy": ("02:00", "04:00"), "Leonidy": ("23:45",), "Geminidy": ("14:00",)},
    2027: {"Kwadrantydy": ("03:25",), "Lirydy": ("01:40",),
           "Perseidy": ("08:00", "10:00"), "Leonidy": ("06:00",), "Geminidy": ("20:00",)},
}
METEORS = [
    ("Kwadrantydy", (1,3), (1,4), 230, 49, "80", "80+"),
    ("Lirydy", (4,22), (4,23), 271, 34, "18", "18"),
    ("Perseidy", (8,13), (8,13), 48, 58, "100", "110+"),
    ("Orionidy", (10,21), (10,22), 95, 16, "20", "20"),
    ("Leonidy", (11,17), (11,18), 152, 22, "15", "15+"),
    ("Geminidy", (12,14), (12,14), 112, 33, "150", "150"),
]


def meteor_events(now, observer_at, ephem, clouds):
    from datetime import date, datetime, time
    from zoneinfo import ZoneInfo
    now = now.astimezone(ZoneInfo("Europe/Warsaw"))
    if now.year not in SHOWER_UTC:
        return []
    result = []
    for name, first, second, ra, dec, rate_first, rate_second in METEORS:
        month, day = first if now.year == 2026 else second
        peak = date(now.year, month, day)
        times = [datetime.combine(peak, time.fromisoformat(t), timezone.utc)
                 for t in SHOWER_UTC[now.year].get(name, ())]
        if times:
            peak = times[0].astimezone(now.tzinfo).date()
        # A new dark sky window must never revive an expired peak.
        # Keep the peak minute for a single rounded timestamp.
        if times:
            expiry = times[-1] + (timedelta(minutes=1) if len(times) == 1 else timedelta())
            if now.astimezone(timezone.utc) >= expiry:
                continue
        elif now.date() > peak:
            continue
        if (peak - now.date()).days > 2:
            continue
        radiant = ephem.FixedBody()
        radiant._ra, radiant._dec = math.radians(ra), math.radians(dec)
        radiant._epoch = ephem.J2000

        def visible(when):
            obs = observer_at(when)
            radiant.compute(obs)
            return float(radiant.alt) >= math.radians(15) and float(ephem.Sun(obs).alt) <= math.radians(-12)

        start = now.astimezone(timezone.utc)
        window = observable_window(start, start+timedelta(hours=18), visible, step=300)
        if window:
            begin, finish = window
            cover = clouds(begin)
            moon = ephem.Moon(observer_at(begin))
            limits = []
            if cover is not None and cover >= 75:
                limits.append("chmury")
            if moon.phase >= 60 and float(moon.alt) > 0:
                limits.append("jasny Księżyc")
            rate = rate_first if now.year == 2026 else rate_second
            meta = {"observation_start": begin, "observation_end": finish,
                    "shower_date": peak, "limits": " · ".join(limits)}
            if len(times) == 2:
                meta["peak_start"], meta["peak_end"] = times
            elif times:
                meta["peak_time"] = times[0]
            result.append((name, f"ZHR {rate}", meta))
    return result


def occultation(name, meta, now, observer_at, ephem):
    """Search the accepted visible Moon–planet window for disk overlap."""
    from lunar_conjunctions import PLANETS

    if meta["separation_deg"] > 0.4:
        return None
    planet_type = getattr(ephem, PLANETS[name.removeprefix("Księżyc + ")], None)
    if planet_type is None:
        return None

    def overlaps(when):
        site = observer_at(when)
        moon, planet = ephem.Moon(site), planet_type(site)
        separation = math.degrees(float(ephem.separation(moon, planet)))
        return separation < (moon.size + planet.size) / 7200

    window = observable_window(meta["observation_start"], meta["observation_end"], overlaps, 30)
    if window and window[1] > now:
        return ("Zakrycie · "+name.removeprefix("Księżyc + "),
                "Optyka" if meta["optical"] else "Przez Księżyc",
                {"observation_start": window[0], "observation_end": window[1]})
    return None


def aurora_forecast(now, dark, fetch_json, stamp, clouds):
    """Intersect the official three-hour forecast period with local darkness."""
    if not dark:
        return []
    endpoint = "https://services.swpc.noaa.gov/products/noaa-planetary-k-index-forecast.json"
    for row in fetch_json(endpoint):
        if not isinstance(row, dict) or row.get("observed") != "predicted":
            continue
        start = stamp(row["time_tag"])
        kp = float(row["kp"])
        if not 6 <= kp <= 9:
            continue
        begin, end = max(now, dark[0], start), min(dark[1], start + timedelta(hours=3))
        if begin < end:
            cover = clouds(begin)
            suffix = " · chmury" if cover is not None and cover >= 75 else ""
            return [("Możliwa zorza", f"Prog. Kp {kp:.1f}"+suffix,
                     {"observation_start": begin, "observation_end": end})]
    return []


def comet_events(now, observer_at, ephem, clouds):
    response = requests.get(
        "https://minorplanetcenter.net/iau/Ephemerides/Comets/Soft03Cmt.txt",
        timeout=(4, 8),
    )
    response.raise_for_status()
    start = now.astimezone(timezone.utc)
    end = start + timedelta(hours=18)
    site = observer_at(start)
    candidates = []
    for row in response.text.splitlines():
        if not row or row.startswith("#") or ",g" not in row:
            continue
        try:
            comet = ephem.readdb(row)
            comet.compute(site)
            if math.isfinite(comet.mag) and comet.mag <= 8:
                candidates.append((comet.mag, comet))
        except (ValueError, TypeError, RuntimeError, OverflowError):
            continue
    for magnitude, comet in sorted(candidates, key=lambda item: item[0]):
        def visible(when):
            observer = observer_at(when)
            comet.compute(observer)
            return (float(comet.alt) >= math.radians(15)
                    and float(ephem.Sun(observer).alt) <= math.radians(-12))

        window = observable_window(start, end, visible, step=300)
        if not window:
            continue
        point = window[0] + (window[1]-window[0])/2
        comet.compute(observer_at(point))
        direction = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")[
            round(math.degrees(float(comet.az))/45) % 8]
        name = comet.name.split(" (", 1)[0]
        cover = clouds(point)
        suffix = " · chmury" if cover is not None and cover >= 75 else ""
        return [(f"Kometa {name}", f"~{magnitude:.1f} mag · {direction} · optyka"+suffix,
                 {"observation_start": window[0], "observation_end": window[1]})]
    return []


def ovation_index(now, lat, lon, fetch_json, stamp, observation_start=None):
    data = fetch_json("https://services.swpc.noaa.gov/json/ovation_aurora_latest.json")
    observed = stamp(data["Observation Time"])
    predicted = stamp(data["Forecast Time"])
    age = now - observed
    if not timedelta() <= age <= timedelta(hours=2):
        return None
    if not -timedelta(minutes=30) <= predicted-now <= timedelta(minutes=90):
        return None
    if observation_start is not None and abs(predicted-observation_start) > timedelta(minutes=60):
        return None
    target = round(lon) % 360, round(lat)
    for longitude, latitude, intensity in data["coordinates"]:
        if (longitude, latitude) == target and 0 <= intensity <= 100:
            return intensity
    return None


def solar_wind_context(now, fetch_json, stamp):
    root = "https://services.swpc.noaa.gov/json/rtsw/"

    def latest(file, fields):
        rows = fetch_json(root + file)
        for row in reversed(rows):
            if not row.get("active") or row.get("overall_quality") != 0:
                continue
            measured = stamp(row["time_tag"])
            if not timedelta() <= now-measured <= timedelta(minutes=15):
                continue
            values = [row.get(field) for field in fields]
            if all(isinstance(v, (int, float)) and math.isfinite(v) for v in values):
                return values
        return [None] * len(fields)

    speed, density = latest("rtsw_wind_1m.json", ("proton_speed", "proton_density"))
    bz, = latest("rtsw_mag_1m.json", ("bz_gsm",))
    return speed, density, bz
