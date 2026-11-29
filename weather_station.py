import os
import base64
import subprocess
import datetime
from zoneinfo import ZoneInfo
from PIL import Image
from data_providers import (
    CITY_NAME, TIMEZONE, DEFAULT_SALON, DEFAULT_SYPIALNIA, DEFAULT_DZIECKO,
    SPECIAL_DAYS, IMIENINY_SAMPLE, nth, fetch_weather, fetch_air_pollen_biomet,
    get_astro_and_zodiac, get_mzk_live, get_aurora_and_events
)

def wmo_info(code):
    m = {0:("Słonecznie","Słonecznie"),1:("Przeważnie słonecznie","Przew. słon."),2:("Częściowe zachmurzenie","Małe zachm."),3:("Pochmurno","Pochmurno"),45:("Mgła","Mgła"),48:("Mgła osadzająca szadź","Mgła"),51:("Lekka mżawka","Mżawka"),53:("Umiarkowana mżawka","Mżawka"),55:("Gęsta mżawka","Mżawka"),61:("Słaby deszcz","Słaby deszcz"),63:("Umiarkowany deszcz","Deszcz"),65:("Silny deszcz / ulewa","Ulewa"),68:("Deszcz ze śniegiem","Deszcz/śnieg"),71:("Słaby śnieg","Słaby śnieg"),73:("Opady śniegu","Śnieg"),75:("Silna śnieżyca","Śnieżyca"),80:("Przelotny deszcz","Przel. deszcz"),82:("Gwałtowna ulewa","Ulewa"),85:("Przelotny śnieg","Przel. śnieg"),95:("Burza","Burza"),96:("Burza z gradem","Burza/grad"),99:("Burza z silnym gradem","Burza/grad")}
    return m.get(code, ("Zachmurzenie", "Zachmurz."))

def weather_svg(code, temp_c=15, size=60):
    sun_c = "#F7F7F7" if (code == 0 and temp_c >= 18) else ("#D4D4D4" if code == 0 else "#BDBDBD")
    c_l, c_d = ("#7A7A7A","#525252") if code in (55,65,67,75,82,86,95,96,99) else (("#A8A8A8","#828282") if code in (53,63,68,73,81) else (("#C8C8C8","#A6A6A6") if code in (51,61,71,80,85) else ("#ECECEC","#CECECE")))
    sun = f'<circle cx="32" cy="32" r="13" fill="{sun_c}" stroke="#111" stroke-width="2.5"/><g stroke="#111" stroke-width="2.5" stroke-linecap="round"><line x1="32" y1="7" x2="32" y2="14"/><line x1="32" y1="50" x2="32" y2="57"/><line x1="7" y1="32" x2="14" y2="32"/><line x1="50" y1="32" x2="57" y2="32"/><line x1="14" y1="14" x2="19" y2="19"/><line x1="45" y1="45" x2="50" y2="50"/><line x1="50" y1="14" x2="45" y2="19"/><line x1="19" y1="45" x2="14" y2="50"/></g>'
    psun = f'<circle cx="43" cy="21" r="10" fill="{sun_c}" stroke="#111" stroke-width="2.2"/><g stroke="#111" stroke-width="2.2" stroke-linecap="round"><line x1="43" y1="4" x2="43" y2="8"/><line x1="56" y1="21" x2="60" y2="21"/><line x1="52" y1="11" x2="55" y2="8"/><line x1="33" y1="11" x2="30" y2="8"/></g>'
    cloud = f'<path d="M17 44 H47 A10 10 0 0 0 46 24.5 A14 14 0 0 0 19.5 21.5 A11 11 0 0 0 17 44 Z" fill="{c_l}" stroke="#111" stroke-width="2.5" stroke-linejoin="round"/><path d="M18 42.5 H46.5 A8.5 8.5 0 0 0 46 26.5 C43 33 34 36 18 37 Z" fill="{c_d}" opacity="0.65"/>'
    fx = ""
    if code in (45, 48):
        fx = '<g stroke="#111" stroke-width="2.3" stroke-linecap="round"><line x1="12" y1="49" x2="52" y2="49"/><line x1="16" y1="54" x2="48" y2="54"/></g>'
    elif code in (51,53,55,61,63,65,80,81,82):
        drops = (22,32,42) if code in (51,61,80) else ((19,27,35,43) if code in (53,63,81) else (16,22,28,34,40,46))
        fx = '<g stroke="#111" stroke-width="2.2" stroke-linecap="round">' + "".join(f'<line x1="{x}" y1="47" x2="{x-3}" y2="56"/>' for x in drops) + '</g>'
    elif code in (71,73,75,85,86):
        flakes = (22,32,42) if code in (71,85) else (17,25,33,41,49)
        fx = '<g stroke="#111" stroke-width="1.8" stroke-linecap="round">' + "".join(f'<line x1="{x-3}" y1="52" x2="{x+3}" y2="52"/><line x1="{x}" y1="49" x2="{x}" y2="55"/>' for x in flakes) + '</g>'
    elif code == 68:
        fx = '<g stroke="#111" stroke-width="2.1" stroke-linecap="round"><line x1="21" y1="47" x2="18" y2="56"/><line x1="39" y1="47" x2="36" y2="56"/><line x1="27" y1="52" x2="33" y2="52"/><line x1="30" y1="49" x2="30" y2="55"/></g>'
    elif code in (95,96,99):
        hail = '<circle cx="20" cy="54" r="2.2" fill="#FFF" stroke="#111" stroke-width="1.3"/><circle cx="44" cy="54" r="2.2" fill="#FFF" stroke="#111" stroke-width="1.3"/>' if code in (96,99) else ""
        fx = f'<polygon points="33,42 25,53 31,53 28,62 40,49 34,49" fill="#F2F2F2" stroke="#111" stroke-width="1.8"/>{hail}'
    body = sun if code == 0 else ((psun + cloud) if code in (1, 2) else (cloud + fx))
    return f'<svg width="{size}" height="{size}" viewBox="0 0 64 64">{body}</svg>'

def photo_moon_svg(illum, waxing, size=76):
    b64 = ""
    if os.path.exists("moon.png"):
        with open("moon.png", "rb") as mf:
            b64 = base64.b64encode(mf.read()).decode("ascii")
    f = illum / 100.0
    rx = abs(1.0 - 2.0 * f) * 44
    s1 = 0 if waxing else 1
    s2 = 0 if (waxing and f >= 0.5) or (not waxing and f < 0.5) else 1
    shadow = ""
    if illum <= 3:
        shadow = '<circle cx="50" cy="50" r="44" fill="#111" opacity="0.82"/>'
    elif illum < 97:
        shadow = f'<path d="M50,6 A44,44 0 0,{s1} 50,94 A{rx:.1f},44 0 0,{s2} 50,6 Z" fill="#111" opacity="0.76"/>'
    img_tag = f'<image href="data:image/png;base64,{b64}" x="6" y="6" width="88" height="88" preserveAspectRatio="xMidYMid meet"/>' if b64 else '<circle cx="50" cy="50" r="44" fill="#CCC"/>'
    return f'<svg width="{size}" height="{size}" viewBox="0 0 100 100"><defs><clipPath id="mClip"><circle cx="50" cy="50" r="44"/></clipPath></defs><g clip-path="url(#mClip)">{img_tag}{shadow}</g><circle cx="50" cy="50" r="44" fill="none" stroke="#111" stroke-width="3"/></svg>'

def zodiac_svg(name):
    glyphs = {
        "Koziorożec": '<path d="M4 6 L9 18 L14 8 C16 6 20 8 19 13 C18 17 14 19 12 16 C10 13 15 11 18 15 L21 20" stroke="#111" stroke-width="2.4" fill="none" stroke-linecap="round" stroke-linejoin="round"/><circle cx="15" cy="14" r="2.5" fill="none" stroke="#111" stroke-width="1.6"/>',
        "Wodnik": '<path d="M3 9 L7 5.5 L11 9 L15 5.5 L19 9 L21 7.5 M3 15.5 L7 12 L11 15.5 L15 12 L19 15.5 L21 14" stroke="#111" stroke-width="2.4" fill="none" stroke-linecap="round" stroke-linejoin="round"/>',
        "Ryby": '<path d="M5 4 C10 9 10 15 5 20 M19 4 C14 9 14 15 19 20 M3.5 12 H20.5" stroke="#111" stroke-width="2.4" fill="none" stroke-linecap="round"/><circle cx="5" cy="4" r="1.2" fill="#111"/><circle cx="19" cy="4" r="1.2" fill="#111"/><circle cx="5" cy="20" r="1.2" fill="#111"/><circle cx="19" cy="20" r="1.2" fill="#111"/>',
        "Baran": '<path d="M12 20 V9 C12 4.5 5 3.5 4.5 8 C4 11 7 12 8.5 10 M12 9 C12 4.5 19 3.5 19.5 8 C20 11 17 12 15.5 10" stroke="#111" stroke-width="2.5" fill="none" stroke-linecap="round"/>',
        "Byk": '<path d="M5 4.5 C5 9.5 19 9.5 19 4.5" stroke="#111" stroke-width="2.5" fill="none" stroke-linecap="round"/><circle cx="12" cy="14.5" r="5.5" fill="none" stroke="#111" stroke-width="2.4"/>',
        "Bliźnięta": '<path d="M4.5 5 Q12 8 19.5 5 M4.5 19 Q12 16 19.5 19 M9 6.5 V17.5 M15 6.5 V17.5" stroke="#111" stroke-width="2.4" fill="none" stroke-linecap="round"/>',
        "Rak": '<circle cx="17.5" cy="8" r="3" fill="none" stroke="#111" stroke-width="2.2"/><path d="M15.5 5.2 C9 4.5 5 7.5 4.5 11" stroke="#111" stroke-width="2.2" fill="none" stroke-linecap="round"/><circle cx="6.5" cy="16" r="3" fill="none" stroke="#111" stroke-width="2.2"/><path d="M8.5 18.8 C15 19.5 19 16.5 19.5 13" stroke="#111" stroke-width="2.2" fill="none" stroke-linecap="round"/>',
        "Lew": '<circle cx="6.5" cy="15.5" r="3" fill="none" stroke="#111" stroke-width="2.3"/><path d="M8.5 13.5 C8.5 7 13 4.5 16 6.5 C19 8.5 16.5 14 15.5 17 C14.5 19.5 17.5 20.5 19.5 18.5" stroke="#111" stroke-width="2.4" fill="none" stroke-linecap="round"/>',
        "Panna": '<path d="M4 6 V17 M4 9 C4 6 8 6 8 9 V17 M8 9 C8 6 12 6 12 9 V17 M12 9 C12 6 16 6 16 10 C16 15 13 18 10 20 M14 13 L19.5 19" stroke="#111" stroke-width="2.3" fill="none" stroke-linecap="round"/>',
        "Waga": '<path d="M3.5 18.5 H20.5 M3.5 14.5 H8 A4 4 0 1 1 16 14.5 H20.5" stroke="#111" stroke-width="2.4" fill="none" stroke-linecap="round"/>',
        "Skorpion": '<path d="M4 6 V17 M4 9 C4 6 8 6 8 9 V17 M8 9 C8 6 12 6 12 9 V16 C12 19 15 19 18 16 L20.5 18.5 M17 15 H20.5 V18.5" stroke="#111" stroke-width="2.3" fill="none" stroke-linecap="round" stroke-linejoin="round"/>',
        "Strzelec": '<path d="M5 19 L19 5 M12.5 5 H19 V11.5 M6.5 11.5 L12.5 17.5 M4 16.5 L7.5 20" stroke="#111" stroke-width="2.4" fill="none" stroke-linecap="round" stroke-linejoin="round"/>',
    }
    inner = glyphs.get(name, glyphs["Strzelec"])
    return f'<svg width="36" height="36" viewBox="0 0 24 24">{inner}</svg>'

def ui_icon(name):
    d = {
        "drop": '<path d="M12 2.5 C12 2.5 5 10.5 5 15.5 A7 7 0 0 0 19 15.5 C19 10.5 12 2.5 12 2.5 Z" fill="#222" stroke="#111" stroke-width="1.5"/>',
        "wind": '<path d="M3 8 H16 A3 3 0 1 0 13 5 M2 13 H19 A3 3 0 1 1 16 16 M5 18 H13" stroke="#111" stroke-width="2.2" fill="none" stroke-linecap="round"/>',
        "leaf": '<path d="M19 4 C10 4 5 10 5 19 C14 19 20 14 20 5 Z" fill="#CCC" stroke="#111" stroke-width="2"/><path d="M4 20 L15 9" stroke="#111" stroke-width="2" stroke-linecap="round"/>',
        "bio_good": '<circle cx="12" cy="12" r="9.5" fill="#FFF" stroke="#111" stroke-width="2"/><circle cx="9" cy="9.5" r="1.4" fill="#111"/><circle cx="15" cy="9.5" r="1.4" fill="#111"/><path d="M8 14 Q12 18 16 14" stroke="#111" stroke-width="2" fill="none" stroke-linecap="round"/>',
        "bio_ok": '<circle cx="12" cy="12" r="9.5" fill="#E0E0E0" stroke="#111" stroke-width="2"/><circle cx="9" cy="9.5" r="1.4" fill="#111"/><circle cx="15" cy="9.5" r="1.4" fill="#111"/><line x1="8.5" y1="15" x2="15.5" y2="15" stroke="#111" stroke-width="2" stroke-linecap="round"/>',
        "bio_bad": '<circle cx="12" cy="12" r="9.5" fill="#BBB" stroke="#111" stroke-width="2"/><circle cx="9" cy="9.5" r="1.4" fill="#111"/><circle cx="15" cy="9.5" r="1.4" fill="#111"/><path d="M8 16.5 Q12 13 16 16.5" stroke="#111" stroke-width="2" fill="none" stroke-linecap="round"/>',
        "sun_rise": '<path d="M5 18 A7 7 0 0 1 19 18 Z" fill="#FFF" stroke="#111" stroke-width="1.8"/><path d="M12 8 V2 M9.5 4.5 L12 2 L14.5 4.5 M3 13 L5.5 14.5 M21 13 L18.5 14.5" stroke="#111" stroke-width="1.8" fill="none" stroke-linecap="round"/><line x1="2" y1="18" x2="22" y2="18" stroke="#111" stroke-width="1.8"/><line x1="6" y1="21.5" x2="18" y2="21.5" stroke="#111" stroke-width="1.8"/>',
        "sun_set": '<path d="M5 18 A7 7 0 0 1 19 18 Z" fill="#333" stroke="#111" stroke-width="1.8"/><path d="M12 2 V8 M9.5 5.5 L12 8 L14.5 5.5 M3 13 L5.5 14.5 M21 13 L18.5 14.5" stroke="#111" stroke-width="1.8" fill="none" stroke-linecap="round"/><line x1="2" y1="18" x2="22" y2="18" stroke="#111" stroke-width="1.8"/><line x1="6" y1="21.5" x2="18" y2="21.5" stroke="#111" stroke-width="1.8"/>',
        "clock": '<circle cx="12" cy="12" r="9.5" fill="#FFF" stroke="#111" stroke-width="2"/><path d="M12 6.5 V12 L16 14" stroke="#111" stroke-width="2" fill="none" stroke-linecap="round"/>',
        "salon": '<rect x="3" y="4" width="18" height="9" rx="2" fill="#FFF" stroke="#111" stroke-width="2"/><rect x="1" y="9" width="3.5" height="8" rx="1" fill="#CCC" stroke="#111" stroke-width="1.8"/><rect x="19.5" y="9" width="3.5" height="8" rx="1" fill="#CCC" stroke="#111" stroke-width="1.8"/><rect x="4.5" y="12" width="15" height="5" fill="#E0E0E0" stroke="#111" stroke-width="1.8"/>',
        "bed": '<path d="M2 4 V19 M22 9 V19 M2 13 H22 M2 16 H22" stroke="#111" stroke-width="2" stroke-linecap="round"/><rect x="4" y="8.5" width="7" height="4" rx="1" fill="#FFF" stroke="#111" stroke-width="1.5"/>',
        "bear": '<circle cx="6" cy="6" r="3.5" fill="#CCC" stroke="#111" stroke-width="1.8"/><circle cx="18" cy="6" r="3.5" fill="#CCC" stroke="#111" stroke-width="1.8"/><circle cx="12" cy="13" r="8" fill="#EAEAEA" stroke="#111" stroke-width="2"/><circle cx="9.5" cy="11.5" r="1.2" fill="#111"/><circle cx="14.5" cy="11.5" r="1.2" fill="#111"/><ellipse cx="12" cy="15" rx="2.5" ry="1.8" fill="#111"/>',
        "tram": '<path d="M8 3 L14 1 L11 4" stroke="#111" stroke-width="1.6" fill="none"/><rect x="4" y="4" width="16" height="14" rx="2" fill="#FFF" stroke="#111" stroke-width="1.8"/><rect x="6" y="6.5" width="12" height="5" fill="#CCC"/><circle cx="8" cy="19.5" r="1.6" fill="#111"/><circle cx="16" cy="19.5" r="1.6" fill="#111"/>',
        "bus": '<rect x="3" y="4" width="18" height="14" rx="2" fill="#FFF" stroke="#111" stroke-width="1.8"/><rect x="5" y="6.5" width="14" height="5.5" fill="#CCC"/><circle cx="7.5" cy="19.5" r="1.6" fill="#111"/><circle cx="16.5" cy="19.5" r="1.6" fill="#111"/>',
    }
    sz = "26" if name in ("sun_rise", "sun_set", "clock", "salon", "bed", "bear") else "16"
    return f'<svg width="{sz}" height="{sz}" viewBox="0 0 24 24" style="vertical-align:-3px">{d.get(name, "")}</svg>'

return ''
elif name == "sun_rise":
return ''
elif name == "sun_set":
return ''
elif name == "clock":
return ''
elif name == "salon":
return ''
elif name == "bed":
return ''
elif name == "bear":
return ''
elif name == "tram":
return ''
elif name == "bus":
return ''
return ""
def build_html():
    now = datetime.datetime.now(ZoneInfo(TIMEZONE))
    w = fetch_weather(now)
    off = w.get("_offset", now.hour)
    curr = w.get("current", {})
    hourly = w.get("hourly", {})
    daily = w.get("daily", {})

    t_now = round(curr.get("temperature_2m", 0))
    feels = round(curr.get("apparent_temperature", t_now))
    hum = round(curr.get("relative_humidity_2m", 50))
    wind = round(curr.get("wind_speed_10m", 0))
    press = round(curr.get("surface_pressure", 1013))
    wmo = curr.get("weather_code", 3)
    desc_pl, _ = wmo_info(wmo)
    p_prev = nth(hourly.get("surface_pressure", ()), max(0, off - 3), press)
    p_arr = "↗" if press > p_prev + 1 else ("↘" if press < p_prev - 1 else "→")

    aq_lbl, pm25, pollen, biomet = fetch_air_pollen_biomet(press, p_prev, wind, wmo)
    bio_txt, _ = biomet
    bio_ico = ui_icon("bio_good" if bio_txt == "Korzystny" else ("bio_ok" if bio_txt == "Obojętny" else "bio_bad"))
    illum, waxing, m_phase, z_title, retro_l, m_sign = get_astro_and_zodiac(now)
    astro_evs = get_aurora_and_events(now)

    p_sum = nth(daily.get("precipitation_sum", ()), 0, 0.0)
    p_prob = nth(daily.get("precipitation_probability_max", ()), 0, 0)
    p_type = "Brak opadów" if p_sum == 0 else ("Śnieg" if t_now <= 0 else "Przelotny deszcz")

    sr = str(nth(daily.get("sunrise", ()), 0, "07:00"))[-5:]
    ss = str(nth(daily.get("sunset", ()), 0, "16:00"))[-5:]
    try:
        dur = datetime.datetime.strptime(ss, "%H:%M") - datetime.datetime.strptime(sr, "%H:%M")
        dur_txt = f"{dur.seconds//3600} godz. {(dur.seconds%3600)//60} min."
    except Exception:
        dur_txt = "8 godz. 0 min."

    h_temps = [round(nth(hourly.get("temperature_2m", ()), off + i + 1, t_now)) for i in range(5)]
    h_codes = [nth(hourly.get("weather_code", ()), off + i + 1, 3) for i in range(5)]
    h_prec = [float(nth(hourly.get("precipitation", ()), off + i + 1, 0.0) or 0.0) for i in range(5)]
    h_lbls = [str(nth(hourly.get("time", ()), off + i + 1, "12:00"))[-5:] for i in range(5)]
    tmin_h, tmax_h = min(h_temps), max(h_temps)
    span_h = max(1, tmax_h - tmin_h)
    xs = [int(28 + i * 55.75) for i in range(5)]
    ys = [44 - int(((ht - tmin_h) / span_h) * 20) for ht in h_temps]

    bars_html = ""
    for i in range(5):
        if h_prec[i] > 0:
            bh = min(38, max(6, int(h_prec[i] * 12)))
            hc = h_codes[i]
            cls = "bar-snow" if hc in (71,73,75,85,86) else ("bar-sleet" if hc == 68 else "bar-rain")
            bars_html += f'<div class="pbar {cls}" style="left:{xs[i]-1}px;height:{bh}px"></div>'

    pts_str = " ".join(f"{xs[i]},{ys[i]}" for i in range(5))
    poly_str = f"{xs[0]},62 {pts_str} {xs[-1]},62"
    dots_svg = "".join(f'<circle cx="{xs[i]}" cy="{ys[i]}" r="3.5" fill="#111"/><text x="{xs[i]}" y="{ys[i]-8}" text-anchor="middle" font-size="11" font-weight="bold">{h_temps[i]}°C</text>' for i in range(5))
    h_cols = "".join(f'<div class="hcol"><b>{h_lbls[i]}</b>{weather_svg(h_codes[i], h_temps[i], 34)}</div>' for i in range(5))

    dni_s = ("PON", "WTO", "ŚRO", "CZW", "PIĄ", "SOB", "NIE")
    days_html = ""
    for d in range(7):
        dt_d = now + datetime.timedelta(days=d)
        wd = dt_d.weekday()
        d_cls = "dcol sat" if wd == 5 else ("dcol sun" if wd == 6 else "dcol")
        dc = nth(daily.get("weather_code", ()), d, 3)
        tmax = round(nth(daily.get("temperature_2m_max", ()), d, t_now))
        tmin = round(nth(daily.get("temperature_2m_min", ()), d, t_now))
        _, short_d = wmo_info(dc)
        days_html += f'<div class="{d_cls}"><div class="dname">{dni_s[wd]}</div><div class="dtemp"><b>{tmax}°</b><span>/{tmin}°</span></div>{weather_svg(dc, tmax, 40)}<div class="ddesc">{short_d}</div></div>'

    allergy_html = ""
    if pollen:
        p_name, p_kind, p_pct = pollen
        p_svg = '<svg width="13" height="13" viewBox="0 0 24 24" style="vertical-align:-2px"><path d="M5 21 C5 12 3 7 2 4 M11 21 C11 10 11 5 12 2 M17 21 C17 11 19 6 21 3" stroke="#111" stroke-width="2.4" fill="none"/></svg>' if p_kind == "grass" else '<svg width="13" height="13" viewBox="0 0 24 24" style="vertical-align:-2px"><circle cx="12" cy="12" r="4" fill="#444"/><circle cx="12" cy="5" r="3" fill="#BBB" stroke="#111"/><circle cx="12" cy="19" r="3" fill="#BBB" stroke="#111"/><circle cx="5" cy="12" r="3" fill="#BBB" stroke="#111"/><circle cx="19" cy="12" r="3" fill="#BBB" stroke="#111"/></svg>'
        allergy_html = f' &bull; Alergia: {p_svg} <b>{p_name} {p_pct}%</b>'

    astro_sub = f'<div class="aev">✨ <b>{astro_evs[0][0]}</b>: {astro_evs[0][1]}</div>' if astro_evs else ""
    z_parts = z_title.split(" ", 1)
    z_name_txt = nth(z_parts, 1, "Strzelec")
    retro_html = f'<div class="zretro">{", ".join(retro_l)}</div>' if retro_l else ""

    mzk_day, trams, sn_l, ko_l = get_mzk_live(now)
    tram_txt = " &bull; ".join(trams) if trams else "Brak kursów nocnych"
    sn_txt = " ".join(f'<span class="badge">L{ln}</span> <b>{tm}</b>→{dr[:5]}' for ln, tm, dr in sn_l) or "Brak kursów"
    ko_txt = " ".join(f'<span class="badge">L{ln}</span> <b>{tm}</b>→{dr[:5]}' for ln, tm, dr in ko_l) or "Brak kursów"

    dni_f = ("Poniedziałek", "Wtorek", "Środa", "Czwartek", "Piątek", "Sobota", "Niedziela")
    mies = ("", "stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca", "sierpnia", "września", "października", "listopada", "grudnia")
    im = IMIENINY_SAMPLE.get((now.month, now.day), "")
    sp = SPECIAL_DAYS.get((now.month, now.day), "")
    top_txt = f"• {dni_f[now.weekday()]}, {now.day} {mies[now.month]} {now.year} • Akt. {now.strftime('%H:%M')}" + (f" • Im. {im}" if im else "") + (f" • {sp}" if sp else "")
    bat_pct = int(os.getenv("KINDLE_BAT", "84"))

    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><link rel="stylesheet" href="style.css"></head><body>
    <div class="top">
      <div class="top-l"><b>{CITY_NAME}</b> {top_txt}</div>
      <div class="bat-wrap"><div class="bat-body"><div class="bat-fill" style="width:{bat_pct}%"></div><span class="bat-txt">{bat_pct}%</span></div><div class="bat-tip"></div></div>
    </div>
    <div class="main">
      <div class="left-col">
        <div class="curr-row"><div class="temp-big">{t_now}°C</div>{weather_svg(wmo, t_now, 124)}</div>
        <div class="desc-big">{desc_pl}</div>
        <div class="det">
          <div>{ui_icon('drop')} Opady: <b>{p_type}</b> &bull; Prawdop.: <b>{p_prob}%</b> &bull; Ilość: <b>{p_sum} mm</b></div>
          <div>{ui_icon('wind')} Odczuwalna: <b>{feels}°C</b> &bull; Wiatr: <b>{wind} km/h</b> &bull; Ciśn.: <b>{press} hPa {p_arr}</b></div>
          <div>{ui_icon('leaf')} Powietrze: <b>{aq_lbl} ({pm25} µg/m³)</b> &bull; Wilg.: <b>{hum}%</b> &bull; Biomet: {bio_ico} <b>{bio_txt}</b>{allergy_html}</div>
        </div>
        <div class="sun-bar">
          <div class="sitem">{ui_icon('sun_rise')}<div>Wschód<b>{sr}</b></div></div>
          <div class="sitem">{ui_icon('sun_set')}<div>Zachód<b>{ss}</b></div></div>
          <div class="sitem">{ui_icon('clock')}<div>Dzień trwa:<b>{dur_txt}</b></div></div>
        </div>
        <div class="days">{days_html}</div>
      </div>
      <div class="right-col">
        <div class="hbox"><div class="hgrid"><div></div><div></div><div></div><div></div><div></div></div>{bars_html}<svg width="279" height="68" style="position:relative;z-index:2"><defs><linearGradient id="gT" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#999" stop-opacity="0.65"/><stop offset="100%" stop-color="#E4E4E4" stop-opacity="0.1"/></linearGradient></defs><polygon points="{poly_str}" fill="url(#gT)"/><polyline points="{pts_str}" fill="none" stroke="#111" stroke-width="2.5"/>{dots_svg}</svg><div class="hcols">{h_cols}</div></div>
        <div class="astro">{photo_moon_svg(illum, waxing, 76)}<div><b style="font-size:13.5px">{m_phase}</b>{astro_sub}</div></div>
        <div class="rooms">
          <div class="rcell"><div class="rhead">{ui_icon('salon')} Salon</div><b>{DEFAULT_SALON[0]} / {DEFAULT_SALON[1]}</b></div>
          <div class="rcell"><div class="rhead">{ui_icon('bed')} Sypialnia</div><b>{DEFAULT_SYPIALNIA[0]} / {DEFAULT_SYPIALNIA[1]}</b></div>
          <div class="rcell"><div class="rhead">{ui_icon('bear')} Pokój dziecka</div><b>{DEFAULT_DZIECKO[0]} / {DEFAULT_DZIECKO[1]}</b></div>
          <div class="rcell zcell">{zodiac_svg(z_name_txt)}<div class="zname">{z_name_txt}</div><div class="zdiv"></div>{retro_html}<div class="zmoon">{m_sign}</div></div>
        </div>
      </div>
    </div>
    <div class="mzk">
      <div class="mzk-c1">{ui_icon('tram')} <b>Chełmińska (L2 → Tarpno) [{mzk_day}]:</b><br><b>{tram_txt}</b></div>
      <div class="mzk-c2">{ui_icon('bus')} <b>Śniadeckich:</b><br>{sn_txt}</div>
      <div class="mzk-c3">{ui_icon('bus')} <b>Korczaka - Wysp.:</b><br>{ko_txt}</div>
    </div></body></html>"""
    with open("dashboard.html", "w", encoding="utf-8") as f:
        f.write(html)

if __name__ == "__main__":
    build_html()
    cmd = ["chromium-browser", "--headless", "--no-sandbox", "--disable-gpu", "--window-size=800,600", "--screenshot=raw.png", f"file://{os.path.abspath('dashboard.html')}"]
    try:
        subprocess.run(cmd, check=True)
    except Exception:
        cmd = ["chromium", "--headless", "--no-sandbox", "--disable-gpu", "--window-size=800,600", "--screenshot=raw.png", f"file://{os.path.abspath('dashboard.html')}"]
        subprocess.run(cmd, check=True)
    Image.open("raw.png").convert("L").save("weather.png")
    print("Gotowe!")
