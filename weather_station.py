import os
import io
import math
import base64
import subprocess
import datetime
from zoneinfo import ZoneInfo
from PIL import Image, ImageDraw
from data_providers import (
    CITY_NAME, TIMEZONE, DEFAULT_SALON, DEFAULT_SYPIALNIA, DEFAULT_DZIECKO,
    SPECIAL_DAYS, IMIENINY_SAMPLE, nth, fetch_weather, fetch_air_pollen_biomet,
    get_astro_and_zodiac, get_mzk_live, get_aurora_and_events
)

def wmo_info(code):
    m = {0:("Słonecznie","Słonecznie"),1:("Przeważnie słonecznie","Przew. słon."),2:("Częściowe zachmurzenie","Małe zachm."),3:("Pochmurno","Pochmurno"),45:("Mgła","Mgła"),48:("Mgła osadzająca szadź","Mgła"),51:("Lekka mżawka","Mżawka"),53:("Umiarkowana mżawka","Mżawka"),55:("Gęsta mżawka","Mżawka"),61:("Słaby deszcz","Słaby deszcz"),63:("Umiarkowany deszcz","Deszcz"),65:("Silny deszcz / ulewa","Ulewa"),68:("Deszcz ze śniegiem","Deszcz/śnieg"),71:("Słaby śnieg","Słaby śnieg"),73:("Opady śniegu","Śnieg"),75:("Silna śnieżyca","Śnieżyca"),80:("Przelotny deszcz","Przel. deszcz"),82:("Gwałtowna ulewa","Ulewa"),85:("Przelotny śnieg","Przel. śnieg"),95:("Burza","Burza"),96:("Burza z gradem","Burza/grad"),99:("Burza z silnym gradem","Burza/grad")}
    m.update({56:("Marznąca mżawka","Marz. mżawka"),57:("Silna marznąca mżawka","Marz. mżawka"),66:("Marznący deszcz","Marz. deszcz"),67:("Silny marznący deszcz","Marz. deszcz"),77:("Ziarna śnieżne","Ziarna śn."),81:("Przelotny deszcz","Przel. deszcz"),86:("Silny przelotny śnieg","Przel. śnieg")})
    return m.get(code, ("Brak danych", "—"))

def weather_svg(code, temp_c=15, size=60):
    if code is None or code not in (0,1,2,3,45,48,51,53,55,56,57,61,63,65,66,67,68,71,73,75,77,80,81,82,85,86,95,96,99):
        return f'<svg width="{size}" height="{size}" viewBox="0 0 64 64"><text x="32" y="36" text-anchor="middle">—</text></svg>'
    sun_c = "#F7F7F7" if (code == 0 and temp_c is not None and temp_c >= 18) else ("#D4D4D4" if code == 0 else "#BDBDBD")
    c_l, c_d = ("#7A7A7A","#525252") if code in (55,65,67,75,82,86,95,96,99) else (("#A8A8A8","#828282") if code in (53,63,68,73,81) else (("#C8C8C8","#A6A6A6") if code in (51,61,71,80,85) else ("#ECECEC","#CECECE")))
    sun = f'<circle cx="32" cy="32" r="13" fill="{sun_c}" stroke="#111" stroke-width="2.5"/><g stroke="#111" stroke-width="2.5" stroke-linecap="round"><line x1="32" y1="7" x2="32" y2="14"/><line x1="32" y1="50" x2="32" y2="57"/><line x1="7" y1="32" x2="14" y2="32"/><line x1="50" y1="32" x2="57" y2="32"/><line x1="14" y1="14" x2="19" y2="19"/><line x1="45" y1="45" x2="50" y2="50"/><line x1="50" y1="14" x2="45" y2="19"/><line x1="19" y1="45" x2="14" y2="50"/></g>'
    psun = f'<circle cx="43" cy="21" r="10" fill="{sun_c}" stroke="#111" stroke-width="2.2"/><g stroke="#111" stroke-width="2.2" stroke-linecap="round"><line x1="43" y1="4" x2="43" y2="8"/><line x1="56" y1="21" x2="60" y2="21"/><line x1="52" y1="11" x2="55" y2="8"/><line x1="33" y1="11" x2="30" y2="8"/></g>'
    cloud = f'<path d="M17 44 H47 A10 10 0 0 0 46 24.5 A14 14 0 0 0 19.5 21.5 A11 11 0 0 0 17 44 Z" fill="{c_l}" stroke="#111" stroke-width="2.5" stroke-linejoin="round"/><path d="M18 42.5 H46.5 A8.5 8.5 0 0 0 46 26.5 C43 33 34 36 18 37 Z" fill="{c_d}" opacity="0.65"/>'
    fx = ""
    if code in (45, 48):
        fx = '<g stroke="#111" stroke-width="2.3" stroke-linecap="round"><line x1="12" y1="49" x2="52" y2="49"/><line x1="16" y1="54" x2="48" y2="54"/></g>'
    elif code in (51,53,55,56,57,61,63,65,66,67,80,81,82):
        drops = (22,32,42) if code in (51,61,80) else ((19,27,35,43) if code in (53,63,81) else (16,22,28,34,40,46))
        fx = '<g stroke="#111" stroke-width="2.2" stroke-linecap="round">' + "".join(f'<line x1="{x}" y1="47" x2="{x-3}" y2="56"/>' for x in drops) + '</g>'
    elif code in (71,73,75,77,85,86):
        flakes = (22,32,42) if code in (71,85) else (17,25,33,41,49)
        fx = '<g stroke="#111" stroke-width="1.8" stroke-linecap="round">' + "".join(f'<line x1="{x-3}" y1="52" x2="{x+3}" y2="52"/><line x1="{x}" y1="49" x2="{x}" y2="55"/>' for x in flakes) + '</g>'
    elif code == 68:
        fx = '<g stroke="#111" stroke-width="2.1" stroke-linecap="round"><line x1="21" y1="47" x2="18" y2="56"/><line x1="39" y1="47" x2="36" y2="56"/><line x1="27" y1="52" x2="33" y2="52"/><line x1="30" y1="49" x2="30" y2="55"/></g>'
    elif code in (95,96,99):
        hail = '<circle cx="20" cy="54" r="2.2" fill="#FFF" stroke="#111" stroke-width="1.3"/><circle cx="44" cy="54" r="2.2" fill="#FFF" stroke="#111" stroke-width="1.3"/>' if code in (96,99) else ""
        fx = f'<polygon points="33,42 25,53 31,53 28,62 40,49 34,49" fill="#F2F2F2" stroke="#111" stroke-width="1.8"/>{hail}'
    body = sun if code == 0 else ((psun + cloud) if code in (1, 2) else (cloud + fx))
    return f'<svg width="{size}" height="{size}" viewBox="0 0 64 64">{body}</svg>'

def realistic_moon_img(illum, waxing, size=82):
    if illum is None: return '<span>Brak danych Księżyca</span>'
    from pathlib import Path
    from PIL import ImageOps
    root = Path(__file__).resolve().parent
    source = root / '.github' / 'moon.png'
    if not source.exists():
        source = root / 'moon.png'
    S = size * 4
    c = (S - 1) / 2
    r = c - 4
    rim = 4 * 4
    # Crop inside the existing black outline of the supplied 134x132 image.
    if not source.exists():
        return '<span>Brak obrazu Księżyca</span>'
    texture = Image.open(source).convert('L').crop((15, 12, 126, 123))
    texture = ImageOps.autocontrast(texture, cutoff=1).resize((S, S), Image.Resampling.LANCZOS)
    im = Image.new('RGBA', (S, S))
    px = im.load()
    f = max(0, min(1, illum / 100))
    sz = 2*f - 1
    sx = math.sqrt(max(0, 1-sz*sz)) * (1 if waxing else -1)
    for y in range(S):
        for x in range(S):
            dx, dy = (x-c)/r, (y-c)/r
            q = dx*dx + dy*dy
            if q > 1:
                continue
            if math.sqrt(q) > 1-rim/r:
                v = 12
            else:
                z = math.sqrt(max(0, 1-q))
                light = dx*sx + z*sz
                t = texture.getpixel((x,y))
                v = round(14 + (t*0.82+35-14)*max(0, min(1, light*8))**0.45)
            px[x,y] = (v,v,v,255)
    im = im.resize((size,size), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format='PNG')
    b64 = base64.b64encode(buf.getvalue()).decode('ascii')
    return f'<img src="data:image/png;base64,{b64}" width="{size}" height="{size}" style="flex-shrink:0">'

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
    return f'<svg width="36" height="36" viewBox="0 0 24 24">{glyphs.get(name, glyphs["Strzelec"])}</svg>'

def ui_icon(name):
    d = {
        "drop": '<path d="M12 2.5 C12 2.5 5 10.5 5 15.5 A7 7 0 0 0 19 15.5 C19 10.5 12 2.5 12 2.5 Z" fill="#222" stroke="#111" stroke-width="1.5"/>',
        "wind": '<path d="M3 8 H16 A3 3 0 1 0 13 5 M2 13 H19 A3 3 0 1 1 16 16 M5 18 H13" stroke="#111" stroke-width="2.2" fill="none" stroke-linecap="round"/>',
"leaf": '<g fill="none" stroke="#111" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20 Q2 5 21 3 Q22 20 4 20 M4 20 L16 8"/></g>',
"bio_good": '<g fill="none" stroke="#111" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="M8 8 H8.2 M16 8 H16.2 M7 14 Q12 20 17 14"/></g>',
"bio_ok": '<g fill="none" stroke="#111" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="M8 8 H8.2 M16 8 H16.2 M7 16 H17"/></g>',
"bio_bad": '<g fill="none" stroke="#111" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="M8 8 H8.2 M16 8 H16.2 M7 18 Q12 12 17 18"/></g>',
"sun_rise": '<g fill="none" stroke="#111" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M2 19 H22 M5 16 A7 7 0 0 1 19 16 M12 10 V2 M8 6 L12 2 L16 6"/></g>',
"sun_set": '<g fill="none" stroke="#111" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M2 19 H22 M5 16 A7 7 0 0 1 19 16 M12 2 V10 M8 6 L12 10 L16 6"/></g>',
"clock": '<g fill="none" stroke="#111" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 6 V12 L16 15"/></g>',
"salon": '<g fill="none" stroke="#111" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="5" width="16" height="10" rx="3"/><path d="M4 10 H2 V19 H22 V10 H20 M5 19 V22 M19 19 V22"/></g>',
"bed": '<g fill="none" stroke="#111" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M2 5 V21 M22 21 V12 Q22 10 20 10 H2 M2 18 H22"/><rect x="4" y="7" width="6" height="5" rx="1"/></g>',
"bear": '<g fill="none" stroke="#111" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="5" cy="5" r="3"/><circle cx="19" cy="5" r="3"/><circle cx="12" cy="13" r="9"/><path d="M8 11 H8.2 M16 11 H16.2 M10 16 Q12 19 14 16"/></g>',
"tram": '<g fill="none" stroke="#111" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="5" width="14" height="14" rx="3"/><path d="M8 2 H16 M12 2 V5 M5 12 H19 M8 19 L5 22 M16 19 L19 22 M8 16 H9 M15 16 H16"/></g>',
"bus": '<g fill="none" stroke="#111" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="17" rx="3"/><path d="M3 12 H21 M7 16 H9 M15 16 H17 M6 20 V22 M18 20 V22"/></g>',
}
    sz = "36" if name in ("salon", "bed", "bear") else ("26" if name in ("sun_rise", "sun_set", "clock") else "17")
    return f'<svg width="{sz}" height="{sz}" viewBox="0 0 24 24" style="vertical-align:-3px">{d.get(name, "")}</svg>'

def fmt(v, unit="", digits=0):
    return "—" if v is None else f"{v:.{digits}f}{unit}"

def build_html():
    now = datetime.datetime.now(ZoneInfo(TIMEZONE))
    w = fetch_weather(now)
    off = w.get("_offset", now.hour)
    curr = w.get("current", {})
    hourly = w.get("hourly", {})
    daily = w.get("daily", {})

    t_now = curr.get("temperature_2m")
    feels = curr.get("apparent_temperature")
    hum = curr.get("relative_humidity_2m")
    wind = curr.get("wind_speed_10m")
    press = curr.get("pressure_msl")
    wmo = curr.get("weather_code")
    desc_pl, _ = wmo_info(wmo)
    p_prev = w.get("pressure_previous")
    p_arr = "—" if None in (press,p_prev) else "↗" if press > p_prev + 1 else "↘" if press < p_prev - 1 else "→"

    aq_lbl, pm25, pollen, biomet = fetch_air_pollen_biomet(press, p_prev, wind, wmo)
    bio_txt, _ = biomet
    bio_ico = "" if bio_txt == "Brak danych" else ui_icon("bio_good" if bio_txt == "Korzystny" else ("bio_ok" if bio_txt == "Obojętny" else "bio_bad"))
    illum, waxing, m_phase, z_title, retro_l, m_sign = get_astro_and_zodiac(now)
    astro_evs = get_aurora_and_events(now)

    amounts = [nth(hourly.get("precipitation",()),off+i+1) for i in range(5)]
    probs = [nth(hourly.get("precipitation_probability",()),off+i+1) for i in range(5)]
    p_sum = sum(amounts) if all(v is not None for v in amounts) else None
    p_prob = max(probs) if all(v is not None for v in probs) else None
    p_type = desc_pl if wmo is not None and wmo >= 51 else "Brak opadów" if wmo is not None else "Brak danych"
    def clock(v):
        return datetime.datetime.fromisoformat(v).strftime("%H:%M") if v else "—"
    sr = clock(nth(daily.get("sunrise", ()), 0))
    ss = clock(nth(daily.get("sunset", ()), 0))
    try:
        dur = datetime.datetime.strptime(ss, "%H:%M") - datetime.datetime.strptime(sr, "%H:%M")
        dur_txt = f"{dur.seconds//3600} godz. {(dur.seconds%3600)//60} min."
    except Exception:
        dur_txt = "—"
    h_temps = [nth(hourly.get("temperature_2m", ()), off+i+1) for i in range(5)]
    h_codes = [nth(hourly.get("weather_code", ()), off+i+1) for i in range(5)]
    h_prec = [nth(hourly.get("precipitation", ()), off+i+1) for i in range(5)]
    h_lbls = [clock(nth(hourly.get("time", ()), off+i+1)) for i in range(5)]
    valid = [v for v in h_temps if v is not None]
    tmin_h, tmax_h = (min(valid),max(valid)) if valid else (0,0)
    span_h = max(1,tmax_h-tmin_h)
    xs = [int(28 + i * 55.75) for i in range(5)]
    ys = [44 - int(((ht - tmin_h) / span_h) * 20) if ht is not None else 44 for ht in h_temps]

    bars_html = ""
    for i in range(5):
        if h_prec[i] is not None and h_prec[i] > 0:
            bh = min(38, max(6, int(h_prec[i] * 12)))
            hc = h_codes[i]
            cls = "bar-snow" if hc in (71,73,75,77,85,86) else ("bar-sleet" if hc == 68 else "bar-rain" if hc in (51,53,55,56,57,61,63,65,66,67,80,81,82) else "bar-unknown")
            bars_html += f'<div class="pbar {cls}" style="left:{xs[i]-1}px;height:{bh}px"></div>'

    x_first, x_last = nth(xs, 0, 28), nth(xs, -1, 251)
    pts_str = " ".join(f"{xs[i]},{ys[i]}" for i in range(5)) if len(valid)==5 else ""
    poly_str = f"{x_first},62 {pts_str} {x_last},62" if pts_str else ""
    dots_svg = "".join(f'<circle cx="{xs[i]}" cy="{ys[i]}" r="3.5" fill="#111"/><text x="{xs[i]}" y="{ys[i]-8}" text-anchor="middle" font-size="11" font-weight="bold">{fmt(h_temps[i], "°C")}</text>' for i in range(5) if h_temps[i] is not None)
    h_cols = "".join(f'<div class="hcol"><b>{h_lbls[i]}{"*" if h_prec[i] is None else ""}</b>{weather_svg(h_codes[i], h_temps[i], 34)}</div>' for i in range(5))

    dni_s = ("PON", "WTO", "ŚRO", "CZW", "PIĄ", "SOB", "NIE")
    days_html = ""
    for d in range(7):
        dt_d = now + datetime.timedelta(days=d)
        wd = dt_d.weekday()
        d_cls = "dcol sat" if wd == 5 else ("dcol sun" if wd == 6 else "dcol")
        dc = nth(daily.get("weather_code", ()), d)
        tmax = nth(daily.get("temperature_2m_max", ()), d)
        tmin = nth(daily.get("temperature_2m_min", ()), d)
        d_psum = nth(daily.get("precipitation_sum", ()), d)
        d_bar = '<div class="dbar-wrap"></div>'
        if d_psum is None: d_bar = '<div class="dbar-wrap">—</div>'
        elif d_psum > 0:
            dbh = min(22, max(6, int(d_psum * 4)))
            db_cls = "bar-snow" if dc in (71,73,75,85,86) else ("bar-sleet" if dc == 68 else "bar-rain")
            d_bar = f'<div class="dbar-wrap"><div class="dbar {db_cls}" style="height:{dbh}px"></div></div>'
        _, short_d = wmo_info(dc)
        days_html += f'<div class="{d_cls}"><div class="dname">{dni_s[wd]}</div><div class="dtemp"><b>{fmt(tmax,"°")}</b><span>/{fmt(tmin,"°")}</span></div>{weather_svg(dc, tmax, 40)}{d_bar}<div class="ddesc">{fmt(d_psum," mm",1)}</div><div class="ddesc">{short_d}</div></div>'

    allergy_html = ""
    if pollen:
        p_name, p_kind, p_pct = pollen
        p_svg = '<svg width="14" height="14" viewBox="0 0 24 24" style="vertical-align:-2px"><path d="M5 21 C5 12 3 7 2 4 M11 21 C11 10 11 5 12 2 M17 21 C17 11 19 6 21 3" stroke="#111" stroke-width="2.4" fill="none"/></svg>' if p_kind == "grass" else '<svg width="14" height="14" viewBox="0 0 24 24" style="vertical-align:-2px"><circle cx="12" cy="12" r="4" fill="#444"/><circle cx="12" cy="5" r="3" fill="#BBB" stroke="#111"/><circle cx="12" cy="19" r="3" fill="#BBB" stroke="#111"/><circle cx="5" cy="12" r="3" fill="#BBB" stroke="#111"/><circle cx="19" cy="12" r="3" fill="#BBB" stroke="#111"/></svg>'
        allergy_html = f' &bull; Pyłki: {p_svg} <b>{p_name} {fmt(p_pct)} ziaren/m³</b>'

    astro_cls = "astro-txt" if astro_evs else "astro-txt centered"
    astro_sub = f'<div class="aev">✨ <b>{nth(astro_evs[0], 0)}</b>: {nth(astro_evs[0], 1)}</div>' if astro_evs else ""
    z_parts = z_title.split(" ", 1)
    z_name_txt = nth(z_parts, 1, "Strzelec")
    retro_html = f'<div class="zretro">{", ".join(retro_l)}</div>' if retro_l else ""

    mzk_day, trams, sn_l, ko_l = get_mzk_live(now)
    sn_l = sorted(sn_l, key=lambda x: nth(x, 1, ""))
    ko_l = sorted(ko_l, key=lambda x: nth(x, 1, ""))
    tram_txt = " &bull; ".join(trams) if trams else "Brak kursów nocnych"
    sn_txt = " ".join(f'<span class="badge">L{ln}</span> <b>{tm}</b>→{dr[:5]}' for ln, tm, dr in sn_l) or "Brak kursów"
    ko_txt = " ".join(f'<span class="badge">L{ln}</span> <b>{tm}</b>→{dr[:5]}' for ln, tm, dr in ko_l) or "Brak kursów"

    s_t, s_h = nth(DEFAULT_SALON, 0), nth(DEFAULT_SALON, 1)
    sy_t, sy_h = nth(DEFAULT_SYPIALNIA, 0), nth(DEFAULT_SYPIALNIA, 1)
    dz_t, dz_h = nth(DEFAULT_DZIECKO, 0), nth(DEFAULT_DZIECKO, 1)

    dni_f = ("Poniedziałek", "Wtorek", "Środa", "Czwartek", "Piątek", "Sobota", "Niedziela")
    mies = ("", "stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca", "sierpnia", "września", "października", "listopada", "grudnia")
    im = IMIENINY_SAMPLE.get((now.month, now.day), "")
    sp = SPECIAL_DAYS.get((now.month, now.day), "")
    top_txt = f"• {dni_f[now.weekday()]}, {now.day} {mies[now.month]} {now.year} • Akt. {now.strftime('%H:%M')}" + (f" • Im. {im}" if im else "") + (f" • {sp}" if sp else "")
    try:
        bat_pct = int(os.getenv("KINDLE_BAT", ""))
        if not 0 <= bat_pct <= 100: raise ValueError()
    except ValueError: bat_pct = None

    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><link rel="stylesheet" href="style.css"></head><body>
    <div class="top">
      <div class="top-l"><b>{CITY_NAME}</b> {top_txt}</div>
      <div class="bat-wrap"><div class="bat-body"><div class="bat-fill" style="width:{bat_pct or 0}%"></div><span class="bat-txt">{fmt(bat_pct,"%")}</span></div><div class="bat-tip"></div></div>
    </div>
    <div class="main">
      <div class="left-col">
        <div class="curr-row"><div class="temp-big">{fmt(t_now,"°C")}</div>{weather_svg(wmo, t_now, 152)}</div>
        <div class="desc-big">{desc_pl} · {w.get("temperature_source","—")} / {w.get("source","—")}</div>
        <div class="det">
          <div>{ui_icon('drop')} Opady: <b>{p_type}</b> &bull; 5h max: <b>{fmt(p_prob,"%")}</b> &bull; Suma 5h: <b>{fmt(p_sum," mm",1)}</b></div>
          <div>{ui_icon('wind')} Odczuwalna: <b>{fmt(feels,"°C")}</b> &bull; Wiatr: <b>{fmt(wind," km/h")}</b> &bull; MSL: <b>{fmt(press," hPa")} {p_arr}</b></div>
          <div>{ui_icon('leaf')} Powietrze: <b>{aq_lbl} ({fmt(pm25," µg/m³")})</b> &bull; Wilg.: <b>{fmt(hum,"%")}</b> &bull; Biomet (szac.): {bio_ico} <b>{bio_txt}</b>{allergy_html}</div>
        </div>
        <div class="sun-bar">
          <div class="sitem">{ui_icon('sun_rise')}<div>Wschód<b>{sr}</b></div></div>
          <div class="sitem">{ui_icon('sun_set')}<div>Zachód<b>{ss}</b></div></div>
          <div class="sitem">{ui_icon('clock')}<div>Dzień trwa:<b>{dur_txt}</b></div></div>
        </div>
        <div class="days">{days_html}</div>
      </div>
      <div class="right-col">
        <div class="hbox"><div class="hgrid"><div></div><div></div><div></div><div></div><div></div></div>{bars_html}<svg width="279" height="68" style="position:relative;z-index:2"><defs><linearGradient id="gT" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#888" stop-opacity="0.72"/><stop offset="100%" stop-color="#E4E4E4" stop-opacity="0.1"/></linearGradient></defs><polygon points="{poly_str}" fill="url(#gT)"/><polyline points="{pts_str}" fill="none" stroke="#111" stroke-width="2.5"/>{dots_svg}</svg><div class="hcols">{h_cols}</div></div>
        <div class="astro">{realistic_moon_img(illum, waxing, 82)}<div class="{astro_cls}"><b style="font-size:13.5px">{m_phase}</b>{astro_sub}</div></div>
        <div class="rooms">
          <div class="rcell">{ui_icon('salon')}<div class="rtitle">Salon</div><b>{s_t} / {s_h}</b></div>
          <div class="rcell">{ui_icon('bed')}<div class="rtitle">Sypialnia</div><b>{sy_t} / {sy_h}</b></div>
          <div class="rcell">{ui_icon('bear')}<div class="rtitle">Pokój dziecka</div><b>{dz_t} / {dz_h}</b></div>
          <div class="rcell zcell">{zodiac_svg(z_name_txt)}<div class="zname">{z_name_txt}</div><div class="zdiv"></div>{retro_html}<div class="zmoon">{m_sign}</div></div>
        </div>
      </div>
    </div>
    <div class="mzk">
      <div class="mzk-c1">{ui_icon('tram')} <b>Chełmińska (L2 → Tarpno) [{mzk_day}, arch.]:</b><br><b>{tram_txt}</b></div>
      <div class="mzk-c2">{ui_icon('bus')} <b>Śniadeckich:</b><br>{sn_txt}</div>
      <div class="mzk-c3">{ui_icon('bus')} <b>Korczaka - Wysp.:</b><br>{ko_txt}</div>
    </div></body></html>"""
    with open("dashboard.html", "w", encoding="utf-8") as f:
        f.write(html)

if __name__ == "__main__":
    build_html()
    cmd = ["chromium-browser", "--headless", "--no-sandbox", "--disable-gpu", "--window-size=800,600", "--screenshot=raw.png", f"file://{os.path.abspath('dashboard.html')}"]
    try:
        subprocess.run(cmd, check=True, timeout=60)
    except Exception:
        cmd = [__import__("shutil").which("chromium") or __import__("shutil").which("google-chrome") or "chromium", "--headless", "--no-sandbox", "--disable-gpu", "--window-size=800,600", "--screenshot=raw.png", f"file://{os.path.abspath('dashboard.html')}"]
        subprocess.run(cmd, check=True, timeout=60)
    Image.open("raw.png").convert("L").point([round(i/17)*17 for i in range(256)]).save("weather.png")
    print("Gotowe!")