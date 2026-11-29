import os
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

def comic_moon_svg(illum, waxing, size=74):
    f = illum / 100.0
    rx = abs(1.0 - 2.0 * f) * 43
    s1 = 1 if waxing else 0
    s2 = 1 if (waxing and f >= 0.5) or (not waxing and f < 0.5) else 0
    lit = '<circle cx="50" cy="50" r="43" fill="#EAEAEA"/>' if illum >= 98 else (f'<path d="M50,7 A43,43 0 0,{s1} 50,93 A{rx:.1f},43 0 0,{s2} 50,7 Z" fill="#EAEAEA"/>' if illum > 2 else "")
    craters = """
      <g stroke="#111" stroke-width="1.8" fill="#C4C4C4">
        <circle cx="34" cy="32" r="7.5"/><path d="M29,34 A6,6 0 0,1 38,27" fill="none" stroke="#666" stroke-width="1.5"/>
        <circle cx="62" cy="30" r="6"/><path d="M58,32 A5,5 0 0,1 65,26" fill="none" stroke="#666" stroke-width="1.4"/>
        <circle cx="66" cy="54" r="8.5"/><path d="M60,56 A7,7 0 0,1 71,48" fill="none" stroke="#666" stroke-width="1.6"/>
        <circle cx="42" cy="63" r="6.5"/><path d="M38,65 A5,5 0 0,1 46,59" fill="none" stroke="#666" stroke-width="1.5"/>
        <circle cx="49" cy="44" r="4"/><circle cx="28" cy="53" r="3.8"/><circle cx="51" cy="78" r="4.2"/><circle cx="47" cy="20" r="3.2"/>
      </g>
    """
    return f'<svg width="{size}" height="{size}" viewBox="0 0 100 100"><circle cx="50" cy="50" r="43" fill="#4A4A4A"/>{lit}<g opacity="0.72">{craters}</g><circle cx="50" cy="50" r="43" fill="none" stroke="#111" stroke-width="3.5"/></svg>'

def ui_icon(name):
    icons = {
        "drop": '<svg width="14" height="14" viewBox="0 0 24 24" style="vertical-align:-2px"><path d="M12 2.5 C12 2.5 5 10.5 5 15.5 A7 7 0 0 0 19 15.5 C19 10.5 12 2.5 12 2.5 Z" fill="#222" stroke="#111" stroke-width="1.5"/></svg>',
        "wind": '<svg width="15" height="14" viewBox="0 0 24 24" style="vertical-align:-2px"><path d="M3 8 H16 A3 3 0 1 0 13 5 M2 13 H19 A3 3 0 1 1 16 16 M5 18 H13" stroke="#111" stroke-width="2.2" fill="none" stroke-linecap="round"/></svg>',
        "leaf": '<svg width="14" height="14" viewBox="0 0 24 24" style="vertical-align:-2px"><path d="M19 4 C10 4 5 10 5 19 C14 19 20 14 20 5 Z" fill="#CCC" stroke="#111" stroke-width="2"/><path d="M4 20 L15 9" stroke="#111" stroke-width="2" stroke-linecap="round"/></svg>',
        "bio_good": '<svg width="15" height="15" viewBox="0 0 24 24" style="vertical-align:-3px"><circle cx="12" cy="12" r="9.5" fill="#FFF" stroke="#111" stroke-width="2"/><circle cx="9" cy="9.5" r="1.4" fill="#111"/><circle cx="15" cy="9.5" r="1.4" fill="#111"/><path d="M8 14 Q12 18 16 14" stroke="#111" stroke-width="2" fill="none" stroke-linecap="round"/></svg>',
        "bio_ok": '<svg width="15" height="15" viewBox="0 0 24 24" style="vertical-align:-3px"><circle cx="12" cy="12" r="9.5" fill="#E0E0E0" stroke="#111" stroke-width="2"/><circle cx="9" cy="9.5" r="1.4" fill="#111"/><circle cx="15" cy="9.5" r="1.4" fill="#111"/><line x1="8.5" y1="15" x2="15.5" y2="15" stroke="#111" stroke-width="2" stroke-linecap="round"/></svg>',
        "bio_bad": '<svg width="15" height="15" viewBox="0 0 24 24" style="vertical-align:-3px"><circle cx="12" cy="12" r="9.5" fill="#BBB" stroke="#111" stroke-width="2"/><circle cx="9" cy="9.5" r="1.4" fill="#111"/><circle cx="15" cy="9.5" r="1.4" fill="#111"/><path d="M8 16.5 Q12 13 16 16.5" stroke="#111" stroke-width="2" fill="none" stroke-linecap="round"/></svg>',
        "sun_up": '<svg width="24" height="22" viewBox="0 0 28 24"><path d="M6 17 A8 8 0 0 1 22 17 Z" fill="#111"/><line x1="2" y1="17" x2="26" y2="17" stroke="#111" stroke-width="2"/><line x1="6" y1="21" x2="22" y2="21" stroke="#111" stroke-width="2"/><path d="M14 2 V7 M6 6 L9 9 M22 6 L19 9" stroke="#111" stroke-width="2" stroke-linecap="round"/></svg>',
        "clock": '<svg width="22" height="22" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9.5" fill="#FFF" stroke="#111" stroke-width="2"/><path d="M12 6.5 V12 L16 14" stroke="#111" stroke-width="2" fill="none" stroke-linecap="round"/></svg>',
        "salon": '<svg width="22" height="18" viewBox="0 0 26 20"><rect x="4" y="3" width="18" height="9" rx="2" fill="#FFF" stroke="#111" stroke-width="2"/><rect x="1" y="8" width="4" height="8" rx="1" fill="#CCC" stroke="#111" stroke-width="1.8"/><rect x="21" y="8" width="4" height="8" rx="1" fill="#CCC" stroke="#111" stroke-width="1.8"/><rect x="5" y="11" width="16" height="5" fill="#E0E0E0" stroke="#111" stroke-width="1.8"/></svg>',
        "bed": '<svg width="22" height="18" viewBox="0 0 26 20"><path d="M2 3 V17 M24 8 V17 M2 11 H24 M2 14 H24" stroke="#111" stroke-width="2" stroke-linecap="round"/><rect x="4" y="7" width="7" height="4" rx="1" fill="#FFF" stroke="#111" stroke-width="1.5"/></svg>',
        "bear": '<svg width="20" height="20" viewBox="0 0 24 24"><circle cx="6" cy="6" r="3.5" fill="#CCC" stroke="#111" stroke-width="1.8"/><circle cx="18" cy="6" r="3.5" fill="#CCC" stroke="#111" stroke-width="1.8"/><circle cx="12" cy="13" r="8" fill="#EAEAEA" stroke="#111" stroke-width="2"/><circle cx="9.5" cy="11.5" r="1.2" fill="#111"/><circle cx="14.5" cy="11.5" r="1.2" fill="#111"/><ellipse cx="12" cy="15" rx="2.5" ry="1.8" fill="#111"/></svg>',
        "tram": '<svg width="16" height="16" viewBox="0 0 20 20" style="vertical-align:-3px"><path d="M7 3 L12 1 L9 4" stroke="#111" stroke-width="1.6" fill="none"/><rect x="3" y="4" width="14" height="12" rx="2" fill="#FFF" stroke="#111" stroke-width="1.8"/><rect x="5" y="6" width="10" height="4" fill="#CCC"/><circle cx="6.5" cy="17" r="1.5" fill="#111"/><circle cx="13.5" cy="17" r="1.5" fill="#111"/></svg>',
"bus": '',
}
return icons.get(name, "")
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

    # Wykres godzinowy (wszystkie 5 podpisów mieści się idealnie w 279 px)
    h_temps = [round(nth(hourly.get("temperature_2m", ()), off + i + 1, t_now)) for i in range(5)]
    h_codes = [nth(hourly.get("weather_code", ()), off + i + 1, 3) for i in range(5)]
    h_prec = [float(nth(hourly.get("precipitation", ()), off + i + 1, 0.0) or 0.0) for i in range(5)]
    h_lbls = [str(nth(hourly.get("time", ()), off + i + 1, "12:00"))[-5:] for i in range(5)]
    tmin_h, tmax_h = min(h_temps), max(h_temps)
    span_h = max(1, tmax_h - tmin_h)
    xs = [26 + i * 56 for i in range(5)]
    ys = [44 - int(((ht - tmin_h) / span_h) * 20) for ht in h_temps]

    bars_html = ""
    for i in range(5):
        if h_prec[i] > 0:
            bh = min(38, max(6, int(h_prec[i] * 12)))
            hc = h_codes[i]
            cls = "bar-snow" if hc in (71,73,75,85,86) else ("bar-sleet" if hc == 68 else "bar-rain")
            bars_html += f'<div class="pbar {cls}" style="left:{xs[i]-2}px;height:{bh}px"></div>'

    pts_str = " ".join(f"{xs[i]},{ys[i]}" for i in range(5))
    poly_str = f"{xs},62 {pts_str} {xs[-1]},62"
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

    astro_sub = f'<div class="aev">✨ <b>{astro_evs}</b>: {astro_evs}</div>' if astro_evs else ""
    z_parts = z_title.split(" ", 1)
    z_sym_big, z_name_txt = z_parts, nth(z_parts, 1, "")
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

    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
    *{{box-sizing:border-box;margin:0;padding:0;font-family:'DejaVu Sans',sans-serif}}
    body{{width:800px;height:600px;background:#F2F2F2;color:#111;overflow:hidden}}
    .top{{height:30px;background:#111;color:#FFF;display:flex;align-items:center;padding:0 10px;font-size:11.5px;justify-content:space-between}}
    .top-l{{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:725px}}
    .bat{{border:1.5px solid #FFF;padding:1px 5px;font-size:10px;font-weight:bold;background:#FFF;color:#000}}
    .main{{display:grid;grid-template-columns:485px 295px;gap:10px;padding:8px 10px 4px 10px}}
    .curr-row{{display:flex;align-items:center;justify-content:space-between;padding:0 14px}}
    .temp-big{{font-size:86px;font-weight:bold;line-height:1}}
    .desc-big{{font-size:19px;font-weight:bold;margin:2px 0 6px 14px}}
    .det{{font-size:11.8px;line-height:1.58;margin-left:10px}}
    .sun-bar{{display:grid;grid-template-columns:1fr 1fr 1.25fr;border-top:1px solid #555;border-bottom:1px solid #555;margin:6px 0;padding:5px 4px;font-size:11px}}
    .sitem{{display:flex;align-items:center;gap:6px}}.sitem b{{display:block;font-size:14.5px}}
    .days{{display:grid;grid-template-columns:repeat(7,1fr);gap:4px;margin-top:6px}}
    .dcol{{text-align:center;padding:7px 2px;border-radius:8px;border-right:1px solid #CCC}}
    .dcol.sat{{background:#D4D4D4;border:none}}.dcol.sun{{background:#DFDFDF;border:none}}
    .dname{{font-size:14px;font-weight:bold}}.dtemp{{font-size:14px;margin:4px 0}}.ddesc{{font-size:10px;margin-top:4px}}
    .hbox{{background:#E4E4E4;border-radius:12px;padding:8px;position:relative;height:152px}}
    .pbar{{position:absolute;bottom:64px;width:18px;z-index:1}}.bar-rain{{background:#555}}.bar-snow{{background:#FFF;border:1.5px solid #111}}.bar-sleet{{background:repeating-linear-gradient(45deg,#333,#333 3px,#FFF 3px,#FFF 6px);border:1px solid #111}}
    .hcols{{display:grid;grid-template-columns:repeat(5,1fr);text-align:center;font-size:11px;margin-top:2px}}
    .astro{{display:flex;align-items:center;gap:12px;padding:8px 6px;min-height:92px}}
    .aev{{font-size:11px;margin-top:4px;background:#E2E2E2;padding:3px 6px;border-radius:5px;border-left:3px solid #111}}
    .rooms{{display:grid;grid-template-columns:1fr 1fr;background:#E0E0E0;border-radius:12px;height:186px}}
    .rcell{{padding:9px 10px;border:0.5px solid #BDBDBD;display:flex;flex-direction:column;justify-content:center}}
    .rhead{{display:flex;align-items:center;gap:6px;font-size:12.5px}}.rcell b{{font-size:14.5px;margin-top:6px}}
    .zcell{{text-align:center;align-items:center;justify-content:space-between;padding:8px 6px}}
    .zsym{{font-size:24px;line-height:1}}.zname{{font-size:13px;font-weight:bold}}.zdiv{{width:80%;height:1px;background:#BBB}}
    .zretro{{font-size:10.5px;font-weight:bold;color:#111}}.zmoon{{font-size:11px;color:#333}}
    .mzk{{width:780px;margin:2px 10px;background:#D8D8D8;border:1px solid #BBB;border-radius:8px;height:42px;display:flex;align-items:center;padding:0 10px;font-size:11px}}
    .mzk-c1{{width:38%;border-right:1px solid #AAA;padding-right:8px}}.mzk-c2{{width:31%;border-right:1px solid #AAA;padding:0 8px}}.mzk-c3{{width:31%;padding-left:8px}}
    .badge{{border:1px solid #111;border-radius:3px;padding:0 3px;font-weight:bold;font-size:10px;background:#EAEAEA}}
    </style></head><body>
    <div class="top"><div class="top-l"><b>{CITY_NAME}</b> {top_txt}</div><div class="bat">{os.getenv('KINDLE_BAT','84')}%</div></div>
    <div class="main">
      <div>
        <div class="curr-row"><div class="temp-big">{t_now}°C</div>{weather_svg(wmo, t_now, 88)}</div>
        <div class="desc-big">{desc_pl}</div>
        <div class="det">
          <div>{ui_icon('drop')} Opady: <b>{p_type}</b> &bull; Prawdop.: <b>{p_prob}%</b> &bull; Ilość: <b>{p_sum} mm</b></div>
          <div>{ui_icon('wind')} Odczuwalna: <b>{feels}°C</b> &bull; Wiatr: <b>{wind} km/h</b> &bull; Ciśn.: <b>{press} hPa {p_arr}</b></div>
{ui_icon('leaf')} Powietrze: {aq_lbl} ({pm25} µg/m³) • Wilg.: {hum}% • Biomet: {bio_ico} {bio_txt}{allergy_html}


{ui_icon('sun_up')}Wschód{sr}
{ui_icon('sun_up')}Zachód{ss}
{ui_icon('clock')}Dzień trwa:{dur_txt}

{days_html}


{bars_html}{dots_svg}{h_cols}
{comic_moon_svg(illum, waxing, 74)}{m_phase}{astro_sub}

{ui_icon('salon')} Salon{DEFAULT_SALON} / {DEFAULT_SALON}
{ui_icon('bed')} Sypialnia{DEFAULT_SYPIALNIA} / {DEFAULT_SYPIALNIA}
{ui_icon('bear')} Pokój dziecka{DEFAULT_DZIECKO} / {DEFAULT_DZIECKO}
{z_sym_big}{z_name_txt}{retro_html}{m_sign}




{ui_icon('tram')} Chełmińska (L2 → Tarpno) [{mzk_day}]:
{tram_txt}
{ui_icon('bus')} Śniadeckich:
{sn_txt}
{ui_icon('bus')} Korczaka - Wysp.:
{ko_txt}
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
        cmd = "chromium"
        subprocess.run(cmd, check=True)
    Image.open("raw.png").convert("L").save("weather.png")
    print("Gotowe!")

if name == "main":
build_html()
cmd = ["chromium-browser", "--headless", "--no-sandbox", "--disable-gpu", "--window-size=800,600", "--screenshot=raw.png", f"file://{os.path.abspath('dashboard.html')}"]
try:
subprocess.run(cmd, check=True)
except Exception:
cmd = "chromium"
subprocess.run(cmd, check=True)
Image.open("raw.png").convert("L").save("weather.png")
print("Gotowe!")
