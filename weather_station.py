import os
import subprocess
import datetime
from zoneinfo import ZoneInfo
from PIL import Image
from data_providers import (
    CITY_NAME, TIMEZONE, DEFAULT_SALON, DEFAULT_SYPIALNIA, DEFAULT_DZIECKO,
    SPECIAL_DAYS, IMIENINY_SAMPLE, nth, fetch_weather, fetch_air_pollen_biomet, get_astro_and_zodiac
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

def moon_svg(illum, waxing, size=72):
    f = illum / 100.0
    rx = abs(1.0 - 2.0 * f) * 44
    s1 = 1 if waxing else 0
    s2 = 1 if (waxing and f >= 0.5) or (not waxing and f < 0.5) else 0
    lit = '<circle cx="50" cy="50" r="44" fill="url(#mG)"/>' if illum >= 98 else (f'<path d="M50,6 A44,44 0 0,{s1} 50,94 A{rx:.1f},44 0 0,{s2} 50,6 Z" fill="url(#mG)"/>' if illum > 2 else "")
    return f'<svg width="{size}" height="{size}" viewBox="0 0 100 100"><defs><radialGradient id="mG" cx="40%" cy="38%" r="60%"><stop offset="0%" stop-color="#F2F2F2"/><stop offset="65%" stop-color="#CCCCCC"/><stop offset="100%" stop-color="#8C8C8C"/></radialGradient></defs><circle cx="50" cy="50" r="44" fill="#3B3B3B" stroke="#111" stroke-width="3"/>{lit}<g opacity="0.32" fill="#555"><ellipse cx="36" cy="36" rx="14" ry="11"/><ellipse cx="58" cy="34" rx="11" ry="9"/><ellipse cx="63" cy="53" rx="10" ry="12"/><ellipse cx="42" cy="60" rx="13" ry="9"/><circle cx="48" cy="76" r="4"/></g><circle cx="50" cy="50" r="44" fill="none" stroke="#111" stroke-width="3"/></svg>'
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
    illum, waxing, m_phase, z_title, retro_l, m_sign = get_astro_and_zodiac(now)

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
    xs = [34 + i * 68 for i in range(5)]
    ys = [44 - int(((ht - tmin_h) / span_h) * 20) for ht in h_temps]

    bars_html = ""
    for i in range(5):
        if h_prec[i] > 0:
            bh = min(38, max(6, int(h_prec[i] * 12)))
            hc = h_codes[i]
            cls = "bar-snow" if hc in (71,73,75,85,86) else ("bar-sleet" if hc == 68 else "bar-rain")
            bars_html += f'<div class="pbar {cls}" style="left:{xs[i]-10}px;height:{bh}px"></div>'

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
        p_svg = '<svg width="13" height="13" viewBox="0 0 24 24"><path d="M5 21 C5 12 3 7 2 4 M11 21 C11 10 11 5 12 2 M17 21 C17 11 19 6 21 3" stroke="#111" stroke-width="2.4" fill="none"/></svg>' if p_kind == "grass" else '<svg width="13" height="13" viewBox="0 0 24 24"><circle cx="12" cy="12" r="4" fill="#444"/><circle cx="12" cy="5" r="3" fill="#BBB" stroke="#111"/><circle cx="12" cy="19" r="3" fill="#BBB" stroke="#111"/><circle cx="5" cy="12" r="3" fill="#BBB" stroke="#111"/><circle cx="19" cy="12" r="3" fill="#BBB" stroke="#111"/></svg>'
        allergy_html = f' &bull; Alergia: {p_svg} <b>{p_name} {p_pct}%</b>'

    dni_f = ("Poniedziałek", "Wtorek", "Środa", "Czwartek", "Piątek", "Sobota", "Niedziela")
    mies = ("", "stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca", "sierpnia", "września", "października", "listopada", "grudnia")
    im = IMIENINY_SAMPLE.get((now.month, now.day), "")
    sp = SPECIAL_DAYS.get((now.month, now.day), "")
    top_txt = f"• {dni_f[now.weekday()]}, {now.day} {mies[now.month]} {now.year} • Akt. {now.strftime('%H:%M')}" + (f" • Im. {im}" if im else "") + (f" • {sp}" if sp else "")
    retro_html = f'<div class="zsub">{", ".join(retro_l)}</div>' if retro_l else ""

    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
    *{{box-sizing:border-box;margin:0;padding:0;font-family:'DejaVu Sans',sans-serif}}
    body{{width:800px;height:600px;background:#F2F2F2;color:#111;overflow:hidden}}
    .top{{height:30px;background:#111;color:#FFF;display:flex;align-items:center;padding:0 10px;font-size:11.5px;justify-content:space-between}}
    .top-l{{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:725px}}
    .bat{{border:1.5px solid #FFF;padding:1px 5px;font-size:10px;font-weight:bold;background:#FFF;color:#000}}
    .main{{display:grid;grid-template-columns:485px 295px;gap:10px;padding:8px 10px}}
    .curr-row{{display:flex;align-items:center;justify-content:space-between;padding:0 12px}}
    .temp-big{{font-size:86px;font-weight:bold;line-height:1}}
    .desc-big{{font-size:19px;font-weight:bold;margin:2px 0 8px 14px}}
    .det{{font-size:12px;line-height:1.55;margin-left:10px}}
    .sun-bar{{display:grid;grid-template-columns:1fr 1fr 1.2fr;border-top:1px solid #555;border-bottom:1px solid #555;margin:7px 0;padding:5px 4px;font-size:11px}}
    .sun-bar div b{{display:block;font-size:15px}}
    .days{{display:grid;grid-template-columns:repeat(7,1fr);gap:4px;margin-top:6px}}
    .dcol{{text-align:center;padding:6px 2px;border-radius:8px;border-right:1px solid #CCC}}
    .dcol.sat{{background:linear-gradient(180deg,#555,#3A3A3A);color:#FFF;border:none}}
    .dcol.sun{{background:linear-gradient(180deg,#3A3A3A,#222);color:#FFF;border:none}}
    .dname{{font-size:14px;font-weight:bold}}.dtemp{{font-size:14px;margin:4px 0}}.ddesc{{font-size:10px;margin-top:4px}}
    .hbox{{background:#E4E4E4;border-radius:12px;padding:8px;position:relative;height:152px}}
    .pbar{{position:absolute;bottom:64px;width:20px;z-index:1}}.bar-rain{{background:#555}}.bar-snow{{background:#FFF;border:1.5px solid #111}}.bar-sleet{{background:repeating-linear-gradient(45deg,#333,#333 3px,#FFF 3px,#FFF 6px);border:1px solid #111}}
    .hcols{{display:grid;grid-template-columns:repeat(5,1fr);text-align:center;font-size:11px;margin-top:2px}}
    .astro{{display:flex;align-items:center;gap:12px;padding:10px 6px}}
    .rooms{{display:grid;grid-template-columns:1fr 1fr;background:#E0E0E0;border-radius:12px;height:186px}}
    .rcell{{padding:10px;border:0.5px solid #BDBDBD;display:flex;flex-direction:column;justify-content:center}}
    .rcell b{{font-size:14px;margin-top:4px}}.zcell{{text-align:center;align-items:center}}
    .ztitle{{font-size:16px;font-weight:bold}}.zsub{{font-size:11px;margin-top:3px}}
    .mzk{{margin:0 10px;background:#D8D8D8;border:1px solid #BBB;border-radius:8px;height:40px;display:grid;grid-template-columns:1.25fr 1fr 1fr;align-items:center;padding:0 8px;font-size:11px}}
    .mzk-col{{border-right:1px solid #AAA;padding-right:6px;margin-right:6px}}.mzk-col:last-child{{border:none}}
    </style></head><body>
    <div class="top"><div class="top-l"><b>{CITY_NAME}</b> {top_txt}</div><div class="bat">{os.getenv('KINDLE_BAT','84')}%</div></div>
    <div class="main">
      <div>
        <div class="curr-row"><div class="temp-big">{t_now}°C</div>{weather_svg(wmo, t_now, 88)}</div>
        <div class="desc-big">{desc_pl}</div>
        <div class="det">
          <div>💧 Opady: <b>{p_type}</b> &bull; Prawdop.: <b>{p_prob}%</b> &bull; Ilość: <b>{p_sum} mm</b></div>
          <div>🌬️ Odczuwalna: <b>{feels}°C</b> &bull; Wiatr: <b>{wind} km/h</b> &bull; Ciśn.: <b>{press} hPa {p_arr}</b></div>
          <div>🍃 Jakość pow.: <b>{aq_lbl} ({pm25} µg/m³)</b> &bull; Biomet: <b>{biomet[0]} {biomet[1]}</b>{allergy_html}</div>
        </div>
        <div class="sun-bar"><div>🌅 Wschód<b>{sr}</b></div><div>🌇 Zachód<b>{ss}</b></div><div>🕒 Dzień trwa:<b>{dur_txt}</b></div></div>
        <div class="days">{days_html}</div>
      </div>
      <div>
        <div class="hbox">{bars_html}<svg width="279" height="68" style="position:relative;z-index:2"><defs><linearGradient id="gT" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#999" stop-opacity="0.65"/><stop offset="100%" stop-color="#E4E4E4" stop-opacity="0.1"/></linearGradient></defs><polygon points="{poly_str}" fill="url(#gT)"/><polyline points="{pts_str}" fill="none" stroke="#111" stroke-width="2.5"/>{dots_svg}</svg><div class="hcols">{h_cols}</div></div>
        <div class="astro">{moon_svg(illum, waxing, 72)}<div><b style="font-size:13px">{m_phase}</b><div style="font-size:11px;color:#333">Wilgotność: {hum}%</div></div></div>
        <div class="rooms">
          <div class="rcell"><div>🛋️ Salon</div><b>{DEFAULT_SALON[0]} / {DEFAULT_SALON[1]}</b></div>
          <div class="rcell"><div>🛏️ Sypialnia</div><b>{DEFAULT_SYPIALNIA[0]} / {DEFAULT_SYPIALNIA[1]}</b></div>
          <div class="rcell"><div>🧸 Pokój dziecka</div><b>{DEFAULT_DZIECKO[0]} / {DEFAULT_DZIECKO[1]}</b></div>
          <div class="rcell zcell"><div class="ztitle">{z_title}</div>{retro_html}<div class="zsub">{m_sign}</div></div>
        </div>
      </div>
    </div>
    <div class="mzk">
🚊 Chełmińska (L2 → Tarpno):
06:05 • 06:25 • 06:45
🚌 Śniadeckich:
[L12] 06:15 • [L14] 06:40
🚌 Korczaka - Wysp.:
[L17] 06:20 • [L17] 06:50
"""
    with open("dashboard.html", "w", encoding="utf-8") as f:
        f.write(html)

if __name__ == "__main__":
    build_html()
    cmd = [
        "chromium-browser", "--headless", "--no-sandbox",
        "--disable-gpu", "--window-size=800,600",
        "--screenshot=raw.png", f"file://{os.path.abspath('dashboard.html')}"
    ]
    try:
        subprocess.run(cmd, check=True)
    except Exception:
        cmd[0] = "chromium"
        subprocess.run(cmd, check=True)
    Image.open("raw.png").convert("L").save("weather.png")
    print("Gotowe!")
