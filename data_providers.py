import re
import math
import datetime
from zoneinfo import ZoneInfo
import requests
import ephem
from bs4 import BeautifulSoup

CITY_NAME = "GRUDZIĄDZ, Strzemięcin"
LAT = 53.4578
LON = 18.7556
TIMEZONE = "Europe/Warsaw"

DEFAULT_SALON = ("21.8°C", "46%")
DEFAULT_SYPIALNIA = ("19.4°C", "51%")
DEFAULT_DZIECKO = ("21.0°C", "49%")

MZK_URLS = {"tramwaj_2": "", "sniadeckich": "", "korczaka": ""}

SPECIAL_DAYS = {
    (1, 1): "Nowy Rok", (1, 6): "Trzech Króli", (1, 21): "Dzień Babci", (1, 22): "Dzień Dziadka",
    (2, 9): "Dzień Pizzy", (2, 14): "Walentynki", (2, 17): "Dzień Kota",
    (3, 8): "Dzień Kobiet", (3, 10): "Dzień Mężczyzn", (3, 21): "Pierwszy Dzień Wiosny",
    (4, 1): "Prima Aprilis", (4, 22): "Dzień Ziemi", (5, 1): "Święto Pracy",
    (5, 2): "Dzień Flagi", (5, 3): "Konstytucji 3 Maja", (5, 26): "Dzień Matki",
    (6, 1): "Dzień Dziecka", (6, 21): "Pierwszy Dzień Lata", (6, 23): "Dzień Ojca",
    (8, 15): "Święto Wojska Pol.", (9, 23): "Pierwszy Dzień Jesieni", (9, 30): "Dzień Chłopaka",
    (10, 14): "Dzień Edukacji", (11, 1): "Wszystkich Świętych", (11, 11): "Święto Niepodległości",
    (11, 29): "Dzień Podchorążego", (11, 30): "Andrzejki", (12, 4): "Barbórka",
    (12, 6): "Mikołajki", (12, 22): "Pierwszy Dzień Zimy", (12, 24): "Wigilia",
    (12, 25): "Boże Narodzenie", (12, 26): "Drugi Dzień Świąt", (12, 31): "Sylwester"
}

IMIENINY_SAMPLE = {
    (11, 28): "Lesława, Zdzisława", (11, 29): "Błażeja, Saturnina", (11, 30): "Andrzeja, Maury",
    (12, 1): "Natalii, Eligiusza", (12, 2): "Balbiny, Bibianny", (12, 3): "Franciszka, Ksawerego",
    (12, 4): "Barbary, Krystiana", (12, 5): "Sabiny, Krystyny", (12, 6): "Mikołaja, Jaremy",
}

def nth(seq, idx, default=None):
    it = list(seq)
    return it[idx] if -len(it) <= idx < len(it) else default
def fetch_weather(now):
    base_url = "https://open-meteo.com"
    query = {
        "latitude": LAT,
        "longitude": LON,
        "current": "temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,weather_code,surface_pressure,wind_speed_10m,wind_direction_10m",
        "hourly": "temperature_2m,surface_pressure,precipitation,weather_code,cloud_cover",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,sunrise,sunset,precipitation_sum,precipitation_probability_max",
        "timezone": TIMEZONE,
        "forecast_days": 7,
    }
    r = requests.get(base_url, params=query, headers={"User-Agent": "KindleWeather/3.0"}, timeout=15)
    r.raise_for_status()
    d = r.json()
    d["_offset"] = now.hour
    return d

def fetch_air_pollen_biomet(pressure, p_prev, wind_spd, wmo_code):
    aq_label, pm25, pollen = "Dobra", 12, None
    try:
        aq_url = "https://open-meteo.com"
        aq_q = {
            "latitude": LAT,
            "longitude": LON,
            "current": "pm2_5,alder_pollen,birch_pollen,grass_pollen,mugwort_pollen,ragweed_pollen",
            "timezone": TIMEZONE,
        }
        r = requests.get(aq_url, params=aq_q, timeout=10).json().get("current", {})
        pm25 = round(r.get("pm2_5") or 12)
        aq_label = "Znakomita" if pm25 <= 10 else ("Dobra" if pm25 <= 20 else ("Umiarkowana" if pm25 <= 35 else "Zła"))
        for name, kind, val, mx in (("Trawa", "grass", r.get("grass_pollen") or 0, 50.0), ("Brzoza", "tree", r.get("birch_pollen") or 0, 90.0), ("Olcha", "tree", r.get("alder_pollen") or 0, 90.0), ("Bylica", "flower", r.get("mugwort_pollen") or 0, 40.0)):
            pct = min(100, int(round((float(val) / mx) * 100)))
            if pct > 0 and (pollen is None or pct > pollen[2]):
                pollen = (name, kind, pct)
    except Exception:
        pass
    p_diff = abs(pressure - p_prev)
    biomet = ("Niekorzystny", "☹️") if (wmo_code in (95, 96, 99, 65, 75, 82, 86) or p_diff >= 3.5 or wind_spd >= 38) else (("Obojętny", "😐") if (wmo_code in (51, 53, 55, 61, 63, 71, 73, 80, 81, 45, 48) or p_diff >= 1.5 or wind_spd >= 22) else ("Korzystny", "😊"))
    return aq_label, pm25, pollen, biomet

    aq_label, pm25, pollen = "Dobra", 12, None
    try:
        r = requests.get(f"https://open-meteo.com{LAT}&longitude={LON}&current=pm2_5,alder_pollen,birch_pollen,grass_pollen,mugwort_pollen,ragweed_pollen&timezone={TIMEZONE}", timeout=10).json().get("current", {})
        pm25 = round(r.get("pm2_5") or 12)
        aq_label = "Znakomita" if pm25 <= 10 else ("Dobra" if pm25 <= 20 else ("Umiarkowana" if pm25 <= 35 else "Zła"))
        for name, kind, val, mx in (("Trawa", "grass", r.get("grass_pollen") or 0, 50.0), ("Brzoza", "tree", r.get("birch_pollen") or 0, 90.0), ("Olcha", "tree", r.get("alder_pollen") or 0, 90.0), ("Bylica", "flower", r.get("mugwort_pollen") or 0, 40.0)):
            pct = min(100, int(round((float(val) / mx) * 100)))
            if pct > 0 and (pollen is None or pct > pollen[2]):
                pollen = (name, kind, pct)
    except Exception:
        pass
    p_diff = abs(pressure - p_prev)
    biomet = ("Niekorzystny", "☹️") if (wmo_code in (95, 96, 99, 65, 75, 82, 86) or p_diff >= 3.5 or wind_spd >= 38) else (("Obojętny", "😐") if (wmo_code in (51, 53, 55, 61, 63, 71, 73, 80, 81, 45, 48) or p_diff >= 1.5 or wind_spd >= 22) else ("Korzystny", "😊"))
    return aq_label, pm25, pollen, biomet

def get_astro_and_zodiac(now):
    now_utc = now.astimezone(datetime.timezone.utc)
    obs = ephem.Observer()
    obs.lat, obs.lon, obs.date = str(LAT), str(LON), now_utc.strftime("%Y/%m/%d %H:%M:%S")
    moon = ephem.Moon(obs)
    illum = round(moon.phase)
    prev = ephem.Observer()
    prev.date = (now_utc - datetime.timedelta(hours=12)).strftime("%Y/%m/%d %H:%M:%S")
    waxing = moon.phase > ephem.Moon(prev).phase
    phase = f"Pełnia • {illum}%" if illum >= 97 else (f"Nów • {illum}%" if illum <= 3 else (f"{'Pierwsza' if waxing else 'Ostatnia'} kwadra • {illum}%" if 47 <= illum <= 53 else (f"Sierp {'przybywający' if waxing else 'ubywający'} • {illum}%" if illum < 47 else f"Garbaty {'przybywający' if waxing else 'ubywający'} • {illum}%")))

    zodiacs = (((1,20),"Koziorożec","♑"),((2,19),"Wodnik","♒"),((3,21),"Ryby","♓"),((4,20),"Baran","♈"),((5,21),"Byk","♉"),((6,21),"Bliźnięta","♊"),((7,23),"Rak","♋"),((8,23),"Lew","♌"),((9,23),"Panna","♍"),((10,23),"Waga","♎"),((11,22),"Skorpion","♏"),((12,22),"Strzelec","♐"),((12,32),"Koziorożec","♑"))
    z_name, z_sym = next(((n, s) for (m, d), n, s in zodiacs if (now.month, now.day) < (m, d)), ("Koziorożec", "♑"))
    signs = ("Baranie","Byku","Bliźniętach","Raku","Lwie","Pannie","Wadze","Skorpionie","Strzelcu","Koziorożcu","Wodniku","Rybach")
    m_sign = nth(signs, int((math.degrees(ephem.Ecliptic(moon).lon) % 360) // 30), "Baranie")

    retro = []
    for pn, ps, pc in (("Merkury","☿",ephem.Mercury),("Wenus","♀",ephem.Venus),("Mars","♂",ephem.Mars)):
        if ((math.degrees(ephem.Ecliptic(pc(obs)).lon) - math.degrees(ephem.Ecliptic(pc(prev)).lon) + 180) % 360 - 180) < 0:
            retro.append(f"{ps} {pn} (R)")
    return illum, waxing, phase, f"{z_sym} {z_name}", retro, f"☽ w {m_sign}"

