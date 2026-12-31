import os
import re
import html as html_lib
import io
import math
import base64
import subprocess
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
import datetime
from calendar_pl import names_for, occasions, public_holiday
from device_readings import device_readings
from imgw_warnings import fetch_warnings
from transit import departure_board
from warning_icons import warning_icon
from room_comfort import room_alerts
from zoneinfo import ZoneInfo
from PIL import Image, ImageDraw
from data_providers import (
    CITY_NAME, TIMEZONE, DEFAULT_SALON, DEFAULT_SYPIALNIA, DEFAULT_DZIECKO,
    SPECIAL_DAYS, IMIENINY_SAMPLE, nth, fetch_weather, fetch_air_pollen_biomet,
    get_astro_and_zodiac, get_aurora_and_events, moon_times, dew_point,
    RAIN_CODES, SNOW_CODES, HAIL_CODES, condition_counts
)

def event_kind(name):
    n=name.lower()
    for words,kind,label,priority in [
        (('zaćmienie',),'eclipse','Zaćmienie',100), (('tranzyt',),'orbit','Tranzyt',95),
        (('zorza',),'aurora','Zorza',90), (('kometa',),'comet','Kometa',85),
        (('zakrycie',),'eclipse','Zakrycie',80), (('obłoki','nlc'),'nlc','NLC',65),
        (('księżyc +','koniunkcja'),'orbit','Koniunkcja',55), (('opozycja',),'orbit','Opozycja',50),
        (('iss',),'iss','ISS',40)]:
        if any(w in n for w in words): return kind,label,priority
    return 'meteor','Meteory',70

def event_icon(kind):
    shapes = {
        'aurora': '<path d="M3 8 C10 2 12 17 19 10 S25 5 29 8 M3 13 C10 7 12 22 19 15 S25 10 29 13 M6 17 V23 M11 19 V27 M17 19 V25 M23 15 V22"/>',
        'comet': '<circle cx="23" cy="23" r="5"/><path d="M19 20 Q10 14 3 3 Q15 8 25 18 M18 24 L5 13"/>',
        'iss': '<g transform="rotate(-30 16 16)"><rect x="13" y="9" width="6" height="14" rx="2"/><rect x="3" y="7" width="7" height="18"/><rect x="22" y="7" width="7" height="18"/><path d="M3 13 H10 M3 19 H10 M22 13 H29 M22 19 H29 M10 16 H13 M19 16 H22"/></g>',
        'nlc': '<path d="M3 15 Q8 9 13 14 T23 13 T29 12 M3 20 Q8 14 13 19 T23 18 T29 17 M6 25 Q11 20 16 24 T26 23 M23 3 V7 M21 5 H25"/>',
        'orbit': '<circle cx="12" cy="19" r="7"/><circle cx="24" cy="8" r="4"/><path d="M4 28 L28 4" stroke-dasharray="1 4"/>',
        'eclipse': '<circle cx="16" cy="16" r="12"/><path d="M16 4 A12 12 0 0 0 16 28 A9 12 0 0 1 16 4 Z" fill="currentColor" stroke="none"/>',
        'meteor': '<path d="M4 4 L17 17 M15 4 L25 14 M4 15 L12 23"/><circle cx="20" cy="20" r="2.5"/><circle cx="27" cy="16" r="1.5"/><circle cx="14" cy="25" r="1.5"/>'}
    return '<svg viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+shapes[kind]+'</svg>'


def event_state(event, now):
    # Optional third tuple item: verified, timezone-aware maximum interval.
    if len(event) < 3 or not isinstance(event[2], dict) or now is None:
        return 'normal'
    if "shower_date" in event[2] and "peak_time" in event[2]:
        # UI emphasis only, not a physical duration of the shower.
        minutes = (event[2]["peak_time"] - now).total_seconds() / 60
        return "peak" if abs(minutes) <= 30 else "soon" if 30 < minutes <= 60 else "normal"
    start, end = event[2].get('peak_start'), event[2].get('peak_end')
    if not all(isinstance(t, datetime.datetime) and t.utcoffset() is not None for t in (start, end, now)) or end <= start:
        return 'normal'
    now, start, end = (t.astimezone(datetime.timezone.utc) for t in (now, start, end))
    if start <= now < end:
        return 'peak'
    if datetime.timedelta(0) < start-now <= datetime.timedelta(minutes=30):
        return 'soon'
    return 'normal'


def event_detail(event, now):
    detail = event[1]
    if len(event) < 3 or not isinstance(event[2], dict):
        return detail
    meta = event[2]
    end = meta.get('observation_end')
    if not all(isinstance(t, datetime.datetime) and t.utcoffset() is not None for t in (now, end)):
        return detail
    delta = end.astimezone(datetime.timezone.utc) - now.astimezone(datetime.timezone.utc)
    if delta.total_seconds() <= 0:
        return None
    def duration(delta):
        minutes = max(1, math.ceil(delta.total_seconds()/60))
        h, m = divmod(minutes, 60)
        return ' '.join(([f'{h}h'] if h else []) + ([f'{m}m'] if m else []))
    if 'observation_start' in meta and 'peak_start' not in meta:
        start = meta['observation_start']
        if now < start:
            return (detail + ' · ' if detail else '') + 'za ' + duration(start.astimezone(datetime.timezone.utc)-now.astimezone(datetime.timezone.utc))
        return (detail + ' · ' if detail else '') + 'poz. ' + duration(delta)
    remaining = 'Pozostało ' + duration(delta)
    state = event_state(event, now)
    if state == 'peak':
        return 'MAKSIMUM · Pozostało ' + duration(meta['peak_end'].astimezone(datetime.timezone.utc)-now.astimezone(datetime.timezone.utc))
    peak_end = meta.get('peak_end')
    peak_start = meta.get('peak_start')
    if all(isinstance(t, datetime.datetime) and t.utcoffset() is not None for t in (peak_start, peak_end)) and peak_end > peak_start:
        if now >= peak_end:
            return 'Po maksimum · Obserwacje do ' + end.astimezone(ZoneInfo(TIMEZONE)).strftime('%H:%M')
        if now < peak_start:
            return 'Max za ' + duration(peak_start.astimezone(datetime.timezone.utc)-now.astimezone(datetime.timezone.utc)) + ' · Koniec za ' + duration(delta)
    return detail + ' · ' + remaining


def primary_timing(event, now, detail):
    if len(event) < 3 or not isinstance(event[2], dict) or now is None:
        return "", detail
    meta = event[2]
    local = ZoneInfo(TIMEZONE)
    utc = datetime.timezone.utc
    def valid(t):
        return isinstance(t, datetime.datetime) and t.utcoffset() is not None
    def stamp(t):
        t = t.astimezone(local)
        return t.strftime("%H:%M" if t.date() == now.astimezone(local).date() else "%d.%m %H:%M")
    for key in ("peak_time", "closest_visible", "peak_start"):
        peak = meta.get(key)
        if not valid(peak):
            continue
        clock = stamp(peak)
        if key == "peak_start":
            return "od " + clock, detail.replace("Max za ", "Maksimum za ")
        caption = re.sub(r"\s*·\s*max\s+\d\d:\d\d", "", event[1], flags=re.I)
        seconds = (peak.astimezone(utc) - now.astimezone(utc)).total_seconds()
        label = "Zbliżenie" if key == "closest_visible" else "Maksimum"
        if seconds > 0:
            hours, minutes = divmod(math.ceil(seconds / 60), 60)
            wait = " ".join(([f"{hours}h"] if hours else []) + ([f"{minutes} min"] if minutes else []))
            summary = label + " za " + wait
        else:
            summary = "Po " + ("zbliżeniu" if key == "closest_visible" else "maksimum") if seconds <= -60 else label
            end = meta.get("observation_end")
            if valid(end):
                summary += " · do " + stamp(end)
        return clock, summary + (" · " + caption if caption else "")
    for key, prefix in (("observation_start", "od "), ("observation_end", "do ")):
        t = meta.get(key)
        if valid(t) and t.astimezone(utc) > now.astimezone(utc):
            return prefix + stamp(t), detail
    return "", detail


def secondary_event_time(event, now):
    if len(event) < 3 or not isinstance(event[2], dict):
        return ""
    meta = event[2]
    for key, prefix in (("peak_time", ""), ("closest_visible", ""), ("peak_start", ""),
                        ("observation_start", "od ")):
        value = meta.get(key)
        if not isinstance(value, datetime.datetime) or value.utcoffset() is None:
            continue
        if key == "observation_start" and now is not None and value <= now:
            end = meta.get("observation_end")
            if not isinstance(end, datetime.datetime) or end.utcoffset() is None:
                return ""
            value, prefix = end, "do "
        local_value = value.astimezone(ZoneInfo(TIMEZONE))
        return f'<span class="astro-clock">{prefix}<strong>{local_value:%H:%M}</strong></span>'
    return ""


def shower_lines(meta, now, state):
    tz = ZoneInfo(TIMEZONE)
    local = now.astimezone(tz)
    day = meta["shower_date"]
    date = "" if local.date() == day else day.strftime("%d.%m ")
    start = meta.get("peak_time", meta.get("peak_start"))
    end = meta.get("peak_end")
    def clock(value):
        return value.astimezone(tz).strftime("%H:%M")
    def wait(t):
        h, m = divmod(math.ceil((t-now).total_seconds()/60), 60)
        return " ".join(([f"{h}h"] if h else []) + ([f"{m} min"] if m else []))
    if start:
        when = date + (clock(start)+"–"+clock(end) if end else "≈"+clock(start))
        if state == "peak":
            status = "MAKSIMUM · Jeszcze "+wait(end) if end else "Blisko maksimum"
        elif now < start:
            status = "Maksimum za "+wait(start)
        else:
            status = "Po maksimum"
    else:
        when = ""
        status = "Maksimum dziś" if not date else ("Maksimum " if day > local.date() else "Po maksimum z ") + date.strip()
    begin, finish = meta["observation_start"], meta["observation_end"]
    window = "do "+clock(finish) if begin <= now else clock(begin)+"–"+clock(finish)
    if begin.astimezone(tz).date() > local.date():
        window = "jutro "+window
    return [s for s in (when, status, "Obserwacje "+window, meta["limits"]) if s]


def render_events(events, now=None):
    events = [e for e in events if event_detail(e, now) is not None]
    if not events: return ''
    ranked=sorted(events,key=lambda e:-event_kind(str(e[0]))[2]); name=ranked[0][0]; detail=event_detail(ranked[0], now)
    kind,_,_=event_kind(name)
    state=event_state(ranked[0], now)
    clock, detail = primary_timing(ranked[0], now, detail)
    title = html_lib.escape(name)
    if clock:
        title += ' <strong style="white-space:nowrap;letter-spacing:-.02em">' + clock + '</strong>'
    # Keep the countdown prominent for every primary event, including source captions.
    detail_html = re.sub(
        r"\b(?:pozostało|pozostały|pozostała|poz\.|koniec za)\s+\d+(?:\s*(?:godz\.|min\.?|[hm]))?(?:\s+\d+\s*(?:min\.?|m))?",
        r"<strong>\g<0></strong>", html_lib.escape(detail), flags=re.IGNORECASE,
    )
    # Give a start countdown its own line, ahead of any observing conditions.
    prefix, _, tail = detail.rpartition(" · ")
    countdown = re.fullmatch(r"za (?:(\d+)h ?)?(?:(\d+)m)?", tail)
    if countdown and any(countdown.groups()):
        hours, minutes = countdown.groups()
        if hours:
            duration = hours + " h" + (" " + minutes + " min" if minutes else "")
        else:
            m = int(minutes)
            unit = "minutę" if m == 1 else "minuty" if 2 <= m % 10 <= 4 and not 12 <= m % 100 <= 14 else "minut"
            duration = f"{m} {unit}"
        detail_html = f'<span class="sky-countdown">Za {duration}</span>' + html_lib.escape(prefix)
    if detail.startswith(("Maksimum za ", "Zbliżenie za ")):
        first, separator, rest = detail_html.partition(" · ")
        detail_html = '<span style="display:inline-block;white-space:nowrap">' + first + '</span>' + separator + rest
    if len(ranked[0]) > 2 and isinstance(ranked[0][2], dict) and "shower_date" in ranked[0][2]:
        title = html_lib.escape(name+" · "+ranked[0][1])
        lines = shower_lines(ranked[0][2], now, state)
        detail_html = "<br>".join(("<strong>"+html_lib.escape(line)+"</strong>") if i == 0 else html_lib.escape(line)
                                 for i, line in enumerate(lines))
    detail_html = re.sub(r"(?<!\d)\d{2}:\d{2}", r"<strong>\g<0></strong>", detail_html)
    out='<div class="astro-primary astro-'+state+'">'+event_icon(kind)+'<div><b>'+title+'</b><span>'+detail_html+'</span></div></div>'
    groups = {}
    for event in ranked[1:]:
        kind, label, _ = event_kind(event[0])
        groups.setdefault((kind, label), []).append(event)
    if groups:
        tiles = []
        for (kind, label), records in groups.items():
            caption = label + (f" ×{len(records)}" if len(records) > 1 else "")
            clock = next((value for event in records if (value := secondary_event_time(event, now))), "")
            tiles.append(f'<div>{event_icon(kind)}<span>{caption}</span>{clock}</div>')
        density = " astro-secondary-dense" if len(tiles) > 5 else ""
        out += f'<div class="astro-secondary{density}">' + "".join(tiles) + '</div>'
    return out

from weather_symbols import STORMS, storm_text


def wmo_info(code, context=None):
    context = context or {}
    if context.get('mist_visibility') is not None:
        return 'Możliwe zamglenie', 'Zamglenie (szac.)'
    text = storm_text(code, context.get('kind'))
    if text:
        return text
    if context.get('day') == 0 and code in (0, 1):
        return ('Bezchmurnie', 'Bezchmurnie') if code == 0 else ('Prawie bezchmurnie', 'Małe zachm.')
    m = {0:("Słonecznie","Słonecznie"),1:("Przeważnie słonecznie","Przew. słon."),2:("Częściowe zachmurzenie","Małe zachm."),3:("Pochmurno","Pochmurno"),45:("Mgła","Mgła"),48:("Mgła osadzająca szadź","Mgła"),51:("Lekka mżawka","Mżawka"),53:("Umiarkowana mżawka","Mżawka"),55:("Gęsta mżawka","Mżawka"),61:("Słaby deszcz","Słaby deszcz"),63:("Umiarkowany deszcz","Deszcz"),65:("Silny deszcz / ulewa","Ulewa"),68:("Deszcz ze śniegiem","Deszcz/śnieg"),71:("Słaby śnieg","Słaby śnieg"),73:("Opady śniegu","Śnieg"),75:("Silna śnieżyca","Śnieżyca"),80:("Przelotny deszcz","Przel. deszcz"),82:("Gwałtowna ulewa","Ulewa"),85:("Przelotny śnieg","Przel. śnieg"),95:("Burza","Burza"),97:("Silna burza","Silna burza"),96:("Burza z gradem","Burza/grad"),99:("Burza z silnym gradem","Burza/grad")}
    m.update({56:("Marznąca mżawka","Marz. mżawka"),57:("Silna marznąca mżawka","Marz. mżawka"),66:("Marznący deszcz","Marz. deszcz"),67:("Silny marznący deszcz","Marz. deszcz"),77:("Ziarna śnieżne","Ziarna śn."),81:("Przelotny deszcz","Przel. deszcz"),86:("Silny przelotny śnieg","Przel. śnieg")})
    return m.get(code, ("Brak danych", "—"))

# Each motif fits a centred 10 × 10 view box. Bars reuse the same shapes.
SNOWFLAKE = (
    '<path d="M0 -4.8V4.8 M-4.15 -2.4L4.15 2.4 M-4.15 2.4L4.15 -2.4 '
    'M-1.3 -3.7L0 -2.6L1.3 -3.7 M-1.3 3.7L0 2.6L1.3 3.7 '
    'M-3.85 -0.8L-2.3 -1.3L-2.55 -2.95 M3.85 0.8L2.3 1.3L2.55 2.95 '
    'M-3.85 0.8L-2.3 1.3L-2.55 2.95 M3.85 -0.8L2.3 -1.3L2.55 -2.95" '
    'fill="none" stroke="#111" stroke-width="1.25" stroke-linecap="round" stroke-linejoin="round"/>'
)
RAINDROP = '<path d="M0 -4.8C-1.1 -2.5 -3.2 -0.8 -3.2 1.35a3.2 3.2 0 0 0 6.4 0C3.2 -0.8 1.1 -2.5 0 -4.8Z" fill="#242424"/>'
HAILSTONE = (
    '<path d="M-1.8 -3.8L2.1 -3.5L4 0L1.8 3.8L-2.1 3.5L-4 0Z" '
    'fill="#fff" stroke="#111" stroke-width="1.2" stroke-linejoin="round"/>'
    '<path d="M-1.8 -3.8L-0.8 -0.25L4 0L1.8 3.8L-2.1 3.5L-0.8 -0.25Z" fill="#555"/>'
)
def place_precipitation(motif, x, y, scale):
    return f'<g transform="translate({x} {y}) scale({scale})">{motif}</g>'


def precipitation_bar(code, context=None):
    if code in (95, 97) and context:
        code = {'rain':61, 'snow':71, 'sleet':68}.get(context.get('kind'), code)
    if code in RAIN_CODES:
        style, label = "rain", "Deszcz"
    elif code in SNOW_CODES:
        style, label = "snow", "Śnieg"
    elif code == 68:
        style, label = "sleet", "Deszcz ze śniegiem"
    elif code in HAIL_CODES:
        style, label = "hail", "Grad"
    else:
        style, label = "unknown", "Nieokreślony rodzaj opadu"
    return f'<div class="precipitation-fill bar-{style}" role="img" aria-label="{label}"></div>'


def weather_svg(code, temp_c=15, size=60, context=None):
    context = context or {}
    if code is None or code not in (0,1,2,3,45,48,51,53,55,56,57,61,63,65,66,67,68,71,73,75,77,80,81,82,85,86,95,96,97,99):
        return f'<svg width="{size}" height="{size}" viewBox="0 0 64 64"><text x="32" y="36" text-anchor="middle">—</text></svg>'
    sun_c = '#555' if temp_c is not None and temp_c >= 30 else '#aaa' if temp_c is not None and temp_c >= 18 else '#fff'
    fill = ('#444' if code in (97,99) else '#777' if code in (55,57,65,67,75,82,86,95,96)
            else '#aaa' if code in (53,63,68,73,81) else '#ddd')
    rays = ''.join(f'<path d="M32 6v5" transform="rotate({angle} 32 32)"/>' for angle in range(0, 360, 45))
    sun = (f'<g fill="none" stroke="#181818" stroke-width="3.3" stroke-linecap="round">'
           f'<circle cx="32" cy="32" r="15" fill="{sun_c}"/>{rays}</g>')
    psun = f'<g transform="translate(22 0) scale(.67)">{sun}</g>'
    if context.get('day') == 0:
        sun = '<path d="M37 9a23 23 0 1 0 15 37A26 26 0 0 1 37 9Z" fill="#ddd" stroke="#111" stroke-width="2.7"/>'
        psun = f'<g transform="translate(22 0) scale(.67)">{sun}</g>'
    cloud = f'<path d="M16 40C3 40 3 23 16 22C20 7 41 7 45 21C60 19 63 40 48 40Z" fill="{fill}" stroke="#111" stroke-width="2.7"/>'
    fx = ""
    if code in (45, 48):
        cloud = '<path d="M11 22h42M7 32h42M13 42h30" fill="none" stroke="#111" stroke-width="3" stroke-linecap="round"/>'
        if code == 48:
            cloud += place_precipitation(SNOWFLAKE,52,43,1.65)
    elif code in RAIN_CODES:
        xs = (24,39) if code in (51,56,61,66,80) else (20,32,44) if code in (53,63,81) else (17,27,37,47)
        stroke = 'l-2 4' if code in (51,53,55,56,57) else 'l-4 9'
        fx = ''.join(f'<path d="M{x} 46{stroke}" stroke="#111" stroke-width="2.5" stroke-linecap="round"/>' for x in xs)
        if code in (56,57,66,67):
            fx += '<path d="M13 60h39m-9-3 3 3-3 2" fill="none" stroke="#111" stroke-width="2"/>'
    elif code == 77:
        fx = ''.join(f'<circle cx="{x}" cy="{y}" r="2" fill="#222"/>' for x,y in ((21,48),(31,54),(42,48)))
    elif code in SNOW_CODES:
        xs = (32,) if code in (71,85) else (23,41) if code == 73 else (16,32,48)
        fx = ''.join(place_precipitation(SNOWFLAKE,x,53,1.2) for x in xs)
    elif code == 68:
        fx = (place_precipitation(RAINDROP, 19, 53, 1.05)
              + place_precipitation(SNOWFLAKE, 32, 55, 1.16)
              + place_precipitation(RAINDROP, 45, 53, 1.05))
    elif code in STORMS:
        fx = '<path d="M31 34h10L32 46h9L23 62l6-15h-8Z" fill="#fff" stroke="#111" stroke-width="1.8" stroke-linejoin="round"/>'
        kind = context.get('kind')
        if code in HAIL_CODES:
            stones = [(48,50,1)] if code == 96 else [(15,49,1.18),(49,49,1.18),(45,58,.85)]
            fx += ''.join(place_precipitation(HAILSTONE,*stone) for stone in stones)
        elif kind in ('rain','snow','sleet'):
            fx += place_precipitation(SNOWFLAKE if kind == 'snow' else RAINDROP,15,51,1.18)
            fx += place_precipitation(RAINDROP if kind == 'rain' else SNOWFLAKE,49,51,1.18)
    breaks = code in (80,81,82,85,86) and context.get('breaks') and context.get('day') in (0,1)
    if code in (1, 2) or breaks:
        transform = 'translate(0 22) scale(.65)' if code == 1 else 'translate(0 12) scale(.84)'
        cloud = psun + f'<g transform="{transform}">{cloud}</g>'
    body = sun if code == 0 else cloud + fx
    visibility = context.get('mist_visibility')
    if visibility is not None:
        band_color = '#555' if visibility < 2000 else '#777' if visibility < 3500 else '#999'
        body = (f'<g fill="none" stroke="#181818" stroke-width="3.3" stroke-linecap="round">'
                f'<path d="M16 33a16 16 0 0 1 32 0" fill="{sun_c}"/>'
                '<path d="M32 8v4m-18 3 3 4m30-4-3 4M7 29l5 1m40 0 5-1"/>'
                f'<path stroke="{band_color}" d="M7 36h48M13 44h16m6 0h22M8 52h34"/></g>')
    if size == 192:
        body = re.sub(r'stroke-width="([0-9.]+)"', lambda m: f'stroke-width="{float(m[1])*0.82:.3f}"', body)
    return f'<svg width="{size}" height="{size}" viewBox="0 0 64 64">{body}</svg>'

def realistic_moon_img(illum, waxing, size=82):
    if illum is None: return '<span class="moon-placeholder">Brak danych Księżyca</span>'
    from pathlib import Path
    from PIL import ImageOps
    root = Path(__file__).resolve().parent
    source = root / '.github' / 'moon.png'
    if not source.exists():
        source = root / 'moon.png'
    try:
        with Image.open(source) as texture:
            im = texture.convert("RGBA")
    except OSError:
        return moon_phase_svg(illum, waxing, size)
    # Original rim bounds, measured on the supplied 134 x 132 image.
    # Scale coordinates proportionally if the same asset is resized.
    cx, cy = 70 * im.width / 134, 66 * im.height / 132
    rx, ry = 59 * im.width / 134, 59 * im.height / 132
    px = im.load()
    f = max(0, min(1, illum / 100))
    sz = 2*f - 1
    sx = math.sqrt(max(0, 1-sz*sz)) * (1 if waxing else -1)
    for y in range(im.height):
        for x in range(im.width):
            dx, dy = (x-cx)/rx, (y-cy)/ry
            q = dx*dx + dy*dy
            alpha = round(255 * max(0, min(1, (1-math.sqrt(q))*min(rx,ry)+0.5)))
            red, green, blue, old_alpha = px[x,y]
            if q < 1 and f < 1 and (f == 0 or dx*sx + math.sqrt(max(0,1-q))*sz < 0):
                red = green = blue = round(12 + red*0.08)
            px[x,y] = (red,green,blue,min(alpha,old_alpha))
    im = im.crop((math.floor(cx-rx-1), math.floor(cy-ry-1), math.ceil(cx+rx+1), math.ceil(cy+ry+1)))
    im = ImageOps.contain(im, (size,size), Image.Resampling.LANCZOS)
    square = Image.new('RGBA',(size,size))
    square.paste(im,((size-im.width)//2,(size-im.height)//2))
    im = square
    buf = io.BytesIO()
    im.save(buf, format='PNG')
    b64 = base64.b64encode(buf.getvalue()).decode('ascii')
    return f'<img src="data:image/png;base64,{b64}" width="{size}" height="{size}" style="flex-shrink:0">'

def zodiac_svg(name, size=15):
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
    return f'<svg width="{size}" height="{size}" viewBox="0 0 24 24">{glyphs.get(name, "")}</svg>'

ZODIAC_ART = {'Baran': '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', 'Byk': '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', 'Bliźnięta': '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', 'Rak': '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', 'Lew': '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', 'Panna': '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', 'Waga': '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', 'Skorpion': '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', 'Strzelec': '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', 'Koziorożec': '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', 'Wodnik': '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', 'Ryby': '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'}

def zodiac_art(name):
    data = ZODIAC_ART.get(name)
    return f'<img class="zart" src="data:image/png;base64,{data}" alt="">' if data else ""

def ui_icon(name):
    readings = {
        "dew": '<path d="M12 2C8 8 5 11 5 15a7 7 0 0 0 14 0c0-4-3-7-7-13Z"/><circle cx="12" cy="15" r="1.6" fill="currentColor"/>',
        "eye": '<path d="M2 12Q12 1 22 12Q12 23 2 12Z"/><circle cx="12" cy="12" r="3"/>',
        "cloud": '<path d="M6 17a4 4 0 1 1 1-8 5 5 0 0 1 9-2 4 4 0 1 1 2 10Z"/>',
        "uv": '<circle cx="12" cy="12" r="4"/><path d="M12 2v3m0 14v3M2 12h3m14 0h3M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2"/>',
    }
    if name in readings:
        return ('<svg class="metric-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor"'
                f' stroke-width="1.7" stroke-linecap="round" aria-hidden="true">{readings[name]}</svg>')
    if name in ("moon_rise", "moon_set"):
        direction = "M8 21l4-4 4 4m-4-4v6" if name == "moon_rise" else "M8 19l4 4 4-4m-4-2v6"
        return ('<svg width="26" height="26" viewBox="0 0 24 24" aria-hidden="true"'
                ' fill="none" stroke="#111" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">'
                '<path d="M14 2a6 6 0 1 0 4 9 6 6 0 0 1-4-9Z" fill="#ddd"/>'
                f'<path d="M2 14h20 {direction}"/></svg>')
    d = {
        "pollen": '<g fill="none" stroke="#111" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M10 12 C3 13 2 7 7 6 C5 0 12 0 13 5 C18 1 22 7 17 10 C22 15 15 18 12 13 C8 19 3 15 10 12 Z M12 14 V22 M12 20 L7 17"/><circle cx="12" cy="9" r="2"/><circle cx="21" cy="3" r="0.7"/><circle cx="22" cy="16" r="0.7"/></g>',
        "gauge": '<g fill="none" stroke="#111" stroke-width="1.8"><path d="M3 18 A10 10 0 1 1 21 18 Z M12 14 L17 7"/><circle cx="12" cy="14" r="1"/></g>',
        "drop": '<path d="M12 2.5 C12 2.5 5 10.5 5 15.5 A7 7 0 0 0 19 15.5 C19 10.5 12 2.5 12 2.5 Z" fill="#222" stroke="#111" stroke-width="1.5"/>',
        "wind": '<path d="M3 8 H16 A3 3 0 1 0 13 5 M2 13 H19 A3 3 0 1 1 16 16 M5 18 H13" stroke="#111" stroke-width="2.2" fill="none" stroke-linecap="round"/>',
"leaf": '<g fill="none" stroke="#111" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20 Q2 5 21 3 Q22 20 4 20 M4 20 L16 8"/></g>',
"bio_good": '<g fill="none" stroke="#111" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="M8 8 H8.2 M16 8 H16.2 M7 14 Q12 20 17 14"/></g>',
"bio_ok": '<g fill="none" stroke="#111" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="M8 8 H8.2 M16 8 H16.2 M7 16 H17"/></g>',
"bio_bad": '<g fill="none" stroke="#111" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="M8 8 H8.2 M16 8 H16.2 M7 18 Q12 12 17 18"/></g>',
"sun_rise": '<g stroke="#111" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M5 15 A7 7 0 0 1 19 15 Z" fill="#fff"/><path d="M1 15 H23 M12 1 V5 M4 4 L7 7 M20 4 L17 7 M1 10 L4 11 M23 10 L20 11 M12 23 V18 M9 21 L12 18 L15 21" fill="none"/></g>',
"sun_set": '<g stroke="#111" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M5 15 A7 7 0 0 1 19 15 Z" fill="#777"/><path d="M1 15 H23 M12 1 V5 M4 4 L7 7 M20 4 L17 7 M1 10 L4 11 M23 10 L20 11 M12 18 V23 M9 20 L12 23 L15 20" fill="none"/></g>',
"clock": '<g fill="none" stroke="#111" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 6 V12 L16 15"/></g>',
"salon": '<g fill="none" stroke="#111" stroke-width="0.95" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20 L5 18 M13 18 L14 20 M4 10 V7 Q4 4 8 4 H10 Q14 4 14 7 V10 M5 11 Q2 9 2 12 V16 Q2 18 5 18 H13 Q16 18 16 16 V12 Q16 9 13 11 L12 14 H6 Z M6 14 V16 H12 V14 M6 7 Q9 5 12 7 M19 9 V20 M16.5 20 H21.5 M16 9 L17.5 3 H20.5 L22 9 Z M18 5 L17.5 8 M20 5 L20.5 8"/></g>',
"bed": '<g fill="none" stroke="#111" stroke-width="0.95" stroke-linecap="round" stroke-linejoin="round"><path d="M3 13 V6 Q3 3 6 4 Q12 1 18 4 Q21 3 21 6 V13 M5 9 V6 Q12 3 19 6 V9 M3 19 V22 M21 19 V22 M2 15 Q2 13 5 12 H19 Q22 13 22 15 V19 H2 Z M2 16 H22 M5 12 V10 Q5 8 7 8 H10 Q11 8 11 10 V12 M13 12 V10 Q13 8 15 8 H17 Q19 8 19 10 V12 M7 14 Q9 15 10 14 M14 14 Q16 15 18 14 M5 19 V20 M19 19 V20"/></g>',
"bear": '<g fill="none" stroke="#111" stroke-width="0.95" stroke-linecap="round" stroke-linejoin="round"><path d="M6 8 C1 7 2 2 5 2 Q8 2 8 5 M16 5 Q16 2 19 2 C22 2 23 7 18 8 M5 9 Q5 4 12 4 Q19 4 19 9 Q19 14 12 14 Q5 14 5 9 Z M7 14 Q2 14 2 18 Q2 20 6 19 M17 14 Q22 14 22 18 Q22 20 18 19 M8 14 Q5 17 7 20 Q12 23 17 20 Q19 17 16 14 M7 18 Q2 18 3 21 Q4 23 8 22 Q10 21 8 19 M17 18 Q22 18 21 21 Q20 23 16 22 Q14 21 16 19"/><ellipse cx="12" cy="10.5" rx="3" ry="2.5"/><path d="M11 10 Q12 9 13 10 L12 11 Z M12 11 V12 M10 12 Q12 13 14 12 M8 8 H8.2 M15.8 8 H16"/><path d="M9 15 L12 16 L15 15 L15 17 L12 16 L9 17 Z"/></g>',
"tram": '<g fill="none" stroke="#111" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="5" width="14" height="14" rx="3"/><path d="M8 2 H16 M12 2 V5 M5 12 H19 M8 19 L5 22 M16 19 L19 22 M8 16 H9 M15 16 H16"/></g>',
"bus": '<g fill="none" stroke="#111" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="17" rx="3"/><path d="M3 12 H21 M7 16 H9 M15 16 H17 M6 20 V22 M18 20 V22"/></g>',
}
    sz = "56" if name in ("salon", "bed", "bear") else ("26" if name in ("sun_rise", "sun_set", "clock") else "17")
    cls = "room-icon" if name in ("salon", "bed", "bear") else ("transport-icon" if name in ("tram", "bus") else "ui-icon")
    return f'<svg class="{cls}" width="{sz}" height="{sz}" viewBox="0 0 24 24" style="vertical-align:-3px">{d.get(name, "")}</svg>'

SKY_STYLE = """
.open-sky .astro-txt{padding-block:3px}
.feature:not(.lower) .astro-primary div:has(.sky-countdown)>b>strong{display:inline;font-size:inherit}
.feature:not(.lower) .astro-primary div:has(.sky-countdown)>b>strong::before{content:" "}
.busy .astro-primary div{line-height:1.04}
.busy .astro-primary svg{width:20px;height:20px}
.busy .astro-secondary{row-gap:2px}
.busy .astro-secondary>div{column-gap:1px;justify-items:center}
.busy .astro-secondary>div svg{grid-row:1/3}
.busy .astro-secondary>div .astro-clock{grid-column:2}
.busy .astro-secondary>div span{letter-spacing:-.025em}
.busy .astro-secondary>div:nth-child(4n+1){border-left:0}
.astro-primary .sky-countdown{display:block;white-space:nowrap;overflow-wrap:normal;font-weight:700}
.feature:not(.lower) .sky-countdown{font-size:1.15em}
.astro.open-sky .astro-txt>b{line-height:1.04;text-transform:capitalize}
.open-sky .lit{display:block;font-size:36px;margin-top:1px}
.astro.feature{position:relative}
.feature .astro-txt>b{margin-bottom:2px}
.feature .astro-primary{padding:2px 3px;gap:2px;text-align:center}
.feature .astro-primary svg{width:24px;height:24px}
.feature .astro-primary div{flex:1;line-height:1.1}
.feature .astro-primary div>b{font-size:var(--headline);line-height:1.07}
.feature .astro-primary div>b>strong{display:block;font-size:var(--when)}
.feature .astro-secondary{display:grid;grid-template-columns:repeat(var(--cols),minmax(0,1fr));gap:0;margin-top:2px}
.feature .astro-secondary>div{display:grid;grid-template-columns:auto auto;align-items:center;justify-content:center;column-gap:3px;font-size:var(--label);line-height:1.04;white-space:nowrap}
.feature .astro-secondary>div+div{border-left:1px solid #999}
.feature .astro-secondary svg{width:var(--symbol);height:var(--symbol);stroke-width:2}
.feature .astro-clock{grid-column:1/-1}
.feature .astro-clock,.feature .astro-clock strong{font-size:var(--time);line-height:1.05;font-weight:bold}
.feature.single-extra .astro-secondary>div{grid-template-columns:auto auto auto}
.feature.single-extra .astro-clock{grid-column:auto}
.feature.lower .astro-secondary{position:absolute;bottom:3px;left:2px;right:2px;border-top:1px solid #aaa;padding-top:1px}
.feature.lower .astro-primary div>b>strong{display:inline;font-size:inherit}
.feature.lower .astro-primary div>b>strong::before{content:" "}
"""

SKY_LAYOUT = r"""
// Try the larger layout on a copy. Retain the compact layout for dense messages.
function fitSky(panel) {
  const box=panel.querySelector('.astro-txt'), title=box.querySelector(':scope > b')
  const primary=box.querySelector('.astro-primary'), strip=box.querySelector('.astro-secondary')
  const size=(name,value)=>panel.style.setProperty('--'+name,value+'px')
  const fits=()=>box.scrollWidth<=box.clientWidth+1 && box.scrollHeight<=106 &&
    [...box.querySelectorAll('div, b, span, strong, svg')].every(e=>{
      const r=e.getBoundingClientRect(), p=panel.getBoundingClientRect()
      return r.left>=p.left && r.right<=p.right && r.top>=p.top+1 && r.bottom<=p.bottom-1 &&
        (!e.clientWidth || e.scrollWidth<=e.clientWidth+1)
    })
  if(!primary){
    const bits=title.textContent.trim().match(/^(.+?)\s*[·•]\s*(\d+%)/)
    if(!bits || !title.textContent.trim().endsWith(bits[2]))return false
    const words=bits[1].split(/\s+/)
    panel.classList.add('open-sky')
    const disk=panel.firstElementChild
    disk.style.width=disk.style.height='100px'
    title.replaceChildren()
    words.forEach((word,i)=>{if(i)title.append(document.createElement('br'));title.append(word)})
    const lit=document.createElement('span')
    lit.className='lit';lit.textContent=bits[2];title.append(lit)
    for(let f=words.length===1?40:30;f>=14;f-=0.5){
      size('phase',f)
      if(title.offsetHeight<=102 && title.scrollWidth<=box.clientWidth && box.scrollWidth<=box.clientWidth && box.scrollHeight<=box.clientHeight+3 && fits())return true
    }
    return false
  }
  for(const node of [...primary.querySelectorAll('div > span, div > span strong')]){
    for(const text of node.childNodes){
      if(text.nodeType===3)text.data=text.data.replace(/((?:za |poz\. |Pozostało |\d+h )\d+)m\b/g,'$1 min')
    }
  }
  const n=strip?.children.length||0
  if(n>8)return false
  if(n>3)panel.classList.add('busy')
  panel.classList.add('feature')
  panel.classList.toggle('single-extra',n===1)
  panel.classList.toggle('lower',n>=2)
  panel.style.setProperty('--cols',n>4?Math.ceil(n/2):Math.max(1,n))
  const moon=panel.firstElementChild
  for(let step=0;step<=12;step++){
    size('phase',Math.max(11,(n>=2?14:15)-step*.5))
    size('headline',Math.max(10,17-n*.5-step*.6))
    size('detail',Math.max(9,(n?13:14)-step*.5))
    size('when',Math.max(13,(n?20:25)-step))
    size('label',Math.max(9,(n===1?15:12)-Math.max(0,step-4)*.5))
    size('time',Math.max(11,15-Math.max(0,step-5)*.6))
    size('symbol',Math.max(13,18-Math.max(0,step-4)))
    if(primary.classList.contains('astro-peak'))size('headline',Math.max(10,12-step*.3))
    if(n===0 && primary.querySelector('.sky-countdown'))size('headline',Math.max(11,14-step*.5))
    if(n>3){
      size('symbol',Math.max(12,16-step*.45))
      size('time',Math.max(10,12-step*.25))
      size('label',Math.max(8,10-step*.2))
      size('headline',Math.max(10,13-step*.32))
      size('phase',Math.max(10,12-step*.25))
      size('detail',Math.max(9,11-step*.25))
    }
    const lower=n>=2 ? strip.offsetHeight+3 : 0
    panel.style.paddingBottom=(3+lower)+'px'
    const side=Math.min(105-lower,(n>3?58:n?68:(primary.classList.contains("astro-peak")?60:77))-step)
    moon.style.width=moon.style.height=side+'px'
    if(n===0 && primary.querySelector('.sky-countdown') && primary.querySelector('div>b').offsetHeight>parseFloat(getComputedStyle(primary.querySelector('div>b')).fontSize)*1.5)continue
    if(n>3 && [...strip.children].some(el=>el.scrollWidth>el.clientWidth+1))continue
    if(box.scrollHeight<=105-lower && title.offsetHeight<parseFloat(getComputedStyle(title).fontSize)*1.6 && fits())return true
  }
  return false
}
const compact=document.querySelector('.astro')
const expanded=compact.cloneNode(true)
compact.replaceWith(expanded)
if(!fitSky(expanded))expanded.replaceWith(compact)
"""

READING_STYLE = """
.forecast-block:has(.month-strip) .hbox{height:130px;padding-block:2px}
.forecast-block:has(.month-strip) .hbox>svg{flex-basis:51px;height:51px}
.forecast-block:has(.month-strip) .hcols{margin:0}
.forecast-block:has(.month-strip) .hcol svg{width:30px;height:30px}
.forecast-block:has(.month-strip) .hbox:not(:has(.pbar)) .hprec{flex-basis:11px}
.forecast-block:has(.month-strip) .hbox:not(:has(.pbar)) .hcol svg{width:46px;height:46px}
.month-strip{display:flex;align-items:center;gap:5px;font-size:12px;margin:4px 1px 0;height:22px}
.month-strip small{display:block;font-size:9px;line-height:9px}
.month-strip section{flex:1;display:flex;height:22px;border-radius:4px;box-shadow:0 0 0 1px #999;overflow:hidden}
.month-strip section div{position:relative;flex:none;text-align:center;white-space:nowrap;line-height:16px;font-weight:bold;font-size:12px}
.month-strip i{position:absolute;bottom:0;width:1px;transform:translateX(-1px);background:#555}
.band-snow{background:#222;color:white}
.band-snow i{background:#ccc}
.band-rain{background:#aaa;color:black}
.band-dry{background:white;color:black}
#readings header:has(.wind-pointer){grid-template-columns:30% 40% 30%}
.wind-readout{display:flex;align-items:center;justify-content:center;gap:9px}
.wind-pointer{display:flex;flex-direction:column;align-items:center;font-size:var(--dir-size);font-weight:bold;line-height:1}
.wind-pointer svg{width:32px;height:var(--arrow-height)}
#readings article section b{margin-left:auto}
#readings article section{padding:0 3px}
#readings { color:#000; position:relative; }
#readings header div { white-space:nowrap; }
#readings header{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));background:#eee;border-radius:6px;align-items:center;text-align:center;line-height:1.04}
#readings header div+div{border-left:1px solid #aaa}
#readings header b{display:block}
#readings article{display:flex;align-items:center;justify-content:space-between;white-space:nowrap;line-height:1;border-radius:4px;padding:0 2px}
#readings article:nth-child(odd){background:#eee}
#readings section{display:flex;align-items:center;gap:3px;white-space:nowrap}
#readings article span{height:68%;width:1px;background:#aaa}
#readings section svg{width:1.14em;height:1.06em;vertical-align:0!important}
#readings b{font-size:calc(1em + 2px)}
#readings small{font-size:0.87em}
"""

READING_LAYOUT = r"""
for(const label of document.querySelectorAll('.month-strip section span')){
 const band=label.parentElement
 if(label.offsetWidth+4>band.clientWidth)label.textContent=band.dataset.count
 if(label.offsetWidth+3>band.clientWidth)label.textContent=''
}
// Measure in a hidden panel. Keep the existing layout if no complete plan fits.
function arrangeReadings() {
 const container=document.getElementById('variant-f').content.firstElementChild.cloneNode(true)
 const header=container.querySelector('header'), parts=[...container.querySelectorAll('section')]
 const rect=e=>e.getBoundingClientRect()
 const old=[...det.children].filter(e=>e!==pollen)
 const maxWidth=Math.floor(rect(det).width)
 const available=Math.floor((pollen ? rect(pollen).top-1 : rect(det).bottom)-rect(det).top)
 const spare=Math.floor(rect(document.querySelector('.days')).height)
 const h=det.closest(".many-warnings") ? Math.max(available,Math.min(134,available+spare-136)) : Math.max(available,Math.min(136,available+spare-166),Math.min(90,available+spare-136))
 container.style.cssText='position:absolute;visibility:hidden;top:0;left:0;width:'+maxWidth+'px'
 det.append(container)
 const head=Math.min(45,Math.max(31,h-92,h>=95?35:31))
 header.style.height=head+'px'
 header.style.fontSize=head>=44?'15px':'12px'
 header.style.setProperty('--dir-size',head>=44?'17px':'13px')
 header.style.setProperty('--arrow-height',(head-(head>=44?19:15))+'px')
 for(const b of header.querySelectorAll('b')){
   const cell=b.closest('div')
   for(let size=cell.classList.contains("wind-readout")?20:(head>=44?23:19);size>=14;size--){
     b.style.fontSize=size+'px'
     if(cell.scrollWidth<=cell.clientWidth && rect(cell).height<=head)break
   }
 }
 const windBox=header.querySelector('.wind-readout')
 if(windBox && windBox.querySelectorAll('b').length>1){
   for(let f=head>=42?19:17;f>=12;f--){
     windBox.querySelectorAll('b').forEach(b=>b.style.fontSize=f+'px')
     if(windBox.scrollWidth<=windBox.clientWidth+1)break
   }
 }
 parts.forEach(e=>e.style.width='max-content')
 // Prefer the A2 pairs, then pack additional values when space is tight.
 const room=h-head-2
 let best
 for(let f=15.5;f>=9;f-=0.5){
   container.style.fontSize=f+'px'
   const widths=parts.map(e=>Math.ceil(rect(e).width))
   const rows=[]
   let row=[],used=0
   for(let j=0;j<parts.length;j++){
     if(row.length && (used+widths[j]+11>maxWidth-5 || row.length===3 || (parts[j].textContent.startsWith("UV") && parts[j+1]?.textContent.startsWith("Promieniowanie") && row.length>1))){
       rows.push(row);row=[];used=0
     }
     used+=widths[j]+(row.length?11:0)
     row.push(j)
   }
   if(row.length)rows.push(row)
   if(widths.some(w=>w>maxWidth-5)||room/rows.length<f+2.6)continue
   best=rows;break
 }
 if(!best){container.remove();return}
 for(const ids of best){
   const row=document.createElement('article')
   if(ids===best[0])row.style.marginTop='1px'
   row.style.height=room/best.length+'px'
   const equal=Math.floor((maxWidth-5-(ids.length-1)*11)/ids.length)
   const balanced=ids.every(id=>rect(parts[id]).width<=equal)
   ids.forEach((id,k)=>{
     if(k)row.append(document.createElement('span'))
     const part=parts[id]
     part.style.flex=balanced?'1 1 0':'1 0 auto'
     row.append(part)
   })
   container.append(row)
 }
 const invalid=[...container.querySelectorAll('article,header div,section,b')].some(e=>{
   const r=rect(e)
   return e.scrollWidth>e.clientWidth+1 || r.right>rect(det).right+0.5 ||
     r.bottom>rect(det).top+h+0.5
 })
 if(invalid){container.remove();return}
 container.style.position='relative'
 container.style.visibility='visible'
 container.style.height=h+'px'

 old.forEach(e=>e.remove())
 det.insertBefore(container,pollen)
}
arrangeReadings()

"""

def fmt(v, unit="", digits=0):
    if v is None: return "—"
    value = round(v, digits)
    if value == 0: value = 0
    return f"{value:.{digits}f}".replace(".", ",") + unit

def temperature_trend(change):
    """Three-hour model delta, rounded once for both the symbol and text."""
    if change is None or not math.isfinite(change):
        return ""
    delta = round(change, 1)
    if delta > 0:
        level, symbol, sign, label = 4, "M19 18V4M14.5 9L19 4L23.5 9", "+", "Wzrost"
    elif delta < 0:
        level, symbol, sign, label = 13, "M19 4V18M14.5 13L19 18L23.5 13", "−", "Spadek"
    else:
        level, symbol, sign, label = 8.5, "M15 11H23", "", "Bez zmian"
    reading = sign + fmt(abs(delta), "°C", 1) if delta else label
    return (f'<span class="trend" title="{label} temperatury według modelu w ciągu 3 godzin">'
            '<svg width="25" height="22" viewBox="0 0 25 22" aria-hidden="true">'
            '<path d="M3.3 13.2V4a3.2 3.2 0 0 1 6.4 0v9.2a4.6 4.6 0 1 1-6.4 0Z" '
            'fill="white" stroke="#111" stroke-width="1.6"/>'
            '<circle cx="6.5" cy="16.5" r="2.6" fill="#111"/>'
            f'<path d="M6.5 {level}V16.5" stroke="#111" stroke-width="2.4" stroke-linecap="round"/>'
            f'<path d="{symbol}" stroke="#111" stroke-width="2.2" fill="none" '
            'stroke-linecap="round" stroke-linejoin="round"/></svg>'
            f'<b>{reading}</b> w 3 h</span>')


def render_warnings(warnings, now):
    if not warnings:
        return "", ""
    notices = []
    common = warnings[0].area if len(warnings)>=3 and all(a.area==warnings[0].area for a in warnings) else ""
    caption = "IMGW" + (" · "+html_lib.escape(common) if common else "")
    same = len(warnings)>=3 and all(a.start<=now and a.end.year!=9999 and a.end.astimezone(now.tzinfo).date()==warnings[0].end.astimezone(now.tzinfo).date() for a in warnings)
    if same:
        caption += " · do " + warnings[0].end.astimezone(now.tzinfo).strftime("%d.%m")
    for warning in warnings:
        active = warning.start <= now
        if active and warning.end.year == 9999:
            validity = "do odwołania"
        else:
            moment = (warning.end if active else warning.start).astimezone(now.tzinfo)
            deadline = moment.strftime("%H:%M" if same or moment.date() == now.date() else "%d.%m %H:%M")
            validity = f'{"do" if active else "od"} <strong>{deadline}</strong>'
        name = html_lib.escape(warning.name)
        if warning.area and not common:
            area = html_lib.escape(warning.area)
            name = f"{area} · {name[:1].lower() + name[1:]}" if len(warnings) == 1 else f"{name} · {area}"
        badge = f'<b class="notice-degree">{warning.degree}</b>' if warning.degree else ""
        notices.append(f'<span class="weather-notice degree-{warning.degree}" title="{name}">'
                       f'{warning_icon(warning.name)}<span class="notice-name">{name}</span>'
                       f'{badge}<span>{validity}</span></span>')
    strip = ('<div class="weather-notices" aria-label="Ostrzeżenia IMGW-PIB">'
             f'<strong class="imgw-label">{warning_icon("Uwaga")} {caption}</strong>{"".join(notices)}</div>')
    return strip, f'<span class="hero-warning">{warning_icon(warnings[0].name)}</span>'

def wind_pointer(direction, speed):
    if direction is None or speed is None or speed <= 0 or not math.isfinite(direction):
        return ""
    angle = direction % 360
    label = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")[int((angle + 22.5) // 45) % 8]
    return (f'<aside class="wind-pointer" aria-label="Wiatr z {label}">'
            f'<svg viewBox="0 0 32 32"><g transform="rotate({angle:.2f} 16 16)">'
            '<path d="M16 1L26 27 16 23 6 27Z" fill="#111" stroke="#111" stroke-linejoin="round"/>'
            '<path d="M16 4L24.5 25.5 16 21.9Z" fill="#999"/></g></svg>'
            f'{label}</aside>')


def conditions_strip(title, totals, accessible_label, estimated_days=0):
    dry, rain, snow = totals
    days = sum(totals)
    if not days:
        return ""
    groups = []
    offset = 0
    for kind, label, count in (("snow", "Śnieg", snow), ("rain", "Deszcz", rain), ("dry", "Sucho", dry)):
        if not count:
            continue
        ticks = "".join(
            f'<i style="left:{i/count:.6%};height:{6 if (offset+i)%5 == 0 else 3}px"></i>'
            for i in range(1, count+1) if offset+i < days)
        caption = f"{label} {count}" if count >= 5 else str(count) if count > 1 else ""
        groups.append(f'<div class="band-{kind}" style="width:{count/days:.6%}" data-count="{count}">'
                      f'<span>{caption}</span>{ticks}</div>')
        offset += count
    estimate = '<small>Szacunek</small>' if estimated_days else ""
    return (f'<aside class="month-strip" aria-label="{accessible_label}. Śnieg/lód {snow}, deszcz {rain}, bez opadów {dry}">'
            f'<div><strong>{title}</strong>{estimate}</div><section>{"".join(groups)}</section></aside>')


MONTH_NAMES = ("Styczeń", "Luty", "Marzec", "Kwiecień", "Maj", "Czerwiec", "Lipiec",
               "Sierpień", "Wrzesień", "Październik", "Listopad", "Grudzień")


def precipitation_overview(now, monthly, weekly_codes):
    if monthly is not None:
        counts, estimated_days = monthly
        title = MONTH_NAMES[now.month - 1]
        label = f"{title}: przegląd pogody, liczba dni szacowanych na podstawie archiwum: {estimated_days}"
        return conditions_strip(title, counts, label, estimated_days)
    codes = list(weekly_codes)[:7]
    counts = condition_counts(codes) if len(codes) == 7 else None
    return "" if counts is None else conditions_strip("7 dni", counts, "Przegląd prognozy na 7 dni")

def drop_svg(level, css_class):
    outline = "M8 1.5 C6 4.5 2.5 8 2.5 11 A5.5 5.5 0 0 0 13.5 11 C13.5 8 10 4.5 8 1.5 Z"
    fill_top = (16, 13, 9.5, 6, 0)[level]
    height = 18 - fill_top
    fill = (f'<svg y="{fill_top}" width="16" height="{height}" viewBox="0 {fill_top} 16 {height}" overflow="hidden">'
            f'<path d="{outline}" fill="currentColor"/></svg>') if level else ""
    return (f'<svg class="{css_class}" width="13" height="15" viewBox="0 0 16 18" aria-hidden="true">'
            f'{fill}<path d="{outline}" fill="none" stroke="currentColor" stroke-width="1.5"/></svg>')


def precipitation_icon(code):
    # The current condition supplies intensity. A storm code alone does not.
    if code in (0, 1, 2, 3, 45, 48):
        level = 0
    elif code in (51, 56, 61, 66, 71, 80, 85):
        level = 1
    elif code in (53, 63, 73, 81):
        level = 2
    elif code in (55, 57, 65, 67, 75, 82, 86):
        level = 4
    else:
        return '<span style="display:inline-block;width:17px;text-align:center" aria-label="Natężenie nieokreślone">—</span>'
    return drop_svg(level, "ui-icon")


def humidity_display(value):
    if value is None or not 0 <= value <= 100:
        return "—"
    level = int((value + 12.5) // 25)
    return f'<span class="humidity-value">{drop_svg(level, "humidity-drop")} {fmt(value, "%")}</span>'


def sensor_battery_icon(sensor, reading):
    percent, state = reading
    if (percent is not None and percent > 10) or (percent is None and state != "low"):
        return ""
    critical = percent is not None and percent <= 3
    label = "Wymień baterię" if critical else "Słaba bateria"
    if percent is not None:
        label += f" ({percent:g}%)"
    mark = ('<path d="M5 11 15 3" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>'
            if critical else '<rect x="4" y="5" width="3" height="4" rx=".5" fill="currentColor"/>')
    return ('<svg class="sensor-battery" width="23" height="14" viewBox="0 0 23 14"'
            f' role="img" aria-label="{sensor} — {label}"><title>{sensor} — {label}</title>'
            '<rect x="1" y="2" width="18" height="10" rx="2" fill="none" stroke="currentColor" stroke-width="1.6"/>'
            f'<path d="M20 5h2v4h-2Z" fill="currentColor"/>{mark}</svg>')


def moon_phase_svg(illum, waxing, size=14):
    if illum is None:
        return ''
    f = max(0, min(1, float(illum)/100))
    sweep = int(bool(waxing))
    if f == 1:
        lit = '<circle cx="12" cy="12" r="10" fill="#fff"/>'
    elif f == 0:
        lit = ''
    else:
        end = 'L12 2' if f == .5 else f'A{abs(2*f-1)*10:.3f} 10 0 0 {sweep if f > .5 else 1-sweep} 12 2'
        lit = f'<path d="M12 2 A10 10 0 0 {sweep} 12 22 {end} Z" fill="#fff"/>'
    return f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" style="vertical-align:-3px"><circle cx="12" cy="12" r="10" fill="#222"/>{lit}<circle cx="12" cy="12" r="10" fill="none" stroke="#111" stroke-width="1.5"/></svg>'

DETOUR_MARK = '<span class="detour" title="Objazd">O</span>'


def mzk_layout(icon, label, departures, tz, marked=(), stop_mark=""):
    """Provide an alternate layout only for complete, unambiguous groups."""
    routes = {}
    for when, line, destination in departures:
        routes.setdefault((str(line), destination), []).append(when.astimezone(tz).strftime("%H:%M"))
    if not routes or len(routes) > 2:
        return ""
    def number(line):
        flag = DETOUR_MARK if line in marked else ""
        night = " night" if line == "N" else ""
        return f'<span class="route-id"><span class="route-num{night}">{html_lib.escape(line)}</span>{flag}</span>'
    def clocks(times):
        return '<i></i>'.join(f'<b>{clock}</b>' for clock in times)
    title = html_lib.escape(label.split(" (")[0]) + stop_mark
    if len(routes) == 1:
        ((line, destination), times), = routes.items()
        return (f'<div class="mzk-stop board single"><div class="route-label">'
                f'<strong>{ui_icon(icon)}{title}</strong>→ {html_lib.escape(destination)}</div>'
                f'{number(line)}<div class="departures">{clocks(times)}</div></div>')
    origin = title.replace(" - ", "<br>– ")
    rows = "".join(f'{number(line)}<span>→ {html_lib.escape(dest)}</span>'
                   f'<div class="departures">{clocks(times)}</div>'
                   for (line, dest), times in routes.items())
    return (f'<div class="mzk-stop board mixed"><strong>{ui_icon(icon)}{origin}</strong>'
            f'<div class="route-lines">{rows}</div></div>')


INLINE_STYLE = """
.rooms .zcell.has-retro .zart { flex-shrink:1; min-height:0 }
.mzk .express {display:flex;align-items:center;justify-content:space-evenly;gap:7px;
  padding:1px 5px;line-height:1;white-space:nowrap;letter-spacing:-.03em}
.express > * {flex:none;display:flex;align-items:center;gap:4px}
.express .origin {font-size:clamp(13px,.61em,18px);line-height:1.04}
.express .transport-icon {width:1.15em;height:1.15em}
.express .route-num {width:auto;min-width:32px;height:34px;padding:0 3px;font-size:min(.92em,25px)}
.express .dest {font-size:clamp(12px,.56em,19px);letter-spacing:-.025em}
.express .ride + .ride {border-left:1px solid #888;padding-left:7px}
.express.stacked .ride {display:grid;grid-template-columns:auto auto;gap:0 6px;text-align:center}
.express.stacked .route-num {grid-row:1/3;min-width:28px}
.express.stacked .dest {font-size:13px;line-height:14px;grid-column:2}
.express.stacked .ride b {line-height:1}
.express.stacked .ride .detour {position:absolute;left:0;top:0}
.express.stacked .ride:has(.detour) {position:relative;padding-left:17px}

.mzk .closure {display:flex;align-items:center;justify-content:center;gap:.45em;
               white-space:nowrap;font:bold 20px/1.1 DejaVu Sans;letter-spacing:-.025em}
.mzk .closure > * {flex:none}
.mzk .closure .transport-icon {width:1.15em;height:1.15em}
.mzk .closure .detour {width:1.2em;height:1.2em;font-size:.94em;line-height:1}
.mzk .closure strong {border-left:2px solid #777;padding-left:.5em}

.route-id {display:inline-flex;align-items:center;gap:2px;flex:none}
.mzk .detour {display:inline-grid;place-items:center;vertical-align:middle;border-radius:50%;
              background:#111;color:#fff;font:bold 11px/15px DejaVu Sans;width:15px;height:15px;flex:none}
.mzk .dense .detour,.mzk-trip .detour {font-size:9px;line-height:12px;width:12px;height:12px}
.mzk .mixed .route-lines {grid-template-columns:max-content 1fr auto}
.mzk .single.compact {grid-template-columns:max-content 1fr}

.mzk .badge, .route-num { background:transparent; color:#111; border:1px solid #444 }
.mzk .night { background:#111; color:white; border-color:#111 }
.mzk .board { display:flex; align-items:center; gap:8px; padding:2px 7px; white-space:nowrap; line-height:1 }
.board strong { display:flex; align-items:center; gap:3px; font-size:14px; line-height:17px }
.route-label { flex:none; font-size:13px; line-height:17px }
.route-num { display:grid; place-items:center; flex:none; width:34px; height:34px;
             font-size:23px; font-weight:bold; letter-spacing:-.04em; border-radius:6px }
.departures { display:flex; align-items:center; justify-content:space-evenly; flex:1; gap:6px;
              letter-spacing:-.04em; font-variant-numeric:tabular-nums; font-size:16px }
.departures i { height:.8em; width:1px; background:#777; flex:none }
.board.mixed strong { font-size:13px; line-height:16px }
.route-lines { display:grid; align-items:center; flex:1; grid-template-columns:25px 1fr auto;
               gap:2px 6px; font-size:13px }
.route-lines .route-num { width:25px; height:17px; font-size:14px; border-radius:4px }
.route-lines .departures { justify-content:flex-end }
.mzk.tight .board { gap:4px; padding:2px 5px }
.tight .route-label,.tight .board strong { font-size:12px }
.tight .single .route-num { width:28px; height:30px; font-size:18px }
.tight .departures { gap:3px }
.tight .single .stack { flex-direction:column; gap:1px; font-size:17px }
.board.single.compact {display:grid;grid-template-columns:26px 1fr;grid-template-rows:16px 18px;gap:1px 5px}
.compact .route-label{display:flex;align-items:center;justify-content:center;gap:4px;grid-column:1/-1;font-size:11px}
.tight .compact.single .route-num {height:17px;width:25px;font-size:14px;border-radius:4px}
.mzk .mixed.dense {flex-direction:column;justify-content:center;gap:0;padding:0 5px}
.mzk .mixed.dense strong {font-size:11px;line-height:12px}
.dense .route-lines {width:100%;font-size:11px;gap:1px 4px;grid-template-columns:21px 1fr auto;flex:none}
.dense .route-num {box-sizing:border-box;width:21px;height:13px;font-size:11px}
.mzk .mixed.dense strong svg {height:11px;width:11px}
.mzk .mixed.dense strong {height:12px;flex:none}
.dense .route-lines {row-gap:0}
.stack i { display:none }
.mzk.wide .route-label,.wide .board.single strong { font-size:16px; line-height:18px }
"""


def build_html():
    # Use the same instant as weather.meta even at a schedule boundary.
    started = os.getenv("ALFA_RENDER_EPOCH")
    now = (datetime.datetime.fromtimestamp(int(started), ZoneInfo(TIMEZONE))
           if started else datetime.datetime.now(ZoneInfo(TIMEZONE)))
    w = fetch_weather(now)
    off = w.get("_offset", now.hour)
    curr = w.get("current", {})
    hourly = w.get("hourly", {})
    daily = w.get("daily", {})

    readings, battery_reading, sensor_batteries, cloud_only = device_readings(now, with_cloud_status=True)
    cloud_icon = (
        '<svg class="tuya-snapshot" role="img" aria-label="Ostatni odczyt Tuya, czas pomiaru niepotwierdzony"'
        ' viewBox="0 0 16 13"><title>Ostatni odczyt Tuya, czas pomiaru niepotwierdzony</title>'
        '<path d="M1 4a11 11 0 0 1 14 0M3.3 6.7a7.3 7.3 0 0 1 9.4 0M5.7 9.4a3.5 3.5 0 0 1 4.6 0"'
        ' fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>'
        '<circle cx="8" cy="12" r="1" fill="currentColor"/></svg>'
    )
    snapshot_label = dict.fromkeys(cloud_only, cloud_icon)
    battery_icons = {
        key: sensor_battery_icon(label, sensor_batteries.get(key, (None, None)))
        for key, label in (("outdoor", "Balkon"), ("living", "Salon"),
                           ("bedroom", "Sypialnia"), ("child", "Pokój dziecka"))
    }
    outdoor, outdoor_humidity = readings.get("outdoor", (None, None))
    t_now = outdoor if outdoor is not None else curr.get("temperature_2m")
    feels = curr.get("apparent_temperature")
    hum = outdoor_humidity if outdoor_humidity is not None else curr.get("relative_humidity_2m")
    wind = curr.get("wind_speed_10m")
    wind_angle = curr.get("wind_direction_10m")
    wind_dir = ("N","NE","E","SE","S","SW","W","NW")[int((wind_angle % 360 + 22.5)//45)%8] if wind_angle is not None else ""
    press = curr.get("pressure_msl")
    wmo = curr.get("weather_code")
    detail = curr.get("context")
    desc_pl, _ = wmo_info(wmo, detail)
    p_prev = w.get("pressure_previous")
    p_arr = "—" if None in (press,p_prev) else "↗" if press > p_prev + 1 else "↘" if press < p_prev - 1 else "→"

    aq_lbl, pm25, pollen, biomet = fetch_air_pollen_biomet(press, p_prev, wind, wmo)
    if outdoor is not None:
        w["temperature_source"] = "Tuya ostatni raport" if "outdoor" in cloud_only else "Tuya"
    print(f"Pogoda: {w.get('source')}, temperatura: {w.get('temperature_source')}, powietrze: {aq_lbl}, PM2.5: {pm25}")
    air_text = "Brak danych" if pm25 is None else next((label for limit,label in [(13,"Bardzo czyste"),(35,"Czyste"),(55,"Umiarkowane"),(75,"Zanieczyszczone"),(110,"Silnie zanieczyszczone")] if pm25 <= limit), "Bardzo silnie zanieczyszczone")
    bio_txt, _ = biomet
    bio_ico = "" if bio_txt == "Brak danych" else ui_icon("bio_good" if bio_txt == "Korzystny" else ("bio_ok" if bio_txt == "Obojętny" else "bio_bad"))
    illum, waxing, m_phase, z_title, retro_l, m_sign = get_astro_and_zodiac(now)
    astro_evs = get_aurora_and_events(now, hourly)
    warning_strip, hero_warning = render_warnings(fetch_warnings(now), now)
    moon_rise, moon_set, moon_duration = moon_times(now)
    moon_duration_label = "—"
    if moon_duration is not None:
        hours, minutes = divmod(int(moon_duration.total_seconds()) // 60, 60)
        moon_duration_label = f"{hours} h {minutes:02d} min"
    visibility = nth(hourly.get("visibility", ()), off)
    cloud_cover = nth(hourly.get("cloud_cover", ()), off)
    uv = nth(hourly.get("uv_index", ()), off)
    dew = dew_point(outdoor, outdoor_humidity)
    if dew is None:
        dew = nth(hourly.get("dew_point_2m", ()), off)
    if visibility is None or visibility < 1000:
        visibility_label = fmt(visibility, " m")
    else:
        visibility_label = fmt(visibility / 1000, " km", 1)
    metrics = []
    if visibility is not None:
        metrics.append(f'<span class="metric-visibility">{ui_icon("eye")} Widoczność: <b>{visibility_label}</b></span>')
    if cloud_cover is not None:
        metrics.append(f'<span>{ui_icon("cloud")} Zachmurzenie: <b>{fmt(cloud_cover, "%")}</b></span>')
    if uv is not None and round(uv, 1) > 0:
        metrics.append(f'<span class="metric-uv">{ui_icon("uv")} UV: <b>{fmt(uv, digits=1)}</b></span>')
    weather_details = " ".join(metrics)
    dew_label = f'<span class="dew-label">{ui_icon("dew")} Punkt rosy: <b>{fmt(dew, "°C", 1)}</b></span>' if dew is not None else ""
    overview_strip = precipitation_overview(now, w.get("month_conditions"), (daily.get("weather_code") or ())[1:8])

    amounts = [nth(hourly.get("precipitation",()),off+i+1) for i in range(5)]
    probs = [nth(hourly.get("precipitation_probability",()),off+i+1) for i in range(5)]
    p_sum = sum(amounts) if all(v is not None for v in amounts) else None
    sum_label = "" if p_sum is None or round(p_sum, 1) == 0 else f' &bull; Suma: <b>{fmt(p_sum," mm",1)}</b>'
    p_prob = max(probs) if all(v is not None for v in probs) else None
    probability_label = f'szansa maks. <b>{fmt(p_prob,"%")}</b>' if p_prob is not None and p_prob > 0 else ""
    if not probability_label:
        sum_label = sum_label.removeprefix(" &bull; ")
    outlook = (f'<div class="prec-detail">{ui_icon("clock")} 5 h: {probability_label}{sum_label}</div>'
               if probability_label or sum_label else "")
    no_current_precipitation = wmo in (0, 1, 2, 3, 45, 48)
    precipitation_row = ""
    if wmo is not None and not no_current_precipitation:
        p_type = desc_pl
        precipitation_row = (f'<div>{precipitation_icon(wmo)} Opady: <b>{p_type}</b></div>')
    def clock(v):
        try:
            instant = datetime.datetime.fromisoformat(v)
        except (TypeError, ValueError):
            return "—"
        if instant.tzinfo:
            instant = instant.astimezone(now.tzinfo)
        return instant.strftime("%H:%M")
    sr = clock(nth(daily.get("sunrise", ()), 0))
    ss = clock(nth(daily.get("sunset", ()), 0))
    try:
        dur = datetime.datetime.strptime(ss, "%H:%M") - datetime.datetime.strptime(sr, "%H:%M")
        dur_txt = f"{dur.seconds//3600} godz. {(dur.seconds%3600)//60} min."
    except Exception:
        dur_txt = "—"
    h_temps = [nth(hourly.get("temperature_2m", ()), off+i+1) for i in range(5)]
    h_codes = [nth(hourly.get("weather_code", ()), off+i+1) for i in range(5)]
    h_details = [nth(hourly.get("context", ()), off+i+1) for i in range(5)]
    h_prec = [nth(hourly.get("precipitation", ()), off+i+1) for i in range(5)]
    h_lbls = [clock(nth(hourly.get("time", ()), off+i+1)) for i in range(5)]
    valid = [v for v in h_temps if v is not None]
    tmin_h, tmax_h = (min(valid),max(valid)) if valid else (0,0)
    span_h = max(1,tmax_h-tmin_h)
    xs = [int(28 + i * 55.75) for i in range(5)]
    ys = [44 - int(((ht - tmin_h) / span_h) * 22) if ht is not None else 44 for ht in h_temps]

    bars_html = ""
    for i in range(5):
        if h_prec[i] is not None and h_prec[i] > 0:
            bh = min(28, max(4, int(h_prec[i] * 12)))
            hc = nth(hourly.get('precipitation_code', ()), off+i+1, h_codes[i])
            pd = nth(hourly.get('bar_context', ()), off+i+1)
            bars_html += (f'<div class="pbar" style="left:{xs[i]-9}px;height:{bh}px">'
                          f'{precipitation_bar(hc, pd)}</div>')

    x_first, x_last = nth(xs, 0, 28), nth(xs, -1, 251)
    pts_str = " ".join(f"{xs[i]},{ys[i]}" for i in range(5)) if len(valid)==5 else ""
    poly_str = f"{x_first},50 {pts_str} {x_last},50" if pts_str else ""
    dots_svg = "".join(f'<circle cx="{xs[i]}" cy="{ys[i]}" r="3.5" fill="#111"/><text x="{xs[i]}" y="{ys[i]-8}" text-anchor="middle" font-size="11" font-weight="bold">{fmt(h_temps[i], "°C")}</text>' for i in range(5) if h_temps[i] is not None)
    h_cols = "".join(f'<div class="hcol"><b>{h_lbls[i]}{"*" if h_prec[i] is None else ""}</b>{weather_svg(h_codes[i], h_temps[i], 34, h_details[i])}</div>' for i in range(5))

    dni_s = ("PON", "WTO", "ŚRO", "CZW", "PIĄ", "SOB", "NIE")
    days_html = ""
    for d in range(1, 8):
        forecast_date = now.date() + datetime.timedelta(days=d)
        wd = forecast_date.weekday()
        d_cls = "dcol sat" if wd == 5 else ("dcol sun" if wd == 6 else "dcol")
        holiday = public_holiday(forecast_date)
        if holiday:
            d_cls += " statutory-holiday"
        holiday_title = ' title="Święto ustawowo wolne od pracy"' if holiday else ""
        dc = nth(daily.get("weather_code", ()), d)
        daily_detail = nth(daily.get("context", ()), d) or {}
        daily_detail = {"kind": daily_detail.get("kind")}
        tmax = nth(daily.get("temperature_2m_max", ()), d)
        tmin = nth(daily.get("temperature_2m_min", ()), d)
        d_psum = nth(daily.get("precipitation_sum", ()), d)
        d_bar = '<div class="dbar-wrap"></div>'
        if d_psum is None: d_bar = '<div class="dbar-wrap">—</div>'
        elif d_psum > 0:
            dbh = min(22, max(6, int(d_psum * 4)))
            d_bar = (f'<div class="dbar-wrap"><div class="dbar" style="height:{dbh}px">'
                     f'{precipitation_bar(dc, daily_detail)}</div></div>')
        _, short_d = wmo_info(dc, daily_detail)
        days_html += (
            f'<div class="{d_cls}"{holiday_title}><div class="dhead"><div class="dname">{dni_s[wd]}</div>'
            f'<time class="ddate" datetime="{forecast_date:%Y-%m-%d}">{forecast_date:%d.%m}</time></div>'
            f'<div class="dtemp"><b>{fmt(tmax,"°")}</b><span>/{fmt(tmin,"°")}</span></div>'
            f'{weather_svg(dc, tmax, 40, daily_detail)}{d_bar}<div class="ddesc">{"" if d_psum == 0 else fmt(d_psum," mm",1)}</div>'
            f'<div class="ddesc">{short_d}</div></div>'
        )

    allergy_html = ""
    if pollen:
        items = [f'<span class="pollen-item">{html_lib.escape(name)} '
                 f'<strong>{pct}% ({fmt(v, digits=1)})</strong></span>'
                 for name, pct, v in pollen]
        allergy_html = ('<div class="pollen-row">' + ui_icon("pollen")
                        + '<div><b>Pyłki (%, ziar/m³):</b> '
                        + '\u2009·\u2009'.join(items) + '</div></div>')
    astro_cls = "astro-txt centered" if not astro_evs else "astro-txt"
    astro_count = len(astro_evs)
    astro_sub = render_events(astro_evs, now)
    z_parts = z_title.split(" ", 1)
    z_name_txt = nth(z_parts, 1, "—")
    retro_html = ""
    if retro_l:
        planets = [entry.partition(" ")[2].removesuffix(" (R)") for entry in retro_l]
        retro_html = ('<div class="zretro"><strong>Retrogradacja</strong><span>'
                      + html_lib.escape(", ".join(planets)) + '</span></div>')

    groups, unavailable, notice = departure_board(now)
    mzk_labels = (("tram", "Chełmińska (2 → Tarpno)"),
                  ("bus", "Śniadeckich"), ("bus", "Korczaka - Wysp."))
    stops = notice.get("stops", ()) if isinstance(notice, dict) else ()
    marked = notice.get("lines", ()) if isinstance(notice, dict) else ()
    affected = notice.get("trips") if isinstance(notice, dict) else None
    closure_banner = ""
    mzk_parts = []
    for i, ((icon, label), departures, missing) in enumerate(zip(mzk_labels, groups, unavailable), 1):
        stop_mark = DETOUR_MARK if i-1 in stops else ""
        if not departures and not missing and not stop_mark:
            continue
        times = []
        partial = False
        for when, line, direction in departures:
            clock = when.astimezone(now.tzinfo).strftime("%H:%M")
            headsign = (f'<span class="mzk-direction">→{html_lib.escape(direction)}</span>'
                        if i != 1 else "")
            on_detour = str(line) in marked
            if on_detour and affected is not None and (str(line), when) not in affected:
                partial = True
                on_detour = False
            flag = DETOUR_MARK if on_detour else ""
            badge = "badge night" if line == "N" else "badge"
            times.append(f'<span class="mzk-trip" data-destination="{html_lib.escape(direction)}"><span class="{badge}">{html_lib.escape(str(line))}</span>{flag} '
                         f'<b>{clock}</b>{headsign}</span>')
        if missing:
            times.append("Brak części danych" if times else "Brak danych")
        if stop_mark and not times:
            times.append("Czasowe zamknięcie")
            full_stop = ("Chełmińska / Kraszewskiego", "Śniadeckich", "Korczaka / Wyspiańskiego")[i-1]
            closure_banner = (f'<div class="mzk-stop closure">{ui_icon(icon)}<b>{full_stop}</b>'
                              f'{stop_mark}<strong>Czasowe zamknięcie</strong></div>')
        if times:
            layout = "" if missing or partial else mzk_layout(icon, label, departures, now.tzinfo, marked, stop_mark)
            alternate = f"<template>{layout}</template>" if layout else ""
            sparse = " mzk-sparse" if len(times) <= 2 and not missing else ""
            state = " data-missing" if missing else " data-partial" if partial else ""
            mzk_parts.append(f'<div class="mzk-stop{sparse}"{state}><div class="mzk-heading">{ui_icon(icon)} '
                             f'<b>{label}</b>{stop_mark}</div>{" ".join(times)}{alternate}</div>')
    if isinstance(notice, str):
        mzk_parts.append(f'<div class="mzk-notice">{html_lib.escape(notice)}</div>')
    if closure_banner and len(mzk_parts) == 1:
        mzk_parts = [closure_banner]
    mzk_html = '<div class="mzk">' + "".join(mzk_parts) + '</div>' if mzk_parts else ''
    rooms_size = ' style="height:290px"' if not mzk_parts else ''

    def room(key, default):
        if key not in readings:
            return default
        temp, humidity = readings[key]
        return fmt(temp, "°C", 1), humidity_display(humidity)

    s_t, s_h = room("living", DEFAULT_SALON)
    sy_t, sy_h = room("bedroom", DEFAULT_SYPIALNIA)
    dz_t, dz_h = room("child", DEFAULT_DZIECKO)
    alerts = {key: room_alerts(key, readings.get(key, (None, None)), now.date())
              for key in ("living", "bedroom", "child")}

    dni_f = ("Poniedziałek", "Wtorek", "Środa", "Czwartek", "Piątek", "Sobota", "Niedziela")
    mies = ("", "stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca", "sierpnia", "września", "października", "listopada", "grudnia")
    im = IMIENINY_SAMPLE.get((now.month, now.day)) or names_for(now.date())
    from data_providers import ephem
    sp = occasions(now, SPECIAL_DAYS, ephem)
    top_date = f"{dni_f[now.weekday()]}, {now.day} {mies[now.month]} {now.year}"
    short_date = f"{dni_s[now.weekday()].title()}, {now:%d.%m.%Y}"
    top_parts = [(top_date, short_date), (f"Aktualizacja {now:%H:%M}", f"Akt. {now:%H:%M}")]
    if im: top_parts.append((f"Im. {im}", f"Im. {im}"))
    if sp:
        short_sp = sp
        for full, short in (("Wniebowzięcie Najświętszej Maryi Panny", "WNP"), ("Święto Wojska Polskiego", "Święto WP"), ("Święto Niepodległości", "Św. Niepodległości"), ("Wszystkich Świętych", "Wsz. Świętych"), ("Pierwszy Dzień", "1. D.")):
            short_sp = short_sp.replace(full, short)
        short_sp = re.sub(r"\bDzień\b", "D.", short_sp)
        top_parts.append((sp, short_sp))
    top_txt = "".join(f'<span class="top-info" data-short="{html_lib.escape(short, quote=True)}">{html_lib.escape(full)}</span>' for full, short in top_parts)

    bat_pct = battery_reading

    def measurement(icon, label, value, note=""):
        hint = f"<small>{note}</small>" if note else ""
        return f'<section>{icon}{label}<b>{html_lib.escape(value)}</b>{hint}</section>'

    rain = []
    if probability_label:
        rain.append("maks. " + fmt(p_prob, "%"))
    if sum_label:
        rain.append(fmt(p_sum, " mm", 1).replace(",0 mm", " mm"))
    from data_providers import solar_panel, adaptive_notice, rain_label
    extra = w.get("adaptive", {})
    try:
        solar = solar_panel(now)
    except (ValueError, ArithmeticError):
        solar = {}
    day = solar.get("daylight")
    trend = temperature_trend(extra.get("trend"))
    gust = ""
    if "gust" in extra:
        gust = f'<span>Porywy<b>{fmt(extra["gust"]," km/h")}</b></span>'
    sunshine = ""
    duration_label = "Dzień trwa"
    if solar:
        diff = solar["change"]
        sign = "+" if diff > 0 else "−" if diff < 0 else ""
        mins, secs = divmod(abs(diff),60)
        change = f"{mins}m {secs}s" if mins else f"{secs} s"
        duration_label = f"Dzień <small>{sign}{change}</small>"
        dur_txt = f"{dur.seconds//3600} h {(dur.seconds%3600)//60:02d} min" if dur_txt != "—" else "—"
        tomorrow = solar["tomorrow"]
        minutes = extra.get("sun1" if tomorrow else "sun0")
        if minutes is not None:
            value = f"{minutes//60} h {minutes%60:02d} min" if minutes>=60 else f"{minutes} min"
            title = "Słońce jutro" if tomorrow else "Słońce dziś"
            sunshine = f'<div class="sitem">{ui_icon("uv")}<div>{title}<b>{value}</b></div></div>'
    details = []
    if rain:
        label = rain_label(now, amounts, hourly, wmo)
        details.append(measurement(ui_icon("clock"),label," · ".join(rain)+(" / 5 h" if label!="Opady 5 h" else "")))
    elif p_sum == 0 and p_prob == 0 and no_current_precipitation:
        details.append(measurement(ui_icon("clock"), "Opady 5 h", "Bez opadów"))
    if pm25 is not None:
        details.append(measurement(ui_icon("leaf"), "PM2,5", air_text))
    if dew is not None:
        details.append(measurement(ui_icon("dew"), "Punkt rosy", fmt(dew, "°C", 1)))
    if cloud_cover is not None:
        details.append(measurement(ui_icon("cloud"), "Chmury", fmt(cloud_cover, "%")))
    if press is not None:
        details.append(measurement(ui_icon("gauge"), "Ciśnienie", fmt(press, " hPa") + (" " + p_arr if p_arr != "—" else "")))
    if visibility is not None:
        details.append(measurement(ui_icon("eye"), "Widoczność", visibility_label))
    if day is not False and uv is not None and uv>=0:
        details.append(measurement(ui_icon("uv"), "UV", fmt(uv, digits=1)))
    if day is not False and "watts" in extra:
        details.append(measurement("", "Promieniowanie", fmt(extra["watts"], " W/m²")))
    if bio_ico:
        details.append(measurement(bio_ico, "Biomet", bio_txt, "(szac.)"))
    if extra.get("depth",0)>=.005:
        details.append(measurement("", "Pokrywa śnieżna", fmt(100*extra["depth"]," cm")))
    notice = adaptive_notice(now,solar,extra,hourly,t_now,dew,wind,wmo,visibility)
    if notice:
        details.append(measurement("",*notice))
    readings = f"""<template id="variant-f"><main id="readings"><header>
      <div>Odczuwalna<b>{fmt(feels, "°C")}</b></div>
      <div class="wind-readout"><span>Wiatr<b>{fmt(wind, " km/h")}</b></span>{wind_pointer(wind_angle, wind)}{gust}</div>
      <div>Wilgotność<b>{fmt(hum, "%")}</b></div>
    </header>{"".join(details)}</main></template>"""

    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><link rel="stylesheet" href="style.css"><style>{INLINE_STYLE}{READING_STYLE}{SKY_STYLE}
.sun-bar:has(.sitem:nth-child(4)){{grid-template-columns:21% 21% 30% 28%}}
.sun-bar .sitem{{gap:4px;white-space:nowrap}}
.sun-bar small{{font-size:11px;font-weight:bold}}
.sun-bar .sitem svg{{width:22px;height:22px}}
.trend{{display:inline-block;font-size:14px;font-weight:normal;border-left:1px solid #888;margin-left:8px;padding-left:6px;white-space:nowrap;line-height:20px;vertical-align:middle}}
.trend svg{{vertical-align:middle;margin-right:4px}}
.trend b{{font-size:15px}}
#readings header:has(.wind-readout span+span),#readings header:has(.wind-readout aside+span){{grid-template-columns:25% 50% 25%}}
.wind-readout{{gap:6px}}
</style></head><body>
    <div class="top">
      <div class="top-l"><b class="top-city">{CITY_NAME}</b>{top_txt}</div>
      <div class="bat-wrap"><div class="bat-body"><div class="bat-fill" style="width:{bat_pct or 0}%"></div><span class="bat-txt">{fmt(bat_pct,"%")}</span></div><div class="bat-tip"></div></div>
    </div>
    <div class="main">
      {readings}<div class="left-col">
        <div class="curr-row"><div class="temp-big">{fmt(t_now,"°C")}</div><div class="hero-icon {'hero-storm' if wmo in STORMS else ''}">{weather_svg(wmo, t_now, 192, detail)}{battery_icons["outdoor"]}{hero_warning}</div></div>
        <div class="desc-big">{desc_pl}{snapshot_label.get("outdoor", "")}{" · dane archiwalne" if "cache" in str(w.get("source", "")).lower() else ""}{trend}</div>
        {warning_strip}
        <div class="det{' weather-extra' if weather_details else ''}">
          {precipitation_row}
          {outlook}
          <div class="paired"><span>{ui_icon('wind')} Odczuwalna: <b>{fmt(feels,"°C")}</b></span> &bull; <span>Wiatr: <b>{fmt(wind," km/h")} {wind_dir}</b></span></div>
          <div class="paired"><span>{ui_icon('gauge')} Ciśnienie: <b>{fmt(press," hPa")} {p_arr}</b></span> &bull; <span>Wilgotność: <b>{humidity_display(hum)}</b></span></div>
          <div class="air-biomet{' weather-extra' if weather_details else ''}"><span>{ui_icon('leaf')} Powietrze: <b>{air_text}</b> <span class="air-note">(PM2,5)</span></span>
          <span>{bio_ico} Biomet: <b>{bio_txt}</b> (szac.)</span> {dew_label} {weather_details}</div>{allergy_html}
        </div>
        <div class="sun-bar">
          <div class="sitem">{ui_icon('sun_rise')}<div>Wschód<b>{sr}</b></div></div>
          <div class="sitem">{ui_icon('sun_set')}<div>Zachód<b>{ss}</b></div></div>
          <div class="sitem">{ui_icon('clock')}<div>{duration_label}<b>{dur_txt}</b></div></div>{sunshine}
        </div>
        <div class="days">{days_html}</div>
      </div>
      <div class="right-col">
        <div class="forecast-block"><div class="hbox"><div class="hgrid"><div></div><div></div><div></div><div></div><div></div></div><svg width="279" height="62" style="position:relative;z-index:2"><polygon points="{poly_str}" fill="#bbb"/><polyline points="{pts_str}" fill="none" stroke="#111" stroke-width="2.5"/>{dots_svg}</svg><div class="hprec">{bars_html}</div><div class="hcols">{h_cols}</div></div>{overview_strip}</div>
        <div class="moon-section">
          <div class="astro astro-n{min(astro_count, 4)}">{realistic_moon_img(illum, waxing, 88 if not astro_count else 60 if astro_count > 1 else 72)}<div class="{astro_cls}"><b style="font-size:13.5px">{m_phase}</b>{astro_sub}</div></div>
          <div class="moon-bar" aria-label="Wschód, zachód i czas Księżyca nad horyzontem">
            <div class="sitem">{ui_icon('moon_rise')}<div>Wschód<b>{moon_rise.strftime('%H:%M') if moon_rise else '—'}</b></div></div>
            <div class="sitem">{ui_icon('moon_set')}<div>Zachód<b>{moon_set.strftime('%H:%M') if moon_set else '—'}</b></div></div>
            <div class="sitem moon-duration">{ui_icon('clock')}<div>Nad horyzontem<b>{moon_duration_label}</b></div></div>
          </div>
        </div>
        <div class="rooms"{rooms_size}>
          <div class="rcell">{battery_icons["living"]}{ui_icon('salon')}<div class="rtitle">Salon{snapshot_label.get("living", "")}</div>{alerts["living"]}<div class="room-values"><strong class="room-temperature">{s_t}</strong><strong class="room-humidity">{s_h}</strong></div></div>
          <div class="rcell">{battery_icons["bedroom"]}{ui_icon('bed')}<div class="rtitle">Sypialnia{snapshot_label.get("bedroom", "")}</div>{alerts["bedroom"]}<div class="room-values"><strong class="room-temperature">{sy_t}</strong><strong class="room-humidity">{sy_h}</strong></div></div>
          <div class="rcell">{battery_icons["child"]}{ui_icon('bear')}<div class="rtitle">Pokój dziecka{snapshot_label.get("child", "")}</div>{alerts["child"]}<div class="room-values"><strong class="room-temperature">{dz_t}</strong><strong class="room-humidity">{dz_h}</strong></div></div>
          <div class="rcell zcell {'has-retro' if retro_l else ''}">{zodiac_art(z_name_txt)}<div class="zname">{zodiac_svg(z_name_txt)} {z_name_txt}</div><div class="zdiv"></div>{retro_html}<div class="zmoon">{moon_phase_svg(illum, waxing)} {html_lib.escape(m_sign.removeprefix("☽ "))}</div></div>
        </div>
      </div>
    </div>
    {mzk_html}<script>
    (() => {{
      const fitHero = (icon, code) => {{
        if (!icon) return;
        const host = icon.parentElement;
        const row = host.parentElement.getBoundingClientRect();
        const warning = host.querySelector('.hero-warning');
        const battery = host.querySelector('.sensor-battery');
        const ink = selector => {{
          const range = document.createRange();
          range.selectNodeContents(document.querySelector(selector));
          return range.getBoundingClientRect();
        }};
        const box = icon.viewBox.baseVal;
        if (!box.height || !box.width) return;
        const ratio = box.width / box.height;
        // A shared right gutter keeps both badges clear of the hourly chart.
        // Overlap the outer contour rather than reserving a full badge column.
        const right = row.right - 3;
        const precipitation = code >= 50;
        const inset = warning ? (precipitation ? 17 : code===3 ? 9 : 13) : 10;
        const edge = right - Math.max(inset,battery ? 21 : 0);
        const left = ink('.temp-big').right + 9;
        const trend = document.querySelector('.trend');
        if (trend) {{
          const caption = document.querySelector('.desc-big');
          const overflow = () => trend.getBoundingClientRect().right > row.right-6 ||
            trend.getBoundingClientRect().top > caption.getBoundingClientRect().top+12;
          for(let f=19;overflow() && f>=15;f--) caption.style.fontSize=f+'px';
          if(overflow()) trend.remove();
        }}
        const label = ink('.desc-big');
        const height = row.height;
        const below = Math.min(20,Math.max(0,label.bottom-row.bottom-2));
        // Use the area beside short captions. A longer caption needs the full line.
        const size = Math.min(140,(edge-left)/ratio,height+below,
          Math.max((edge-label.right-6)/ratio,height-2));
        if (size <= 0) return;
        const top = row.top + Math.max(0,(height-size)/2);
        Object.assign(host.style,{{position:'relative',overflow:'visible'}});
        const origin = host.getBoundingClientRect();
        const place = (el,x,y,width,height) => Object.assign(el.style,{{
          position:'absolute', left:(x-origin.left)+'px', top:(y-origin.top)+'px',
          width:width+'px',height:height+'px',transform:'none',bottom:'auto',right:'auto'
        }});
        place(icon,edge-size*ratio,top,size*ratio,size);
        if (warning) {{
          const x = right-38;
          const bottom = label.right+4 > x ? label.top-1 : label.bottom-1;
          // Place the triangle at the cloud edge, above snowflakes and hail.
          const center = top + size*(code >= 95 ? .40 : precipitation ? .51 : .78);
          const y = Math.min(bottom-42,Math.max(row.top+(battery ? 17 : 0),center-21));
          place(warning,x,y,42,42);
          Object.assign(warning.style,{{background:'transparent',
            filter:'drop-shadow(1px 0 white) drop-shadow(-1px 0 white) drop-shadow(0 1px white) drop-shadow(0 -1px white)'}});
        }}
        if (battery) place(battery,right-23,row.top+1,23,14);
      }};
      const hero = document.querySelector('.hero-icon svg');
      if (hero && [75,86].includes({int(wmo) if wmo is not None else -1})) {{
        const cloud = hero.querySelector(':scope > path');
        if (cloud) cloud.setAttribute('transform','translate(32 40) scale(1.23 1.06) translate(-32 -40)');
      }}
      if (hero) {{ const b = hero.getBBox(); if (b.width > 12 && b.height > 12) {{ const pad = 2.5; hero.setAttribute('viewBox', `${{b.x-pad}} ${{b.y-pad}} ${{b.width+2*pad}} ${{b.height+2*pad}}`); }} }}
      const bar = document.querySelector('.top-l');
      const city = bar.querySelector('.top-city');
      const parts = [...bar.querySelectorAll('.top-info')];
      const fullLabels = parts.map(el => el.textContent);
      const fits = () => bar.scrollWidth <= bar.clientWidth;
      const restoreLabels = () => {{
        for (const [i, el] of [...parts.entries()].reverse()) {{
          const previous = el.textContent;
          el.textContent = fullLabels[i];
          if (!fits()) el.textContent = previous;
        }}
      }};
      const fit = () => {{
        bar.style.removeProperty('--info-size');
        city.classList.remove('top-truncate');
        for (const [i, el] of parts.entries()) {{
          el.classList.remove('top-truncate');
          el.textContent = fullLabels[i];
        }}
        if (fits()) return;
        for (const index of [0,1,2,3]) {{
          const el = parts[index];
          if (!el) continue;
          el.textContent = el.dataset.short;
          if (fits()) {{
            restoreLabels();
            return;
          }}
        }}
        for (const size of [12, 11.5, 11, 10.5]) {{
          bar.style.setProperty('--info-size', size + 'px');
          if (fits()) {{
            restoreLabels();
            return;
          }}
        }}
        // Preserve date, update and battery; truncate only remaining long information.
        const last = parts[parts.length - 1];
        if (parts.length > 3) parts[2].textContent = parts[2].textContent.split(',')[0];
        if (!fits() && parts.length > 3) parts[2].classList.add('top-truncate');
        if (!fits() && last && parts.length > 2) last.classList.add('top-truncate');
        if (!fits()) city.classList.add('top-truncate');
      }};
      const fitTemperature = () => {{
        const temperature = document.querySelector('.temp-big');
        const row = temperature.parentElement;
        const style = getComputedStyle(row);
        const budget = row.clientWidth - parseFloat(style.paddingLeft)
          - parseFloat(style.paddingRight) - parseFloat(style.columnGap) - 116;
        const range = document.createRange();
        range.selectNodeContents(temperature);
        const width = range.getBoundingClientRect().width;
        if (width > budget) {{
          const size = parseFloat(getComputedStyle(temperature).fontSize);
          temperature.style.fontSize = `${{Math.floor(size * budget / width)}}px`;
        }}
      }};
      const fitDailyTemperatures = () => {{
        const range = document.createRange();
        for (const temperature of document.querySelectorAll('.dtemp')) {{
          temperature.style.removeProperty('font-size');
          range.selectNodeContents(temperature);
          const width = range.getBoundingClientRect().width;
          const budget = temperature.clientWidth - 2;
          if (width > budget && budget > 0) {{
            const size = parseFloat(getComputedStyle(temperature).fontSize);
            temperature.style.fontSize = `${{Math.floor(size * budget / width * 4) / 4}}px`;
          }}
        }}
      }};
      fit();
      fitTemperature();
      fitDailyTemperatures();
      document.fonts.ready.then(() => {{
        fit();
        fitTemperature();
        fitDailyTemperatures();
        {SKY_LAYOUT}
        // Measure the actual phase, caption and secondary events together.
        const skyBox = document.querySelector('.astro:not(.open-sky):not(.feature) .astro-txt');
        if (skyBox) {{
          const skyLimit = skyBox.parentElement.clientHeight - 6;
          const multi = !!skyBox.querySelector('.astro-secondary');
          const phaseTitle = skyBox.querySelector(':scope > b');
          let phaseSize = 16;
          if (phaseTitle) {{
            phaseTitle.style.maxWidth = '100%';
            for (; phaseSize > 12; phaseSize -= .5) {{
              skyBox.style.setProperty('--phase', phaseSize+'px');
              if (phaseTitle.offsetHeight < phaseSize * 1.6) break;
            }}
          }}
          for (let px = multi ? 12 : 14; px >= 8; px -= .5) {{
            skyBox.style.setProperty('--detail', px+'px');
            skyBox.style.setProperty('--phase', Math.min(phaseSize, px+2)+'px');
            if (skyBox.scrollHeight <= skyLimit && skyBox.scrollWidth <= skyBox.clientWidth+1 &&
                [...skyBox.querySelectorAll('.astro-primary div')].every(el => el.scrollWidth <= el.clientWidth)) break;
          }}
          if (multi) {{
            const strip = skyBox.querySelector('.astro-secondary');
            const tiles = [...strip.children];
            strip.classList.add('fitted');
            function fitEvents(rows) {{
              strip.classList.toggle('sky-pair', rows === 2);
              strip.replaceChildren();
              for (let i=0; i<rows; i++) {{
                const row = document.createElement('div');
                row.className = 'sky-row';
                row.append(...tiles.slice(Math.ceil(i*tiles.length/rows), Math.ceil((i+1)*tiles.length/rows)));
                strip.append(row);
              }}
              // Try larger labels first. Use the remaining height for the icons.
              for (let size=11; size>=(rows===1 ? 9 : 7); size-=.5) {{
                const detail = Math.min(12,size+2);
                skyBox.style.setProperty('--detail', detail+'px');
                skyBox.style.setProperty('--phase', Math.min(phaseSize,detail+2)+'px');
                strip.style.setProperty('--label',size+'px');
                strip.style.setProperty('--clock',(size+.5)+'px');
                const min = rows===1 ? 16 : 11;
                strip.style.setProperty('--symbol', min+'px');
                const fits = () => skyBox.scrollHeight<=skyLimit &&
                  [...skyBox.querySelectorAll('.astro-primary div')].every(el => el.scrollWidth <= el.clientWidth) &&
                  [...strip.children].every(row => row.scrollWidth<=row.clientWidth && row.getBoundingClientRect().right<=skyBox.parentElement.getBoundingClientRect().right);
                if (!fits()) continue;
                let lo=min, hi=rows===2 ? 22 : [32,32,32,28,24,20][tiles.length] || 18;
                while (lo<hi) {{
                  const mid=Math.ceil((lo+hi)/2);
                  strip.style.setProperty('--symbol',mid+'px');
                  if (fits()) lo=mid;
                  else hi=mid-1;
                }}
                strip.style.setProperty('--symbol',lo+'px');
                return true;
              }}
              return false;
            }}
            if (!fitEvents(1) && !fitEvents(2)) {{
              strip.replaceChildren(...tiles);
              strip.classList.remove('fitted','sky-pair');
              skyBox.style.setProperty('--detail','8px');
              skyBox.style.setProperty('--phase','12px');
            }}
          }}
        }}
        const pollen = document.querySelector('.pollen-row');
        if (pollen && pollen.lastElementChild.getBoundingClientRect().height <= 28) {{
          pollen.classList.add('pollen-compact');
        }}
        const det = document.querySelector('.det');
        if ((document.querySelector('.weather-notices')?.offsetHeight ?? 0) > 25) {{
          det.closest('.left-col').classList.add('many-warnings');
        }}
        const units = [];
        for (const group of [...det.children]) {{
          if (group.matches('.pollen-row')) continue;
          if (group.matches('.paired, .air-biomet')) {{
            units.push(...group.children);
          }} else {{
            const unit = document.createElement('span');
            unit.append(...group.childNodes);
            units.push(unit);
          }}
          group.remove();
        }}
        function layoutMetrics() {{
          det.querySelectorAll('.packed-row').forEach(row => row.remove());
          const pending = units.slice();
          while (pending.length) {{
            const row = document.createElement('div');
            row.className = 'packed-row';
            row.style.lineHeight = 'max(17px, 1.18em)';
            det.insertBefore(row, pollen);
            for (const unit of [...pending]) {{
              row.append(unit);
              if (unit.getBoundingClientRect().right <= row.getBoundingClientRect().right) {{
                pending.splice(pending.indexOf(unit), 1);
              }} else {{
                unit.remove();
              }}
            }}
            if (!row.childElementCount) {{
              row.style.clear = 'both';
              row.append(pending.shift());
            }}
          }}
        }}

        const range = document.createRange();
        const fits = () => {{
          const panel = det.getBoundingClientRect();
          const sunTop = document.querySelector('.sun-bar').getBoundingClientRect().top;
          for (const row of det.children) {{
            range.selectNodeContents(row);
            for (const r of range.getClientRects()) {{
              if (!r.width || !r.height) continue;
              if (r.right > panel.right + 1 || r.bottom > sunTop + 1) return false;
            }}
          }}
          const limit = document.querySelector('.mzk')?.getBoundingClientRect().top ?? 600;
          if (document.querySelector('.days').clientHeight < 134) return false;
          return [...document.querySelectorAll('.days, .dcol > *')]
            .every(el => el.getBoundingClientRect().bottom <= limit + 1);
        }};
        const fontSizes = [16, 15, 14, 13, 12, 11];
        for (const size of fontSizes) {{
          det.style.fontSize = size + 'px';
          layoutMetrics();
          if (fits()) break;
          det.style.removeProperty('font-size');
          layoutMetrics();
        }}
        {READING_LAYOUT}
        for(const label of document.querySelectorAll('.ddesc')) {{
          const width=label.closest('.dcol').clientWidth-4;
          const range=document.createRange();range.selectNodeContents(label);
          const ink=range.getBoundingClientRect().width;
          if(ink>width && width>0)label.style.transform='scaleX('+(width/ink)+')';
        }}
        fitHero(hero, {int(wmo) if wmo is not None else -1});
        const mzk = document.querySelector('.mzk');
        if (!mzk) return;
        const closure = mzk.querySelector('.closure');
        if (closure) {{
          for (let size=31; size>=14; size--) {{
            closure.style.fontSize=size+'px';
            if (closure.scrollWidth<=closure.clientWidth && closure.scrollHeight<=closure.clientHeight) break;
          }}
          return;
        }}
        const originals = [...mzk.querySelectorAll('.mzk-stop')];
        if (originals.length === 1 && mzk.children.length === 1) {{
          const old = originals[0];
          const trips = [...old.querySelectorAll('.mzk-trip')];
          const routes = new Set(trips.map(t => t.querySelector('.badge').textContent+'|'+
            (t.querySelector('.mzk-direction')?.textContent || '')));
          if (trips.length && !old.hasAttribute('data-missing') &&
              (routes.size > 1 || trips.length === 1 || old.hasAttribute('data-partial'))) {{
            const bar = old.cloneNode(true);
            bar.className = 'mzk-stop express';
            bar.querySelector('template')?.remove();
            const origin = bar.querySelector('.mzk-heading');
            origin.className = 'origin';
            const name = origin.querySelector('b');
            name.textContent = name.textContent.split(' (')[0];
            if (name.textContent.includes(' - ')) {{
              const parts = name.textContent.split(' - ');
              name.replaceChildren(parts[0],document.createElement('br'),'– '+parts[1]);
            }}
            for (const ride of bar.querySelectorAll('.mzk-trip')) {{
              ride.className = 'ride';
              const badge = ride.querySelector('.badge');
              badge.classList.replace('badge','route-num');
              const dest = ride.querySelector('.mzk-direction') || document.createElement('span');
              dest.className = 'dest';
              dest.textContent = '→ '+ride.dataset.destination;
              ride.append(dest);
            }}
            old.replaceWith(bar);
            for (let size=33;size>=17;size--) {{
              bar.style.fontSize = size+'px';
              if (bar.scrollWidth<=bar.clientWidth && bar.scrollHeight<=bar.clientHeight) return;
            }}
            bar.classList.add("stacked");
            for (let size=23;size>=17;size--) {{
              bar.style.fontSize = size+"px";
              if (bar.scrollWidth<=bar.clientWidth && bar.scrollHeight<=bar.clientHeight) return;
            }}
            bar.replaceWith(old);
          }}
        }}
        const tight = originals.length === 3;
        mzk.classList.toggle('tight', tight);
        mzk.classList.toggle('wide', originals.length === 1);
        const boards = [];
        for (const old of originals) {{
          const template = old.querySelector('template');
          if (!template) {{ old.style.flex = "1 1 "+(tight ? 290 : 380)+"px"; continue; }}
          const card = template.content.firstElementChild.cloneNode(true);
          const times = card.querySelector('.departures');
          if (tight && card.classList.contains('single') && times.querySelectorAll('b').length === 2)
            times.classList.add('stack');
          old.replaceWith(card);
          boards.push({{old, card}});
        }}
        // Reserve intrinsic space for long destinations before sharing spare width.
        for (const {{card}} of boards) card.style.flex = '0 0 max-content';
        const minWidths = boards.map(({{card}}) => card.offsetWidth);
        boards.forEach(({{card}}, i) => {{
          card.style.flex = '1 1 '+Math.round(minWidths[i]*0.55 + 0.45*760/originals.length)+'px';
        }});
        const overflow = e => e.scrollWidth > e.clientWidth || e.scrollHeight > e.clientHeight;
        for (const {{card,old}} of boards) {{
          const times = [...card.querySelectorAll('.departures')];
          const mixed = card.classList.contains('mixed');
          const max = mixed ? 17 : times[0].classList.contains('stack') ? 17 :
                      tight ? 23 : originals.length === 1 ? 32 : 29;
          for (let size=max; size>=12; size--) {{
            for (const t of times) t.style.fontSize=size+'px';
            if (!overflow(card)) break;
          }}
          if (tight && !mixed && (overflow(card) || times[0].querySelectorAll("b").length>2 && parseInt(times[0].style.fontSize)<15)) {{
            card.classList.add("compact");
            times[0].classList.remove("stack");
            for (let size=17; size>=12; size--) {{
              times[0].style.fontSize=size+"px";
              if (!overflow(card)) break;
            }}
          }}
          if (overflow(card) && mixed) {{
            card.classList.add("dense");
            card.querySelector("strong br")?.replaceWith(" ");
            for (let size=13; size>=11; size--) {{
              for (const t of times) t.style.fontSize=size+"px";
              if (!overflow(card)) break;
            }}
          }}
          if (overflow(card)) {{
            old.style.flex=card.style.flex;
            card.replaceWith(old);
          }}
        }}
        const groups = mzk.querySelectorAll('.mzk-stop:not(.board)');
        for (const column of groups) {{
          if (!column.isConnected) continue;
          if (column.classList.contains('mzk-sparse') &&
              (column.scrollHeight > column.clientHeight ||
               column.querySelector('.mzk-heading b').scrollWidth > column.querySelector('.mzk-heading b').clientWidth ||
               [...column.querySelectorAll('.mzk-direction')].some(item => item.scrollWidth > item.clientWidth))) {{
            column.classList.remove('mzk-sparse');
          }}
          const limit = column.clientHeight;
          if (column.scrollHeight <= limit) continue;
          const directions = [...column.querySelectorAll('.mzk-direction')];
          const full = directions.map(direction => direction.textContent);
          const longest = Math.max(0, ...full.map(name => name.length));
          for (let max = longest - 1; max >= 7 && column.scrollHeight > limit; --max) {{
            for (const [i, direction] of directions.entries()) {{
              direction.textContent = full[i].length <= max ? full[i] : full[i].slice(0, max - 1).trimEnd() + '…';
            }}
          }}
          if (column.scrollHeight <= limit) {{
            for (const [i, direction] of directions.entries()) {{
              const short = direction.textContent;
              direction.textContent = full[i];
              if (column.scrollHeight > limit) direction.textContent = short;
            }}
            continue;
          }}
          const trips = [...column.querySelectorAll('.mzk-trip')];
          if (!trips.length) continue;
          const more = document.createElement('span');
          column.append(more);
          let hidden = 0;
          while (column.scrollHeight > limit && trips.length) {{
            trips.pop().remove();
            more.textContent = ' +' + (++hidden);
          }}
          for (const [i, direction] of directions.entries()) {{
            if (!direction.isConnected) continue;
            const short = direction.textContent;
            direction.textContent = full[i];
            if (column.scrollHeight > limit) direction.textContent = short;
          }}
        }}
        for (const column of groups) {{
          if (!column.isConnected) continue;
          const heading = column.querySelector('.mzk-heading');
          const body = document.createRange();
          body.selectNodeContents(column);
          body.setStartAfter(heading);
          column.classList.toggle('mzk-one-row', body.getBoundingClientRect().height <= 16);
        }}
      }});
    }})();
    </script></body></html>"""
    with open("dashboard.html", "w", encoding="utf-8") as f:
        f.write(html)

def render_png(output="weather.png"):
    """Render a verified 800x600 image with bounded browser lifetime and heap."""
    browser = os.getenv("CHROMIUM_BIN") or next(
        (path for name in ("google-chrome", "chromium", "chromium-browser")
         if (path := shutil.which(name))), None)
    if browser is None:
        raise RuntimeError("Brak Chromium lub Chrome")
    dashboard = Path("dashboard.html").resolve().as_uri()
    output_path = Path(output).resolve()
    with TemporaryDirectory(dir=".") as scratch:
        raw = Path(scratch, "raw.png").resolve()
        pending = Path(scratch, "weather.png").resolve()
        cmd = [
            browser, "--headless", "--no-sandbox", "--disable-gpu",
            "--disable-dev-shm-usage", "--disable-extensions",
            "--disable-background-networking", "--disable-default-apps",
            "--no-first-run", "--no-default-browser-check",
            "--renderer-process-limit=1", "--js-flags=--max-old-space-size=128",
            "--hide-scrollbars", "--window-size=800,600",
            f"--screenshot={raw}", dashboard,
        ]
        try:
            subprocess.run(cmd, check=True, timeout=45,
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("Chromium przekroczył limit 45 sekund") from exc
        if not raw.is_file() or raw.stat().st_size > 8 * 1024 * 1024:
            raise ValueError("Brak PNG z Chromium albo plik przekracza 8 MiB")
        with Image.open(raw) as image:
            image.load()
            if image.size != (800, 600):
                raise ValueError(f"Nieprawidłowy wymiar obrazu: {image.size}")
            gray = image.convert("L")
            quantized = gray.point([round(i/17)*17 for i in range(256)])
            if quantized.getextrema()[1] - quantized.getextrema()[0] < 85:
                raise ValueError("Pusta plansza lub zbyt niski kontrast")
            quantized.save(pending, format="PNG", optimize=True)
            quantized.close()
            gray.close()
        with Image.open(pending) as saved:
            saved.verify()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        pending.replace(output_path)


if __name__ == "__main__":
    build_html()
    render_png()
    print("Gotowe!")
