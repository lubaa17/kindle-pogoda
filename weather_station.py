import os
import re
import math
import datetime
from zoneinfo import ZoneInfo
import requests
import ephem
from bs4 import BeautifulSoup
from PIL import Image, ImageDraw, ImageFont

try:
    from imieniny import imieniny_dnia
    HAS_IMIENINY = True
except ImportError:
    HAS_IMIENINY = False

CITY_NAME = "GRUDZIĄDZ, Strzemięcin"
LAT = 53.4578
LON = 18.7556
TIMEZONE = "Europe/Warsaw"

USE_TUYA_SENSORS = False
DEFAULT_SALON = ("21.8°C", "46%")
DEFAULT_SYPIALNIA = ("19.4°C", "51%")
DEFAULT_DZIECKO = ("21.0°C", "49%")

MZK_URLS = {
    "tramwaj_2": "",
    "sniadeckich": "",
    "korczaka": "",
}

FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

SPECIAL_DAYS = {
    (1, 1): "Nowy Rok", (1, 2): "Dzień Introwertyka", (1, 4): "Dzień Brailla",
    (1, 6): "Święto Trzech Króli", (1, 8): "Dzień Sprzątania Biurka",
    (1, 11): "Dzień Wegetarian", (1, 13): "Dzień Wzajemnej Adoracji",
    (1, 15): "Dzień Wikipedii", (1, 16): "Dzień Pikantnych Potraw",
    (1, 18): "Dzień Kubusia Puchatka", (1, 19): "Dzień Popcornu",
    (1, 21): "Dzień Babci", (1, 22): "Dzień Dziadka", (1, 24): "Dzień Komplementów",
    (1, 26): "Dzień Celnika", (1, 28): "Dzień Ochrony Danych", (1, 29): "Dzień Łamigłówki",
    (1, 31): "Dzień Iluzjonistów",
    (2, 2): "Dzień Pozytywnego Myślenia", (2, 4): "Dzień Walki z Rakiem",
    (2, 5): "Dzień Nutelli", (2, 9): "Międzynarodowy Dzień Pizzy",
    (2, 11): "Dzień Dokarmiania Zwierząt", (2, 13): "Dzień Radia",
    (2, 14): "Walentynki", (2, 15): "Dzień Singla", (2, 17): "Światowy Dzień Kota",
    (2, 20): "Dzień Sprawiedliwości", (2, 21): "Dzień Języka Ojczystego",
    (2, 23): "Dzień Walki z Depresją", (2, 26): "Dzień Dinozaura", (2, 27): "Dzień Niedźwiedzia Polarnego",
    (3, 1): "Dzień Żołnierzy Wyklętych", (3, 3): "Dzień Dzikiej Przyrody",
    (3, 5): "Dzień Teściowej", (3, 8): "Dzień Kobiet", (3, 10): "Dzień Mężczyzn",
    (3, 12): "Dzień Matematyki", (3, 14): "Dzień Liczby Pi", (3, 15): "Dzień Konsumenta",
    (3, 17): "Dzień Św. Patryka", (3, 20): "Dzień Szczęścia", (3, 21): "Pierwszy Dzień Wiosny",
    (3, 22): "Światowy Dzień Wody", (3, 24): "Dzień Walki z Gruźlicą",
    (3, 27): "Międzynarodowy Dzień Teatru", (3, 30): "Dzień Muffinka",
    (4, 1): "Prima Aprilis", (4, 2): "Dzień Świadomości Autyzmu",
    (4, 4): "Dzień Marchewki", (4, 7): "Światowy Dzień Zdrowia",
    (4, 10): "Dzień Rodzeństwa", (4, 12): "Dzień Czekolady", (4, 14): "Dzień Patrzenia w Niebo",
    (4, 16): "Dzień Sapera", (4, 18): "Dzień Ochrony Zabytków",
    (4, 22): "Międzynarodowy Dzień Ziemi", (4, 23): "Światowy Dzień Książki",
    (4, 25): "Dzień Pingwina", (4, 29): "Międzynarodowy Dzień Tańca",
    (5, 1): "Święto Pracy", (5, 2): "Dzień Flagi RP", (5, 3): "Święto Konstytucji 3 Maja",
    (5, 4): "Dzień Strażaka", (5, 8): "Dzień Bibliotekarza",
    (5, 9): "Dzień Europy", (5, 12): "Dzień Pielęgniarek", (5, 15): "Dzień Niezapominajki",
    (5, 17): "Dzień Telekomunikacji", (5, 20): "Światowy Dzień Pszczół",
    (5, 22): "Dzień Praw Zwierząt", (5, 25): "Dzień Ręcznika", (5, 26): "Dzień Matki",
    (5, 29): "Dzień Działacza Kultury", (5, 31): "Dzień Bez Papierosa",
    (6, 1): "Dzień Dziecka", (6, 2): "Dzień Bez Krawata", (6, 4): "Dzień Wolności",
    (6, 5): "Dzień Ochrony Środowiska", (6, 8): "Dzień Oceanów", (6, 9): "Dzień Przyjaciela",
    (6, 12): "Dzień Stylisty Paznokci", (6, 14): "Dzień Krwiodawcy",
    (6, 18): "Dzień Pikniku", (6, 21): "Pierwszy Dzień Lata", (6, 23): "Dzień Ojca",
    (6, 24): "Dzień Przytulania", (6, 27): "Dzień Rybaka", (6, 30): "Dzień Asteroid",
    (7, 1): "Dzień Psa", (7, 2): "Dzień Dziennikarza Sportowego", (7, 6): "Dzień Pocałunku",
    (7, 7): "Dzień Czekolady", (7, 11): "Dzień Ludności Świata", (7, 15): "Dzień Bez Telefonu",
    (7, 17): "Światowy Dzień Emoji", (7, 20): "Dzień Księżyca", (7, 24): "Święto Policji",
    (7, 25): "Dzień Bezpiecznego Kierowcy", (7, 30): "Dzień Przyjaźni",
    (8, 1): "Rocznica Powstania Warszawskiego", (8, 3): "Dzień Arbuza",
    (8, 8): "Wielki Dzień Pszczół", (8, 9): "Dzień Miłośników Książek",
    (8, 10): "Dzień Przewodników Górskich", (8, 12): "Dzień Młodzieży",
    (8, 13): "Dzień Leworęcznych", (8, 15): "Święto Wojska Polskiego",
    (8, 19): "Światowy Dzień Fotografii", (8, 26): "Międzynarodowy Dzień Psa",
    (8, 28): "Święto Lotnictwa Polskiego", (8, 31): "Dzień Solidarności i Wolności",
    (9, 1): "Rozpoczęcie Roku Szkolnego", (9, 5): "Dzień Dobroczynności",
    (9, 8): "Dzień Marzyciela", (9, 12): "Dzień Programisty", (9, 15): "Dzień Kropki",
    (9, 19): "Dzień Dzikiej Fauny", (9, 20): "Dzień Przedszkolaka", (9, 21): "Dzień Pokoju",
    (9, 22): "Dzień Bez Samochodu", (9, 23): "Pierwszy Dzień Jesieni",
    (9, 26): "Europejski Dzień Języków", (9, 28): "Dzień Jabłka",
    (9, 30): "Dzień Chłopaka",
    (10, 1): "Międzynarodowy Dzień Kawy", (10, 2): "Światowy Dzień Uśmiechu",
    (10, 4): "Światowy Dzień Zwierząt", (10, 9): "Dzień Poczty", (10, 10): "Dzień Drzewa",
    (10, 11): "Dzień Dziewczyny", (10, 14): "Dzień Edukacji Narodowej",
    (10, 16): "Dzień Chleba", (10, 20): "Dzień Szefa Kuchni", (10, 24): "Dzień Walki z Otyłością",
    (10, 25): "Dzień Kundelka", (10, 31): "Dzień Oszczędzania",
    (11, 1): "Wszystkich Świętych", (11, 2): "Zaduszki", (11, 5): "Dzień Postaci z Bajek",
    (11, 8): "Dzień Zdrowego Śniadania", (11, 9): "Dzień Wynalazcy",
    (11, 11): "Święto Niepodległości", (11, 13): "Dzień Dobroci",
    (11, 14): "Dzień Seniora", (11, 17): "Dzień Czarnego Kota", (11, 19): "Dzień Mężczyzn",
    (11, 21): "Dzień Życzliwości", (11, 25): "Dzień Pluszowego Misia",
    (11, 28): "Dzień Bez Zakupów", (11, 29): "Dzień Podchorążego", (11, 30): "Andrzejki",
    (12, 1): "Dzień Walki z AIDS", (12, 3): "Dzień Osób Niepełnosprawnych",
    (12, 4): "Barbórka", (12, 5): "Dzień Wolontariusza",
    (12, 6): "Mikołajki", (12, 7): "Dzień Lotnictwa Cywilnego",
    (12, 10): "Dzień Praw Człowieka", (12, 13): "Dzień Księgarza",
    (12, 15): "Dzień Herbaty", (12, 20): "Dzień Ryby", (12, 22): "Pierwszy Dzień Zimy",
    (12, 24): "Wigilia", (12, 25): "Boże Narodzenie",
    (12, 26): "Drugi Dzień Świąt", (12, 31): "Sylwester"
}

FULL_MOON_NAMES = {
    1: "Wilczy Księżyc", 2: "Śnieżny Księżyc", 3: "Robaczy Księżyc",
    4: "Różowy Księżyc", 5: "Kwiatowy Księżyc", 6: "Truskawkowy Księżyc",
    7: "Koźli Księżyc", 8: "Księżyc Jesiotrów", 9: "Księżyc Żniwiarzy",
    10: "Księżyc Myśliwych", 11: "Bobrzy Księżyc", 12: "Zimny Księżyc"
}

METEOR_SHOWERS = (
    {"name": "Kwadrantydy", "start": (1, 1), "end": (1, 5), "zhr": 110},
    {"name": "Lirydy", "start": (4, 21), "end": (4, 24), "zhr": 18},
    {"name": "Eta Akwarydy", "start": (5, 5), "end": (5, 7), "zhr": 50},
    {"name": "Delta Akwarydy", "start": (7, 29), "end": (7, 31), "zhr": 25},
    {"name": "Perseidy", "start": (8, 11), "end": (8, 14), "zhr": 100},
    {"name": "Drakonidy", "start": (10, 7), "end": (10, 9), "zhr": 15},
    {"name": "Orionidy", "start": (10, 20), "end": (10, 23), "zhr": 20},
    {"name": "Taurydy", "start": (11, 4), "end": (11, 6), "zhr": 10},
    {"name": "Leonidy", "start": (11, 16), "end": (11, 19), "zhr": 15},
    {"name": "Geminidy", "start": (12, 12), "end": (12, 15), "zhr": 120},
    {"name": "Ursydy", "start": (12, 21), "end": (12, 23), "zhr": 10},
)

ECLIPSES_PL = {
    (2026, 8, 12): ("Zaćmienie Słońca (częściowe)", "20:15"),
    (2026, 8, 28): ("Zaćmienie Księżyca", "06:12"),
    (2027, 2, 20): ("Zaćmienie Księżyca", "00:12"),
    (2027, 8, 2): ("Zaćmienie Słońca (częściowe)", "11:10"),
    (2028, 1, 12): ("Zaćmienie Księżyca", "05:13"),
    (2028, 7, 6): ("Zaćmienie Księżyca", "20:19"),
    (2028, 12, 31): ("Całkowite Zaćmienie Księżyca", "17:52"),
}

FALLBACK_MZK = {
    "tramwaj_2": {
        "roboczy": ("05:05", "05:25", "05:45", "16:05", "16:25", "16:45", "22:35"),
        "sobota":  ("06:10", "06:40", "16:10", "16:40", "22:10"),
        "swieto":  ("07:10", "07:40", "16:10", "16:40", "22:10")
    },
    "sniadeckich": (
        {"linia": "12", "kierunek": "Tarpno", "roboczy": ("06:15", "16:04", "16:34"), "sobota": ("16:30",), "swieto": ("16:30",)},
        {"linia": "14", "kierunek": "Al. 23 Stycznia", "roboczy": ("06:40", "16:12", "16:42"), "sobota": ("16:12",), "swieto": ("16:12",)},
    ),
    "korczaka": (
        {"linia": "17", "kierunek": "Tarpno", "roboczy": ("06:20", "16:08", "16:38"), "sobota": ("16:08",), "swieto": ("16:08",)},
    )
}

def box(x1, y1, x2, y2):
    return (x1, y1, x2, y2)

def nth(seq, idx, default=None):
    it = list(seq)
    return it[idx] if -len(it) <= idx < len(it) else default
def get_zodiac_and_transit(now):
    zodiacs = (
        ((1, 20), "Koziorożec", "♑"), ((2, 19), "Wodnik", "♒"),
        ((3, 21), "Ryby", "♓"), ((4, 20), "Baran", "♈"),
        ((5, 21), "Byk", "♉"), ((6, 21), "Bliźnięta", "♊"),
        ((7, 23), "Rak", "♋"), ((8, 23), "Lew", "♌"),
        ((9, 23), "Panna", "♍"), ((10, 23), "Waga", "♎"),
        ((11, 22), "Skorpion", "♏"), ((12, 22), "Strzelec", "♐"),
        ((12, 32), "Koziorożec", "♑"),
    )
    sun_name, sun_sym = "Koziorożec", "♑"
    for (m, d), name, sym in zodiacs:
        if (now.month, now.day) < (m, d):
            sun_name, sun_sym = name, sym
            break

    now_utc = now.astimezone(datetime.timezone.utc)
    obs = ephem.Observer()
    obs.date = now_utc.strftime("%Y/%m/%d %H:%M:%S")
    obs_prev = ephem.Observer()
    obs_prev.date = (now_utc - datetime.timedelta(hours=24)).strftime("%Y/%m/%d %H:%M:%S")

    planets_to_check = (
        ("Merkury", "☿", ephem.Mercury),
        ("Wenus", "♀", ephem.Venus),
        ("Mars", "♂", ephem.Mars),
    )
    retro_list = []
    for p_name, p_sym, p_cls in planets_to_check:
        lon_now = math.degrees(ephem.Ecliptic(p_cls(obs)).lon)
        lon_prev = math.degrees(ephem.Ecliptic(p_cls(obs_prev)).lon)
        diff = (lon_now - lon_prev + 180) % 360 - 180
        if diff < 0:
            retro_list.append((p_name, p_sym))

    moon_signs_loc = (
        "Baranie", "Byku", "Bliźniętach", "Raku", "Lwie", "Pannie",
        "Wadze", "Skorpionie", "Strzelcu", "Koziorożcu", "Wodniku", "Rybach"
    )
    moon_lon = math.degrees(ephem.Ecliptic(ephem.Moon(obs)).lon) % 360
    moon_sign = nth(moon_signs_loc, int(moon_lon // 30), "Baranie")
    moon_part = f"☽ w {moon_sign}"

    sub_lines = []
    if len(retro_list) == 1:
        p_name, p_sym = nth(retro_list, 0)
        sub_lines.append(f"{p_sym} {p_name} (R)")
    elif len(retro_list) > 1:
        syms = " ".join(f"{sym} {name}" for name, sym in retro_list)
        sub_lines.append(f"{syms} (R)")

    sub_lines.append(moon_part)
    return sun_name, sun_sym, sub_lines

def fetch_weather_data():
    url = (
        f"https://open-meteo.com{LAT}&longitude={LON}"
        "&current=temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,weather_code,surface_pressure,wind_speed_10m,wind_direction_10m"
        "&hourly=temperature_2m,surface_pressure,precipitation_probability,weather_code,cloud_cover"
        "&daily=weather_code,temperature_2m_max,temperature_2m_min,sunrise,sunset,precipitation_sum,precipitation_probability_max"
        f"&timezone={TIMEZONE}&forecast_days=7"
    )
    try:
        return requests.get(url, timeout=15).json()
    except Exception:
        return {}

def fetch_air_quality():
    url = f"https://open-meteo.com{LAT}&longitude={LON}&current=pm2_5&timezone={TIMEZONE}"
    try:
        r = requests.get(url, timeout=10).json()
        pm25 = round(r.get("current", {}).get("pm2_5", 12))
        if pm25 <= 10:
            return "Znakomita", pm25, 0
        elif pm25 <= 20:
            return "Dobra", pm25, 1
        elif pm25 <= 35:
            return "Umiarkowana", pm25, 2
        else:
            return "Zła", pm25, 3
    except Exception:
        return "Dobra", 12, 1

def fetch_aurora_data():
    kp_val, prob_pct = 0.0, 0
    try:
        kp_res = requests.get("https://noaa.gov", timeout=10).json()
        last_row = nth(kp_res, -1, ())
        kp_val = float(nth(last_row, 1, 0.0))
    except Exception:
        pass
    try:
        ov_res = requests.get("https://noaa.gov", timeout=10).json()
        target_lon = int(round(LON)) % 360
        target_lat = int(round(LAT))
        for lon_pt, lat_pt, aurora_val in ov_res.get("coordinates", ()):
            if lon_pt == target_lon and lat_pt == target_lat:
                prob_pct = int(aurora_val)
                break
    except Exception:
        pass
    return kp_val, prob_pct

def get_tuya_sensors():
    return {
        "outdoor_temp": None,
        "outdoor_hum": None,
        "salon": DEFAULT_SALON,
        "sypialnia": DEFAULT_SYPIALNIA,
        "dziecko": DEFAULT_DZIECKO,
    }

def get_astronomy_info(now, cloud_cover_night=30):
    now_utc = now.astimezone(datetime.timezone.utc)
    obs = ephem.Observer()
    obs.lat = str(LAT)
    obs.lon = str(LON)
    obs.date = now_utc.strftime("%Y/%m/%d %H:%M:%S")

    moon = ephem.Moon(obs)
    illum = round(moon.phase)
    moon_dist_km = moon.earth_distance * 149597870.7

    prev_obs = ephem.Observer()
    prev_obs.date = (now_utc - datetime.timedelta(hours=12)).strftime("%Y/%m/%d %H:%M:%S")
    waxing = moon.phase > ephem.Moon(prev_obs).phase

    eclipse_entry = ECLIPSES_PL.get((now.year, now.month, now.day))
    ec_title = nth(eclipse_entry, 0, "") if eclipse_entry else ""
    is_eclipse_moon = (eclipse_entry is not None) and ("Księżyca" in ec_title)

    prev_full = ephem.previous_full_moon(obs.date).datetime()
    is_blue_moon = (illum >= 97) and (prev_full.month == now.month) and ((now_utc.replace(tzinfo=None) - prev_full).days > 20)

    if illum >= 97:
        phase_name = f"Pełnia • {illum}%"
        trad_name = FULL_MOON_NAMES.get(now.month, "")
        if is_eclipse_moon:
            extra_moon = "(Krwawy Księżyc)"
        elif is_blue_moon:
            extra_moon = "(Niebieski Księżyc)"
        elif moon_dist_km < 360000:
            extra_moon = f"(Superpełnia • {trad_name})"
        else:
            extra_moon = f"({trad_name})"
    elif illum <= 3:
        phase_name = f"Nów • {illum}%"
        extra_moon = ""
    elif 47 <= illum <= 53:
        phase_name = f"{'Pierwsza' if waxing else 'Ostatnia'} kwadra • {illum}%"
        extra_moon = ""
    elif illum < 47:
        phase_name = f"Sierp {'przybywający' if waxing else 'ubywający'} • {illum}%"
        extra_moon = "(Światło popielate)" if (4 <= illum <= 14 and cloud_cover_night < 60) else ""
    else:
        phase_name = f"Garbaty {'przybywający' if waxing else 'ubywający'} • {illum}%"
        extra_moon = ""

    events = []
    kp, prob = fetch_aurora_data()
    if kp >= 7.0 or prob >= 50:
        events.append((1, "aurora_high", f"SILNA ZORZA • Kp {kp:.1f}", f"Szansa: {prob}%", f"{prob}%"))
    elif kp >= 6.0 or prob >= 20:
        events.append((2, "aurora", f"Zorza polarna • Kp {kp:.1f}", f"Szansa: {prob}%", f"{prob}%"))

    if eclipse_entry is not None:
        ec_name, ec_time = eclipse_entry
        events.append((3, "eclipse", ec_name, f"Maksimum: {ec_time}", ec_time))

    now_naive = now.replace(tzinfo=None)
    for s in METEOR_SHOWERS:
        sm, sd = s.get("start")
        em, ed = s.get("end")
        start_dt = datetime.datetime(now.year, sm, sd, 0, 0)
        end_dt = datetime.datetime(now.year, em, ed, 23, 59)
        if start_dt <= now_naive <= end_dt:
            rem_hours = max(1, int((end_dt - now_naive).total_seconds() // 3600))
            zhr = s.get("zhr", 20)
            act_pct = min(100, int((zhr / 120) * 100))
            events.append((4, "meteor", f"Noc {s.get('name')} • do {zhr}/h", f"Aktywność: ~{rem_hours} godz.", f"{act_pct}%"))

    celestial_targets = (
        ("Księżyc w Żłóbku (M44)", "M44", "08:40:24", "19:59:00", 2.5),
        ("Księżyc w Plejadach (M45)", "M45", "03:47:00", "24:07:00", 2.5),
        ("Księżyc w Hiadach", "Hiady", "04:27:00", "15:52:00", 2.5),
        ("Księżyc blisko Aldebarana", "Aldeb.", "04:35:55", "16:30:33", 2.0),
        ("Księżyc blisko Regulusa", "Regul.", "10:08:22", "11:58:02", 2.0),
        ("Księżyc blisko Spiki", "Spika", "13:25:11", "-11:09:41", 2.0),
        ("Księżyc blisko Antaresa", "Antar.", "16:29:24", "-26:25:55", 2.0),
    )
    for title_ds, short_ds, ra_str, dec_str, max_sep in celestial_targets:
        ds_obj = ephem.FixedBody()
        ds_obj._ra = ephem.hours(ra_str)
        ds_obj._dec = ephem.degrees(dec_str)
        ds_obj.compute(obs)
        if math.degrees(ephem.separation(moon, ds_obj)) <= max_sep:
            events.append((5, "cluster", title_ds, "Widoczne przez lornetkę", short_ds))
            break

    if (now.month == 6) or (now.month == 7 and now.day <= 25):
        if cloud_cover_night < 60:
            events.append((6, "nlc", "Obłoki srebrzyste (NLC)", "Szansa: 22:30–02:30", "22:30"))

    planets = (("Wenus", ephem.Venus()), ("Jowisz", ephem.Jupiter()), ("Mars", ephem.Mars()), ("Saturn", ephem.Saturn()))
    for p_name, p_obj in planets:
        p_obj.compute(obs)
        if math.degrees(ephem.separation(moon, p_obj)) <= 4.0:
            sunset_utc = obs.next_setting(ephem.Sun()).datetime()
            hhmm = (sunset_utc + datetime.timedelta(hours=2)).strftime("%H:%M")
            events.append((7, "conjunction", f"Koniunkcja: Księżyc i {p_name}", f"Widoczna ok. {hhmm}", hhmm))
            break

    events.sort(key=lambda x: nth(x, 0, 99))
    return {
        "illum": illum,
        "waxing": waxing,
        "phase_name": phase_name,
        "extra_moon": extra_moon,
        "events": events
    }

def get_polish_mzk_day_type(dt):
    y, m, d = dt.year, dt.month, dt.day
    a = y % 19
    b = y // 100
    c = y % 100
    d_e = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d_e - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m_e = (a + 11 * h + 22 * l) // 451
    easter_month = (h + l - 7 * m_e + 114) // 31
    easter_day = ((h + l - 7 * m_e + 114) % 31) + 1
    easter_date = datetime.date(y, easter_month, easter_day)
    movable_holidays = {
        easter_date,
        easter_date + datetime.timedelta(days=1),
        easter_date + datetime.timedelta(days=49),
        easter_date + datetime.timedelta(days=60),
    }
    fixed_holidays = {
        (1, 1), (1, 6), (5, 1), (5, 3), (8, 15),
        (11, 1), (11, 11), (12, 24), (12, 25), (12, 26),
    }
    if (m, d) in fixed_holidays or dt.date() in movable_holidays or dt.weekday() == 6:
        return "swieto", "Święto"
    elif dt.weekday() == 5:
        return "sobota", "Sobota"
    return "roboczy", "Roboczy"
def scrape_grudziadz_stop(url, now_hhmm, filter_line=None, limit=3):
    if not url:
        return None
    try:
        headers = {"User-Agent": "Mozilla/5.0"}
        resp = requests.get(url, headers=headers, timeout=10)
        soup = BeautifulSoup(resp.text, "html.parser")
        departures = []
        for row in soup.find_all("tr"):
            cols = tuple(c.get_text(" ", strip=True) for c in row.find_all(("td", "th")))
            if len(cols) >= 2:
                line_num = nth(cols, 0, "").strip()
                if filter_line and line_num != filter_line:
                    continue
                direction = nth(cols, 1, "Centrum").strip() if len(cols) > 2 else "Centrum"
                rest_text = " ".join(cols)
                times_found = re.findall(r"\b([0-2]\d:[0-5]\d)\b", rest_text)
                for t_str in times_found:
                    if t_str >= now_hhmm:
                        departures.append((t_str, line_num, direction))
        departures.sort(key=lambda x: nth(x, 0, ""))
        return departures[:limit] if departures else []
    except Exception:
        return None

def get_mzk_departures(now):
    now_hhmm = now.strftime("%H:%M")
    day_key, day_label = get_polish_mzk_day_type(now)

    tram_live = scrape_grudziadz_stop(MZK_URLS.get("tramwaj_2"), now_hhmm, filter_line="2", limit=3)
    if tram_live is not None:
        tram_times = [t for t, _, _ in tram_live]
    else:
        fb_tram = FALLBACK_MZK.get("tramwaj_2", {}).get(day_key, ())
        tram_times = [t for t in fb_tram if t >= now_hhmm][:3]

    sn_live = scrape_grudziadz_stop(MZK_URLS.get("sniadeckich"), now_hhmm, limit=2)
    if sn_live is not None:
        sn_items = [(ln, t, dr[:9]) for t, ln, dr in sn_live]
    else:
        tmp = []
        for item in FALLBACK_MZK.get("sniadeckich", ()):
            for t in item.get(day_key, ()):
                if t >= now_hhmm:
                    tmp.append((t, item.get("linia"), item.get("kierunek")))
        tmp.sort(key=lambda x: nth(x, 0, ""))
        sn_items = [(ln, t, dr[:9]) for t, ln, dr in tmp[:2]]

    ko_live = scrape_grudziadz_stop(MZK_URLS.get("korczaka"), now_hhmm, limit=2)
    if ko_live is not None:
        ko_items = [(ln, t, dr[:9]) for t, ln, dr in ko_live]
    else:
        tmp = []
        for item in FALLBACK_MZK.get("korczaka", ()):
            for t in item.get(day_key, ()):
                if t >= now_hhmm:
                    tmp.append((t, item.get("linia"), item.get("kierunek")))
        tmp.sort(key=lambda x: nth(x, 0, ""))
        ko_items = [(ln, t, dr[:9]) for t, ln, dr in tmp[:2]]

    return day_label, tram_times, sn_items, ko_items

def wind_deg_to_pl(deg):
    dirs = ("Pn", "Pn-Wsch", "Wsch", "Pd-Wsch", "Pd", "Pd-Zach", "Zach", "Pn-Zach")
    return nth(dirs, int((deg + 22.5) // 45) % 8, "Pn")

def wmo_to_pl(code):
    if code == 0:
        return "Słonecznie", "sun"
    elif code in (1, 2):
        return "Małe zachmurzenie", "partly"
    elif code in (3,):
        return "Pochmurno", "cloud"
    elif code in (45, 48):
        return "Mgła", "cloud"
    elif code in (51, 53, 55, 61, 80):
        return "Przelotny deszcz", "rain"
    elif code in (63, 65, 81, 82):
        return "Opady deszczu", "rain"
    elif code in (71, 73, 75, 77, 85, 86):
        return "Opady śniegu", "snow"
    elif code in (95, 96, 99):
        return "Burza", "storm"
    return "Zachmurzenie", "cloud"

def draw_weather_icon(draw, cx, cy, size, kind):
    r = size // 2
    if kind == "sun":
        draw.ellipse(box(cx - r//2, cy - r//2, cx + r//2, cy + r//2), fill="#CCCCCC", outline="#000000", width=3)
        for a in range(0, 360, 45):
            rad = math.radians(a)
            x1, y1 = cx + int(math.cos(rad) * (r * 0.65)), cy + int(math.sin(rad) * (r * 0.65))
            x2, y2 = cx + int(math.cos(rad) * (r * 0.95)), cy + int(math.sin(rad) * (r * 0.95))
            draw.line(box(x1, y1, x2, y2), fill="#000000", width=3)
    elif kind == "partly":
        draw.ellipse(box(cx + 2, cy - r//2 - 4, cx + r//2 + 8, cy + 4), fill="#BBBBBB", outline="#000000", width=2)
        draw.rounded_rectangle(box(cx - r + 4, cy - 4, cx + r - 6, cy + r//2 + 4), radius=12, fill="#E5E5E5", outline="#000000", width=3)
    elif kind in ("cloud", "rain", "snow", "storm"):
        draw.rounded_rectangle(box(cx - r + 4, cy - r//3, cx + r - 4, cy + r//3 + 4), radius=12, fill="#DDDDDD", outline="#000000", width=3)
        if kind == "rain":
            for dx in (-12, 0, 12):
                draw.line(box(cx + dx, cy + r//3 + 8, cx + dx - 4, cy + r//3 + 18), fill="#000000", width=2)
        elif kind == "snow":
            for dx in (-12, 0, 12):
                draw.ellipse(box(cx + dx - 2, cy + r//3 + 10, cx + dx + 2, cy + r//3 + 14), fill="#000000")

def draw_sun_horizon_icon(draw, cx, cy):
    draw.pieslice(box(cx - 10, cy - 6, cx + 10, cy + 14), start=180, end=360, fill="#111111")
    draw.line(box(cx - 16, cy + 4, cx + 16, cy + 4), fill="#000000", width=2)
    draw.line(box(cx - 10, cy + 8, cx + 10, cy + 8), fill="#000000", width=2)
    for a in (210, 240, 270, 300, 330):
        rad = math.radians(a)
        x1, y1 = cx + int(math.cos(rad) * 13), cy + 4 + int(math.sin(rad) * 13)
        x2, y2 = cx + int(math.cos(rad) * 18), cy + 4 + int(math.sin(rad) * 18)
        draw.line(box(x1, y1, x2, y2), fill="#000000", width=2)

def draw_clock_icon(draw, cx, cy):
    draw.ellipse(box(cx - 13, cy - 13, cx + 13, cy + 13), outline="#000000", width=2)
    draw.line(box(cx, cy, cx, cy - 8), fill="#000000", width=2)
    draw.line(box(cx, cy, cx + 6, cy + 3), fill="#000000", width=2)
def draw_room_icon(draw, x, y, room_type):
    if room_type == "salon":
        draw.rounded_rectangle(box(x + 2, y, x + 22, y + 10), radius=2, outline="#000000", width=2)
        draw.rectangle(box(x, y + 6, x + 4, y + 15), fill="#CCCCCC", outline="#000000", width=2)
        draw.rectangle(box(x + 20, y + 6, x + 24, y + 15), fill="#CCCCCC", outline="#000000", width=2)
        draw.rectangle(box(x + 4, y + 9, x + 20, y + 15), fill="#E5E5E5", outline="#000000", width=2)
    elif room_type == "sypialnia":
        draw.line(box(x + 1, y, x + 1, y + 16), fill="#000000", width=2)
        draw.line(box(x + 23, y + 6, x + 23, y + 16), fill="#000000", width=2)
        draw.rectangle(box(x + 1, y + 8, x + 23, y + 13), fill="#CCCCCC", outline="#000000", width=2)
        draw.rectangle(box(x + 3, y + 4, x + 10, y + 8), fill="#FFFFFF", outline="#000000", width=1)
    elif room_type == "dziecko":
        draw.ellipse(box(x + 1, y, x + 8, y + 7), fill="#CCCCCC", outline="#000000", width=2)
        draw.ellipse(box(x + 16, y, x + 23, y + 7), fill="#CCCCCC", outline="#000000", width=2)
        draw.ellipse(box(x + 3, y + 3, x + 21, y + 19), fill="#E5E5E5", outline="#000000", width=2)
        draw.ellipse(box(x + 8, y + 8, x + 10, y + 10), fill="#000000")
        draw.ellipse(box(x + 14, y + 8, x + 16, y + 10), fill="#000000")
        draw.ellipse(box(x + 10, y + 12, x + 14, y + 15), fill="#000000")

def draw_moon_vector(draw, cx, cy, r, illum, waxing):
    draw.ellipse(box(cx - r, cy - r, cx + r, cy + r), fill="#666666", outline="#000000", width=3)
    if illum > 5:
        if illum >= 95:
            draw.ellipse(box(cx - r, cy - r, cx + r, cy + r), fill="#E8E8E8", outline="#000000", width=3)
        elif waxing:
            draw.pieslice(box(cx - r, cy - r, cx + r, cy + r), start=270, end=90, fill="#E8E8E8", outline="#000000", width=2)
        else:
            draw.pieslice(box(cx - r, cy - r, cx + r, cy + r), start=90, end=270, fill="#E8E8E8", outline="#000000", width=2)
    draw.ellipse(box(cx - r//3, cy - r//4, cx - r//3 + 8, cy - r//4 + 8), outline="#444444", width=2)
    draw.ellipse(box(cx + r//5, cy + r//6, cx + r//5 + 10, cy + r//6 + 10), outline="#444444", width=2)
    draw.ellipse(box(cx - r//6, cy + r//3, cx - r//6 + 6, cy + r//3 + 6), outline="#444444", width=1)

def draw_astro_event_icon(draw, cx, cy, ev_type, invert=False):
    fg = "#FFFFFF" if invert else "#000000"
    if ev_type == "meteor":
        draw.ellipse(box(cx - 12, cy + 4, cx - 2, cy + 14), fill="#CCCCCC" if not invert else "#FFFFFF", outline=fg, width=2)
        draw.line(box(cx - 2, cy + 4, cx + 14, cy - 12), fill=fg, width=3)
        draw.line(box(cx - 6, cy + 1, cx + 8, cy - 13), fill=fg, width=2)
        draw.line(box(cx + 1, cy + 8, cx + 15, cy - 6), fill=fg, width=2)
    elif ev_type in ("aurora", "aurora_high"):
        for dy in (-6, 0, 6):
            draw.arc(box(cx - 16, cy - 8 + dy, cx + 16, cy + 12 + dy), start=190, end=350, fill=fg, width=2)
    elif ev_type == "cluster":
        for dx, dy in ((-6, -5), (4, -6), (0, 0), (-7, 5), (6, 4)):
            draw.ellipse(box(cx + dx - 2, cy + dy - 2, cx + dx + 2, cy + dy + 2), fill=fg)
    elif ev_type == "eclipse":
        draw.ellipse(box(cx - 10, cy - 10, cx + 10, cy + 10), fill="#111111", outline=fg, width=2)
    else:
        draw.ellipse(box(cx - 8, cy - 8, cx + 4, cy + 4), fill="#CCCCCC", outline=fg, width=2)
        draw.ellipse(box(cx + 4, cy - 2, cx + 10, cy + 4), fill=fg)

def draw_transit_icon(draw, x, y, kind):
    if kind == "tram":
        draw.line(box(x + 4, y, x + 10, y - 3), fill="#000000", width=2)
        draw.line(box(x + 10, y - 3, x + 6, y - 6), fill="#000000", width=2)
        draw.rounded_rectangle(box(x, y, x + 14, y + 13), radius=2, fill="#FFFFFF", outline="#000000", width=2)
        draw.rectangle(box(x + 2, y + 2, x + 12, y + 7), fill="#CCCCCC")
        draw.ellipse(box(x + 2, y + 12, x + 5, y + 15), fill="#000000")
        draw.ellipse(box(x + 9, y + 12, x + 12, y + 15), fill="#000000")
    else:
        draw.rounded_rectangle(box(x, y + 1, x + 15, y + 13), radius=2, fill="#FFFFFF", outline="#000000", width=2)
        draw.rectangle(box(x + 2, y + 3, x + 13, y + 8), fill="#CCCCCC")
        draw.ellipse(box(x + 2, y + 12, x + 5, y + 15), fill="#000000")
        draw.ellipse(box(x + 10, y + 12, x + 13, y + 15), fill="#000000")
def generate_dashboard():
    now = datetime.datetime.now(ZoneInfo(TIMEZONE))
    weather = fetch_weather_data()
    aq_label, pm25, aq_level = fetch_air_quality()
    tuya = get_tuya_sensors()

    W, H = 800, 600
    img = Image.new("L", (W, H), "#F2F2F2")
    draw = ImageDraw.Draw(img)

    f_top = ImageFont.truetype(FONT_BOLD, 13)
    f_top_reg = ImageFont.truetype(FONT_REG, 12)
    f_bat = ImageFont.truetype(FONT_BOLD, 11)
    f_huge = ImageFont.truetype(FONT_BOLD, 92)
    f_desc = ImageFont.truetype(FONT_BOLD, 21)
    f_mid = ImageFont.truetype(FONT_BOLD, 14)
    f_mid_reg = ImageFont.truetype(FONT_REG, 14)
    f_sun_b = ImageFont.truetype(FONT_BOLD, 16)
    f_small = ImageFont.truetype(FONT_REG, 12)
    f_small_b = ImageFont.truetype(FONT_BOLD, 12)
    f_tiny_b = ImageFont.truetype(FONT_BOLD, 11)
    f_day_b = ImageFont.truetype(FONT_BOLD, 16)
    f_day_r = ImageFont.truetype(FONT_REG, 15)

    draw.rectangle(box(0, 0, W, 32), fill="#111111")
    draw.text((10, 8), CITY_NAME, font=f_top, fill="#FFFFFF")

    dni_tyg = ("Poniedziałek", "Wtorek", "Środa", "Czwartek", "Piątek", "Sobota", "Niedziela")
    dni_tyg_skrot = ("Pon.", "Wt.", "Śr.", "Czw.", "Pt.", "Sob.", "Niedz.")
    miesiace = ("", "stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca",
                "lipca", "sierpnia", "września", "października", "listopada", "grudnia")
    miesiace_skrot = ("", "sty.", "lut.", "mar.", "kwi.", "maj", "cze.",
                      "lip.", "sie.", "wrz.", "paź.", "lis.", "gru.")

    imieniny_str = ""
    if HAS_IMIENINY:
        raw_im = imieniny_dnia(now.month, now.day)
        if isinstance(raw_im, str):
            imieniny_str = raw_im
        elif raw_im:
            imieniny_str = ", ".join(list(raw_im)[:2])

    special_str = SPECIAL_DAYS.get((now.month, now.day), "")
    full_day = nth(dni_tyg, now.weekday())
    short_day = nth(dni_tyg_skrot, now.weekday())
    full_month = nth(miesiace, now.month)
    short_month = nth(miesiace_skrot, now.month)
    short_sp = (
        special_str.replace("Międzynarodowy ", "Międzynar. ")
        .replace("Światowy ", "Świat. ")
        .replace("Europejski ", "Europ. ")
        .replace("Pierwszy Dzień ", "1. Dzień ")
        .replace("Dzień ", "D. ")
    ) if special_str else ""

    variants = (
        (full_day, full_month, special_str),
        (full_day, full_month, short_sp),
        (full_day, short_month, short_sp),
        (short_day, short_month, short_sp),
    )

    MAX_TOP_W = 540
    top_info = ""
    for d_txt, m_txt, sp_txt in variants:
        top_info = f"{d_txt}, {now.day} {m_txt} {now.year} • Akt. {now.strftime('%H:%M')}"
        if imieniny_str:
            top_info += f" • Im. {imieniny_str}"
        if sp_txt:
            top_info += f" • {sp_txt}"
        if draw.textlength(top_info, font=f_top_reg) <= MAX_TOP_W:
            break

    while draw.textlength(top_info, font=f_top_reg) > MAX_TOP_W and len(top_info) > 10:
        top_info = top_info[:-4] + "..."

    draw.text((195, 9), top_info, font=f_top_reg, fill="#EEEEEE")

    bat_pct = int(os.getenv("KINDLE_BAT", "84"))
    bx, by, bw, bh = 746, 7, 40, 18
    draw.rectangle(box(bx, by, bx + bw, by + bh), outline="#FFFFFF", width=2)
    draw.rectangle(box(bx + bw, by + 5, bx + bw + 3, by + bh - 5), fill="#FFFFFF")
    fill_w = max(2, int((bat_pct / 100.0) * (bw - 4)))
    draw.rectangle(box(bx + 2, by + 2, bx + 2 + fill_w, by + bh - 2), fill="#FFFFFF")
    bat_txt_color = "#000000" if bat_pct >= 45 else "#FFFFFF"
    draw.text((bx + bw // 2, by + bh // 2), f"{bat_pct}%", font=f_bat, fill=bat_txt_color, anchor="mm")

    curr = weather.get("current", {})
    temp_now = tuya.get("outdoor_temp") if tuya.get("outdoor_temp") is not None else round(curr.get("temperature_2m", 0))
    hum_now = tuya.get("outdoor_hum") if tuya.get("outdoor_hum") is not None else round(curr.get("relative_humidity_2m", 50))
    feels_like = round(curr.get("apparent_temperature", temp_now))
    wind_spd = round(curr.get("wind_speed_10m", 0))
    wind_dir = wind_deg_to_pl(curr.get("wind_direction_10m", 0))
    pressure = round(curr.get("surface_pressure", 1013))
    desc_pl, icon_kind = wmo_to_pl(curr.get("weather_code", 3))

    draw.text((22, 38), f"{temp_now}°C", font=f_huge, fill="#000000")
    draw_weather_icon(draw, 325, 88, 90, icon_kind)
    draw.text((35, 144), desc_pl, font=f_desc, fill="#111111")

    draw.rounded_rectangle(box(435, 42, 785, 190), radius=12, fill="#E4E4E4")
    hourly = weather.get("hourly", {})
    h_temp_arr = hourly.get("temperature_2m", ())
    h_time_arr = hourly.get("time", ())
    h_code_arr = hourly.get("weather_code", ())
    curr_hour_idx = now.hour

    pts = []
    h_temps = tuple(round(nth(h_temp_arr, curr_hour_idx + i, temp_now)) for i in range(1, 6))
    t_min_h, t_max_h = min(h_temps), max(h_temps)
    span_h = max(1, t_max_h - t_min_h)
    for i in range(5):
        hx = 468 + i * 70
        ht = nth(h_temps, i, temp_now)
        hy = 88 - int(((ht - t_min_h) / span_h) * 20)
        pts.append((hx, hy))
        draw.text((hx - 12, hy - 22), f"{ht}°C", font=f_small_b, fill="#000000")
        h_label = str(nth(h_time_arr, curr_hour_idx + i + 1, "12:00"))[-5:]
        draw.text((hx - 16, 120), h_label, font=f_small_b, fill="#222222")
        _, h_kind = wmo_to_pl(nth(h_code_arr, curr_hour_idx + i + 1, 3))
        draw_weather_icon(draw, hx, 160, 38, h_kind)

    first_pt = nth(pts, 0, (468, 88))
    last_pt = nth(pts, -1, (748, 88))
    poly_pts = tuple(((nth(first_pt, 0), 106),)) + tuple(pts) + tuple(((nth(last_pt, 0), 106),))
    draw.polygon(poly_pts, fill="#CCCCCC")
    draw.line(tuple(pts), fill="#111111", width=3)
    for px, py in pts:
        draw.ellipse(box(px - 4, py - 4, px + 4, py + 4), fill="#000000")

    daily = weather.get("daily", {})
    precip_prob = nth(daily.get("precipitation_probability_max", ()), 0, 0)
    precip_sum = nth(daily.get("precipitation_sum", ()), 0, 0.0)
    precip_type = "Brak opadów" if precip_sum == 0 else ("Śnieg" if temp_now <= 0 else "Przelotny deszcz")

    p_arr = hourly.get("surface_pressure", ())
    p_prev = nth(p_arr, max(0, curr_hour_idx - 3), pressure)
    p_arrow = "↗" if pressure > p_prev + 1 else ("↘" if pressure < p_prev - 1 else "→")

    draw.text((20, 178), f"Opady: {precip_type} • Prawdopodobieństwo: {precip_prob}% • Ilość: {precip_sum} mm", font=f_mid_reg, fill="#111111")
    draw.text((20, 202), f"Odczuwalna: {feels_like}°C • Wiatr: {wind_spd} km/h ({wind_dir}) • Ciśnienie: {pressure} hPa {p_arrow}", font=f_mid_reg, fill="#111111")

    leaf_fills = ("#FFFFFF", "#CCCCCC", "#777777", "#111111")
    draw.ellipse(box(20, 228, 36, 240), fill=nth(leaf_fills, aq_level, "#CCCCCC"), outline="#000000", width=2)
    draw.line(box(18, 241, 34, 229), fill="#000000", width=2)
    draw.text((43, 226), f"Jakość powietrza: {aq_label} (PM2.5: {pm25} µg/m³) • Wilgotność: {hum_now}%", font=f_mid_reg, fill="#111111")

    try:
        sr_raw = nth(daily.get("sunrise", ()), 0) or "07:00"
        ss_raw = nth(daily.get("sunset", ()), 0) or "16:00"
        sr_str = str(sr_raw)[-5:]
        ss_str = str(ss_raw)[-5:]
        sr_dt = datetime.datetime.strptime(sr_str, "%H:%M")
        ss_dt = datetime.datetime.strptime(ss_str, "%H:%M")
        dur = ss_dt - sr_dt
        dur_txt = f"{dur.seconds // 3600} godz. {(dur.seconds % 3600) // 60} min."
    except Exception:
        sr_str, ss_str, dur_txt = "07:00", "16:00", "9 godz. 0 min."

    draw.line(box(16, 252, 488, 252), fill="#444444", width=1)
    draw.line(box(16, 298, 488, 298), fill="#444444", width=1)
    draw.line(box(156, 252, 156, 298), fill="#444444", width=1)
    draw.line(box(296, 252, 296, 298), fill="#444444", width=1)

    draw_sun_horizon_icon(draw, 42, 274)
    draw.text((68, 257), "Wschód", font=f_small, fill="#222222")
    draw.text((68, 274), sr_str, font=f_sun_b, fill="#000000")

    draw_sun_horizon_icon(draw, 182, 274)
    draw.text((208, 257), "Zachód", font=f_small, fill="#222222")
    draw.text((208, 274), ss_str, font=f_sun_b, fill="#000000")

    draw_clock_icon(draw, 322, 275)
    draw.text((344, 257), "Dzień trwa:", font=f_small, fill="#222222")
    draw.text((344, 274), dur_txt, font=f_sun_b, fill="#000000")
    clouds_arr = hourly.get("cloud_cover", ())
    night_clouds = nth(clouds_arr, min(len(clouds_arr) - 1, 22), 30) if clouds_arr else 30
    astro = get_astronomy_info(now, night_clouds)
    events = astro.get("events", ())

    if not events:
        draw_moon_vector(draw, 540, 285, 32, astro.get("illum", 50), astro.get("waxing", True))
        draw.text((588, 268), astro.get("phase_name", ""), font=f_mid, fill="#000000")
        if astro.get("extra_moon"):
            draw.text((588, 290), astro.get("extra_moon"), font=f_small, fill="#333333")
    else:
        draw_moon_vector(draw, 535, 228, 24, astro.get("illum", 50), astro.get("waxing", True))
        draw.text((572, 212), astro.get("phase_name", ""), font=f_mid, fill="#000000")
        if astro.get("extra_moon"):
            draw.text((572, 232), astro.get("extra_moon"), font=f_small, fill="#333333")

        main_ev = nth(events, 0)
        _, ev_type, ev_title, ev_sub, _ = main_ev
        is_high_aurora = (ev_type == "aurora_high")
        if is_high_aurora:
            draw.rounded_rectangle(box(502, 263, 785, 315), radius=8, fill="#111111")
            draw_astro_event_icon(draw, 524, 289, ev_type, invert=True)
            draw.text((550, 270), ev_title, font=f_small_b, fill="#FFFFFF")
            draw.text((550, 290), ev_sub, font=f_mid, fill="#FFFFFF")
        else:
            draw_astro_event_icon(draw, 530, 288, ev_type, invert=False)
            draw.text((560, 270), ev_title, font=f_small_b, fill="#000000")
            draw.text((560, 290), ev_sub, font=f_small, fill="#222222")

        if len(events) > 1:
            sub_x = 505
            for sub_ev in events[1:4]:
                _, s_type, _, _, s_mini = sub_ev
                draw_astro_event_icon(draw, sub_x + 10, 336, s_type, invert=False)
                draw.text((sub_x + 28, 329), s_mini, font=f_small_b, fill="#111111")
                sub_x += 92

    dni_krotkie = ("PON", "WTO", "ŚRO", "CZW", "PIĄ", "SOB", "NIE")
    col_w = 64
    start_x = 16
    d_tmax_arr = daily.get("temperature_2m_max", ())
    d_tmin_arr = daily.get("temperature_2m_min", ())
    d_code_arr = daily.get("weather_code", ())

    for d in range(7):
        dt_d = now + datetime.timedelta(days=d)
        wd = dt_d.weekday()
        cx = start_x + d * col_w
        if wd == 5:
            draw.rounded_rectangle(box(cx, 310, cx + col_w - 4, 544), radius=8, fill="#D0D0D0")
        elif wd == 6:
            draw.rounded_rectangle(box(cx, 310, cx + col_w - 4, 544), radius=8, fill="#DFDFDF")
        else:
            if d < 6:
                draw.line(box(cx + col_w - 2, 318, cx + col_w - 2, 536), fill="#CCCCCC", width=1)

        draw.text((cx + 12, 318), nth(dni_krotkie, wd, "PON"), font=f_day_b, fill="#000000")
        tmax = round(nth(d_tmax_arr, d, 0))
        tmin = round(nth(d_tmin_arr, d, 0))
        draw.text((cx + 6, 348), f"{tmax}°", font=f_day_b, fill="#000000")
        draw.text((cx + 34, 349), f"/{tmin}°", font=f_day_r, fill="#555555")

        d_desc, d_kind = wmo_to_pl(nth(d_code_arr, d, 3))
        draw_weather_icon(draw, cx + 30, 412, 42, d_kind)
        words = d_desc.split(" ")
        for idx_w, w_str in enumerate(words[:2]):
            draw.text((cx + 4, 460 + idx_w * 15), w_str, font=f_small, fill="#222222")

    draw.rounded_rectangle(box(476, 366, 785, 544), radius=12, fill="#E0E0E0")
    draw.line(box(630, 376, 630, 534), fill="#BBBBBB", width=1)
    draw.line(box(486, 455, 775, 455), fill="#BBBBBB", width=1)

    s_t, s_h = tuya.get("salon", DEFAULT_SALON)
    draw_room_icon(draw, 494, 378, "salon")
    draw.text((526, 380), "Salon", font=f_mid, fill="#111111")
    draw.text((494, 412), s_t, font=f_mid, fill="#000000")
    draw.text((552, 412), f"/ {s_h}", font=f_mid_reg, fill="#333333")

    sy_t, sy_h = tuya.get("sypialnia", DEFAULT_SYPIALNIA)
    draw_room_icon(draw, 644, 378, "sypialnia")
    draw.text((676, 380), "Sypialnia", font=f_mid, fill="#111111")
    draw.text((644, 412), sy_t, font=f_mid, fill="#000000")
    draw.text((702, 412), f"/ {sy_h}", font=f_mid_reg, fill="#333333")

    dz_t, dz_h = tuya.get("dziecko", DEFAULT_DZIECKO)
    draw_room_icon(draw, 494, 467, "dziecko")
    draw.text((526, 463), "Pokój", font=f_small_b, fill="#111111")
    draw.text((526, 478), "dziecka", font=f_small_b, fill="#111111")
    draw.text((494, 504), dz_t, font=f_mid, fill="#000000")
    draw.text((552, 504), f"/ {dz_h}", font=f_mid_reg, fill="#333333")

    z_name, z_sym, z_lines = get_zodiac_and_transit(now)
    tile_cx = 708
    if len(z_lines) == 1:
        draw.text((tile_cx, 482), f"{z_sym} {z_name}", font=f_day_b, fill="#000000", anchor="mm")
        draw.text((tile_cx, 512), nth(z_lines, 0, ""), font=f_small_b, fill="#222222", anchor="mm")
    else:
        draw.text((tile_cx, 473), f"{z_sym} {z_name}", font=f_day_b, fill="#000000", anchor="mm")
        draw.text((tile_cx, 499), nth(z_lines, 0, ""), font=f_tiny_b, fill="#111111", anchor="mm")
        draw.text((tile_cx, 521), nth(z_lines, 1, ""), font=f_tiny_b, fill="#333333", anchor="mm")

    mzk_day_label, tram_times, sn_items, ko_items = get_mzk_departures(now)
    draw.rounded_rectangle(box(16, 550, 785, 594), radius=8, fill="#D8D8D8", outline="#BBBBBB", width=1)

    draw_transit_icon(draw, 24, 556, "tram")
    if tram_times:
        tram_str = " • ".join(tram_times)
        draw.text((44, 554), f"Chełmińska (Linia 2 → Tarpno) [{mzk_day_label}]:", font=f_small_b, fill="#000000")
        draw.text((44, 572), tram_str, font=f_mid, fill="#000000")
    else:
        draw.text((44, 563), f"Tramwaj 2: Brak kursów nocnych [{mzk_day_label}]", font=f_small, fill="#444444")

    draw.line(box(310, 556, 310, 588), fill="#AAAAAA", width=1)
    draw_transit_icon(draw, 318, 556, "bus")
    draw.text((338, 554), "Śniadeckich:", font=f_small_b, fill="#000000")
    if sn_items:
        bx_pos = 318
        for ln, t_str, dr_str in sn_items:
            badge_txt = f"L{ln}"
            bw_badge = 26 if len(badge_txt) <= 3 else 32
            draw.rounded_rectangle(box(bx_pos, 571, bx_pos + bw_badge, 587), radius=4, outline="#000000", width=1)
            draw.text((bx_pos + bw_badge // 2, 579), badge_txt, font=f_tiny_b, fill="#000000", anchor="mm")
            bx_pos += bw_badge + 3
            draw.text((bx_pos, 572), t_str, font=f_small_b, fill="#000000")
            bx_pos += 37
            draw.text((bx_pos, 572), f"→{dr_str[:5]}", font=f_small, fill="#222222")
            bx_pos += 46
    else:
        draw.text((318, 572), "Brak kursów", font=f_small, fill="#111111")

    draw.line(box(552, 556, 552, 588), fill="#AAAAAA", width=1)
    draw_transit_icon(draw, 560, 556, "bus")
    draw.text((580, 554), "Korczaka - Wysp.:", font=f_small_b, fill="#000000")
    if ko_items:
        bx_pos = 560
        for ln, t_str, dr_str in ko_items:
            badge_txt = f"L{ln}"
            bw_badge = 26 if len(badge_txt) <= 3 else 32
            draw.rounded_rectangle(box(bx_pos, 571, bx_pos + bw_badge, 587), radius=4, outline="#000000", width=1)
            draw.text((bx_pos + bw_badge // 2, 579), badge_txt, font=f_tiny_b, fill="#000000", anchor="mm")
            bx_pos += bw_badge + 3
            draw.text((bx_pos, 572), t_str, font=f_small_b, fill="#000000")
            bx_pos += 37
            draw.text((bx_pos, 572), f"→{dr_str[:5]}", font=f_small, fill="#222222")
            bx_pos += 46
    else:
        draw.text((560, 572), "Brak kursów", font=f_small, fill="#111111")

    img.save("weather.png")
    print("Wygenerowano weather.png (800x600)")

if __name__ == "__main__":
    generate_dashboard()
