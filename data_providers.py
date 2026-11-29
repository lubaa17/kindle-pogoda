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
def met_to_wmo(sym):
    s = str(sym).lower()
    if "thunder" in s:
        return 95
    if "sleet" in s:
        return 68
    if "heavysnow" in s:
        return 75
    if "snow" in s:
        return 71
    if "heavyrain" in s:
        return 65
    if "rain" in s or "drizzle" in s:
        return 61
    if "fog" in s:
        return 45
    if "clearsky" in s:
        return 0
    if "fair" in s or "partlycloudy" in s:
        return 2
    return 3

def fetch_weather(now):
    url = "https://" + "api.met.no/weatherapi/locationforecast/2.0/compact"
    headers = {"User-Agent": "KindleWeatherGrudziadz/3.0 (kontakt@grudziadz-pogoda.pl)"}
    r = requests.get(url, params={"lat": LAT, "lon": LON}, headers=headers, timeout=20)
    r.raise_for_status()
    ts = r.json().get("properties", {}).get("timeseries", ())
    inst = nth(ts, 0, {}).get("data", {}).get("instant", {}).get("details", {})
    nxt0 = nth(ts, 0, {}).get("data", {}).get("next_1_hours", {})
    t_now = inst.get("air_temperature", 5.0)
    w_spd = round(inst.get("wind_speed", 2.0) * 3.6)
    press = inst.get("air_pressure_at_sea_level", 1013)
    wmo0 = met_to_wmo(nxt0.get("summary", {}).get("symbol_code", "cloudy"))

    h_temps, h_times, h_codes, h_prec, h_press, h_clouds = [], [], [], [], [], []
    for i in range(12):
        row = nth(ts, min(i, len(ts) - 1), {})
        det = row.get("data", {}).get("instant", {}).get("details", {})
        nxt = row.get("data", {}).get("next_1_hours", {})
        h_temps.append(det.get("air_temperature", t_now))
        dt_loc = datetime.datetime.fromisoformat(row.get("time", "").replace("Z", "+00:00")).astimezone(ZoneInfo(TIMEZONE))
        h_times.append(dt_loc.strftime("%Y-%m-%dT%H:%M"))
        h_codes.append(met_to_wmo(nxt.get("summary", {}).get("symbol_code", "cloudy")))
        h_prec.append(nxt.get("details", {}).get("precipitation_amount", 0.0))
        h_press.append(det.get("air_pressure_at_sea_level", press))
        h_clouds.append(det.get("cloud_area_fraction", 50))

    d_max, d_min, d_codes, d_psum, d_pprob, d_sr, d_ss = [], [], [], [], [], [], []
    obs = ephem.Observer()
    obs.lat, obs.lon = str(LAT), str(LON)
    for d in range(7):
        day_dt = now + datetime.timedelta(days=d)
        obs.date = day_dt.strftime("%Y/%m/%d 00:00:00")
        try:
            d_sr.append(ephem.localtime(obs.next_rising(ephem.Sun())).strftime("%Y-%m-%dT%H:%M"))
            d_ss.append(ephem.localtime(obs.next_setting(ephem.Sun())).strftime("%Y-%m-%dT%H:%M"))
        except Exception:
            d_sr.append("2026-01-01T07:30")
            d_ss.append("2026-01-01T15:30")
        d_str = day_dt.strftime("%Y-%m-%d")
        dt_list = [x.get("data", {}).get("instant", {}).get("details", {}).get("air_temperature", t_now) for x in ts if x.get("time", "").startswith(d_str)]
        dc_list = [met_to_wmo(x.get("data", {}).get("next_6_hours", x.get("data", {}).get("next_1_hours", {})).get("summary", {}).get("symbol_code", "cloudy")) for x in ts if x.get("time", "").startswith(d_str)]
        d_max.append(max(dt_list) if dt_list else t_now + 2)
        d_min.append(min(dt_list) if dt_list else t_now - 2)
        d_codes.append(nth(dc_list, len(dc_list) // 2, wmo0) if dc_list else wmo0)
        d_psum.append(nth(h_prec, 0, 0.0) if d == 0 else 0.0)
        d_pprob.append(75 if (d == 0 and nth(h_prec, 0, 0.0) > 0) else 15)

    return {
        "_offset": 0,
        "current": {
            "temperature_2m": t_now,
            "relative_humidity_2m": inst.get("relative_humidity", 60),
            "apparent_temperature": round(t_now - (w_spd * 0.12)),
            "weather_code": wmo0,
            "surface_pressure": press,
            "wind_speed_10m": w_spd,
            "wind_direction_10m": inst.get("wind_from_direction", 180),
        },
        "hourly": {"temperature_2m": h_temps, "time": h_times, "weather_code": h_codes, "precipitation": h_prec, "surface_pressure": h_press, "cloud_cover": h_clouds},
        "daily": {"weather_code": d_codes, "temperature_2m_max": d_max, "temperature_2m_min": d_min, "sunrise": d_sr, "sunset": d_ss, "precipitation_sum": d_psum, "precipitation_probability_max": d_pprob},
    }


def fetch_air_pollen_biomet(pressure, p_prev, wind_spd, wmo_code):
    aq_label, pm25, pollen = "Dobra", 12, None
    try:
        aq_url = "https://" + "://open-meteo.com"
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
       waxing = moon.phase > ephem.Moon(prev).phase
    if illum >= 97:
        phase = f"Pełnia • {illum}%"
    elif illum <= 3:
        phase = f"Nów • {illum}%"
    elif 47 <= illum <= 53:
        phase = f"{'Pierwsza' if waxing else 'Ostatnia'} kwadra • {illum}%"
    elif illum < 47:
        phase = f"{'Przybywający' if waxing else 'Malejący'} sierp • {illum}%"
    else:
        phase = f"{'Poszerzony przybywający' if waxing else 'Garbaty ubywający'} • {illum}%"

    zodiacs = (((1,20),"Koziorożec","♑"),((2,19),"Wodnik","♒"),((3,21),"Ryby","♓"),((4,20),"Baran","♈"),((5,21),"Byk","♉"),((6,21),"Bliźnięta","♊"),((7,23),"Rak","♋"),((8,23),"Lew","♌"),((9,23),"Panna","♍"),((10,23),"Waga","♎"),((11,22),"Skorpion","♏"),((12,22),"Strzelec","♐"),((12,32),"Koziorożec","♑"))
    z_name, z_sym = next(((n, s) for (m, d), n, s in zodiacs if (now.month, now.day) < (m, d)), ("Koziorożec", "♑"))
    signs = ("Baranie","Byku","Bliźniętach","Raku","Lwie","Pannie","Wadze","Skorpionie","Strzelcu","Koziorożcu","Wodniku","Rybach")
    m_sign = nth(signs, int((math.degrees(ephem.Ecliptic(moon).lon) % 360) // 30), "Baranie")

    retro = []
    for pn, ps, pc in (("Merkury","☿",ephem.Mercury),("Wenus","♀",ephem.Venus),("Mars","♂",ephem.Mars)):
        if ((math.degrees(ephem.Ecliptic(pc(obs)).lon) - math.degrees(ephem.Ecliptic(pc(prev)).lon) + 180) % 360 - 180) < 0:
            retro.append(f"{ps} {pn} (R)")
    return illum, waxing, phase, f"{z_sym} {z_name}", retro, f"☽ w {m_sign}"
def get_mzk_live(now):
    now_hhmm = now.strftime("%H:%M")
    y, m, d = now.year, now.month, now.day
    fixed = {(1,1),(1,6),(5,1),(5,3),(8,15),(11,1),(11,11),(12,24),(12,25),(12,26)}
    day_key, day_lbl = ("swieto", "Święto") if ((m, d) in fixed or now.weekday() == 6) else (("sobota", "Sobota") if now.weekday() == 5 else ("roboczy", "Roboczy"))
    fb_tram = {
        "roboczy": ("05:05","05:25","05:45","06:05","06:25","06:45","07:05","15:05","15:25","15:45","16:05","16:25","16:45","17:15","18:15","19:15","20:15","21:15","22:35"),
        "sobota": ("06:10","06:40","07:10","08:10","09:10","10:10","11:10","12:10","13:10","14:10","15:10","16:10","16:40","17:40","18:40","19:40","20:40","21:40","22:10"),
        "swieto": ("07:10","07:40","08:40","09:40","10:40","11:40","12:40","13:40","14:40","15:40","16:10","16:40","17:40","18:40","19:40","20:40","21:40","22:10"),
    }
    trams = [t for t in fb_tram[day_key] if t >= now_hhmm][:3]
    sn = [("12", t, "Tarpno") for t in ("06:15","07:15","08:15","12:15","14:15","16:04","16:34","18:15","20:15") if t >= now_hhmm][:1] + [("14", t, "Al. 23 St.") for t in ("06:40","07:40","09:40","13:40","15:40","16:12","16:42","19:40") if t >= now_hhmm][:1]
    ko = [("17", t, "Tarpno") for t in ("06:20","07:20","08:20","10:20","12:20","14:20","16:08","16:38","18:20","20:20") if t >= now_hhmm][:2]
    return day_lbl, trams, sn, ko

def get_aurora_and_events(now):
    evs = []
    try:
        kp_res = requests.get("https://" + "services.swpc.noaa.gov/products/noaa-planetary-k-index.json", timeout=8).json()
        kp = float(nth(nth(kp_res, -1, ()), 1, 0.0))
        if kp >= 6.0:
            evs.append(("Zorza polarna", f"Indeks Kp {kp:.1f}"))
    except Exception:
        pass
    showers = (("Kwadrantydy",(1,1),(1,5),110),("Lirydy",(4,21),(4,24),18),("Perseidy",(8,11),(8,14),100),("Orionidy",(10,20),(10,23),20),("Leonidy",(11,16),(11,19),15),("Geminidy",(12,12),(12,15),120))
    for name, (sm, sd), (em, ed), zhr in showers:
        if (sm, sd) <= (now.month, now.day) <= (em, ed):
            evs.append((f"Noc {name}", f"Do {zhr} meteorów/h"))
    return evs

