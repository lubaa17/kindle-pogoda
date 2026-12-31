import re
import json
import os
from pathlib import Path
import math
import datetime
import time
from calendar import monthrange
from zoneinfo import ZoneInfo
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
try:
    import ephem
except ImportError:
    ephem = None
from bs4 import BeautifulSoup

CITY_NAME = "GRUDZIĄDZ, Strzemięcin"
LAT = 53.4578
LON = 18.7556
TIMEZONE = "Europe/Warsaw"

DEFAULT_SALON = ("—", "—")
DEFAULT_SYPIALNIA = ("—", "—")
DEFAULT_DZIECKO = ("—", "—")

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
UTC = datetime.timezone.utc
TZ = ZoneInfo(TIMEZONE)

def number(value):
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except (ValueError, TypeError):
        return None

def stamp(value, tz=UTC):
    d = datetime.datetime.fromisoformat(value.replace('Z', '+00:00'))
    return d.replace(tzinfo=tz) if d.tzinfo is None else d

# Współdzielona sesja GET z ograniczonymi ponowieniami i rozmiarem odpowiedzi.
HTTP = requests.Session()
HTTP.headers.update({"User-Agent": "KindleWeatherStation/2.0 (+https://github.com/lubaa17/kindle-pogoda)"})
_RETRY = Retry(
    total=2, connect=2, read=0, status=2, backoff_factor=0.6,
    status_forcelist=(429, 500, 502, 503, 504),
    allowed_methods=frozenset(("GET",)),
    respect_retry_after_header=True, raise_on_status=False,
)
HTTP.mount("https://", HTTPAdapter(max_retries=_RETRY, pool_connections=4, pool_maxsize=4))
HTTP.mount("http://", HTTPAdapter(max_retries=_RETRY, pool_connections=2, pool_maxsize=2))
MAX_JSON_BYTES = 5 * 1024 * 1024

def get_json(url, **kwargs):
    kwargs.setdefault("timeout", (5, 15))
    kwargs.setdefault("stream", True)
    # Retry także po zerwaniu połączenia w trakcie odczytu odpowiedzi.
    for attempt in range(3):
        try:
            with HTTP.get(url, **kwargs) as response:
                response.raise_for_status()
                declared = response.headers.get("Content-Length")
                if declared and int(declared) > MAX_JSON_BYTES:
                    raise ValueError(f"Odpowiedź API jest za duża ({declared} B)")
                chunks, size = [], 0
                for chunk in response.iter_content(chunk_size=65536):
                    if not chunk:
                        continue
                    size += len(chunk)
                    if size > MAX_JSON_BYTES:
                        raise ValueError(f"Odpowiedź API przekroczyła limit {MAX_JSON_BYTES} B")
                    chunks.append(chunk)
                return json.loads(b"".join(chunks))
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError,
                requests.exceptions.ChunkedEncodingError):
            if attempt >= 2:
                raise
            time.sleep(0.5 * (2 ** attempt))


from weather_symbols import om_context, met_context

def met_to_wmo(sym):
    s = str(sym or '').split('_')[0]
    if 'thunder' in s: return 95
    if 'sleet' in s: return 68
    if 'snow' in s: return 86 if 'heavy' in s and 'showers' in s else 85 if 'showers' in s else 75 if 'heavy' in s else 71 if 'light' in s else 73
    if 'rain' in s: return 82 if 'heavy' in s and 'showers' in s else 80 if 'showers' in s else 65 if 'heavy' in s else 61 if 'light' in s else 63
    return {'clearsky':0,'fair':1,'partlycloudy':2,'cloudy':3,'fog':45}.get(s)

CURRENT = ('temperature_2m','relative_humidity_2m','apparent_temperature','weather_code','pressure_msl','wind_speed_10m','wind_direction_10m')
HOURLY = ('temperature_2m','weather_code','precipitation','precipitation_probability','pressure_msl','cloud_cover','visibility','uv_index','dew_point_2m')
DAILY = ('weather_code','temperature_2m_max','temperature_2m_min','sunrise','sunset','precipitation_sum','precipitation_probability_max')
FORECAST_FIELDS = tuple(field for field in DAILY if field not in ('sunrise', 'sunset'))

RAIN_CODES = (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82)
SNOW_CODES = (71, 73, 75, 77, 85, 86)
HAIL_CODES = (96, 99)
FROZEN_CODES = set(SNOW_CODES + HAIL_CODES + (56, 57, 66, 67, 68))

# Daily WMO weather_code counts (dry, rain, snow/ice), ERA5 via Open-Meteo
# archive, 2016-01-01 to 2025-12-31, local dates in Europe/Warsaw.
MONTHLY_BASELINE_LOCATION = (53.4578, 18.7556, 'Europe/Warsaw')
MONTHLY_BASELINE = (
    (118, 80, 112), (116, 101, 66), (155, 115, 40), (138, 153, 9),
    (143, 166, 1), (129, 171, 0), (96, 214, 0), (133, 177, 0),
    (156, 144, 0), (129, 180, 1), (147, 120, 33), (130, 112, 68),
)
MONTH_FORECAST_DAYS = 16


def condition_counts(codes):
    counts = [0, 0, 0]
    for code in codes:
        if code in FROZEN_CODES:
            counts[2] += 1
        elif code in RAIN_CODES or code in (95, 97):
            counts[1] += 1
        elif code in (0, 1, 2, 3, 45, 48):
            counts[0] += 1
        else:
            return None
    return tuple(counts)


def month_conditions(today, codes_by_date):
    days_in_month = monthrange(today.year, today.month)[1]
    last_forecast_day = min(days_in_month, today.day + MONTH_FORECAST_DAYS - 1)
    codes = (codes_by_date.get(today.replace(day=day).isoformat()) for day in range(1, last_forecast_day + 1))
    counts = condition_counts(codes)
    if counts is None:
        return None
    estimated_days = days_in_month - last_forecast_day
    if not estimated_days:
        return counts, 0
    if (LAT, LON, TIMEZONE) != MONTHLY_BASELINE_LOCATION:
        return None

    baseline = MONTHLY_BASELINE[today.month - 1]
    shares = [divmod(estimated_days * count, sum(baseline)) for count in baseline]
    shares_left = estimated_days - sum(whole for whole, _ in shares)
    largest_remainders = sorted(range(3), key=lambda i: shares[i][1], reverse=True)
    return tuple(count + shares[i][0] + (i in largest_remainders[:shares_left])
                 for i, count in enumerate(counts)), estimated_days


def fetch_daily_forecast(today, *, monthly=True):
    try:
        return get_json('https://api.open-meteo.com/v1/forecast', params={
            'latitude': LAT, 'longitude': LON, 'timezone': TIMEZONE,
            'daily': ','.join(FORECAST_FIELDS),
            'past_days': today.day - 1 if monthly else 0,
            'forecast_days': MONTH_FORECAST_DAYS if monthly else 8,
        })['daily']
    except (requests.RequestException, KeyError, TypeError, ValueError) as e:
        print(f'Prognoza dzienna Open-Meteo: {e}')
        return {}


def fill_daily(target, source, today, *, replace=False):
    indices = {day: index for index, day in enumerate(source.get('time') or [])}
    for offset in range(8):
        day = (today + datetime.timedelta(days=offset)).isoformat()
        if day not in indices:
            continue
        for field in FORECAST_FIELDS:
            value = number(nth(source.get(field) or (), indices[day]))
            if value is not None and (replace or target[field][offset] is None):
                if field == 'weather_code' and field in target and 'context' in target and target[field][offset] != value:
                    target['context'][offset] = None
                target[field][offset] = value


def blank(now):
    base = now.astimezone(UTC).replace(minute=0,second=0,microsecond=0)
    return {'_offset':0,'current':dict.fromkeys(CURRENT),'hourly':{**{k:[None]*12 for k in HOURLY},'time':[(base+datetime.timedelta(hours=i)).astimezone(TZ).isoformat() for i in range(12)]},'daily':{k:[None]*8 for k in DAILY},'source':'—','temperature_source':'—','pressure_previous':None}

def solar_panel(now):
    """Local solar geometry. Use apparent sunrise and geometric twilight."""
    if ephem is None:
        return {}
    obs = ephem.Observer()
    obs.lat, obs.lon = str(LAT), str(LON)
    def crossing(day, rising, angle=None):
        obs.date = datetime.datetime.combine(day, datetime.time(), TZ).astimezone(UTC).replace(tzinfo=None)
        obs.pressure = 1010 if angle is None else 0
        obs.horizon = str(angle or 0)
        fn = obs.next_rising if rising else obs.next_setting
        return fn(ephem.Sun(), use_center=angle is not None).datetime().replace(tzinfo=UTC).astimezone(TZ)
    day = now.date()
    yesterday = day - datetime.timedelta(days=1)
    rise, setting = crossing(day, True), crossing(day, False)
    prev = crossing(yesterday, False) - crossing(yesterday, True)
    delta = round((setting - rise - prev).total_seconds())
    panel = dict(daylight=rise <= now < setting, tomorrow=now >= setting,
                 change=delta, rise=rise, setting=setting,
                 dawn=crossing(day, True, -6), dusk=crossing(day, False, -6),
                 golden=crossing(day, False, 6), blue=crossing(day, False, -4))
    return panel


def adaptive_forecast(now, c, h, times, idx):
    def value(key, i):
        return number(nth(h.get(key) or (), i)) if 0 <= i < len(times) else None
    data = {}
    for key, name, maximum in [('wind_gusts_10m','gust',400),
                               ('shortwave_radiation_instant','watts',1600),
                               ('snow_depth','depth',20)]:
        v = number(c.get(key))
        if v is not None and 0 <= v <= maximum:
            data[name] = v
    # Compare like with like, never a balcony reading with an older grid cell.
    a,b = value('temperature_2m', idx), value('temperature_2m', idx-3)
    if a is not None and b is not None and times[idx]-times[idx-3] == datetime.timedelta(hours=3):
        data['trend'] = a-b
    for d in (0,1):
        day = now.date()+datetime.timedelta(days=d)
        start = datetime.datetime.combine(day, datetime.time(), TZ)
        stop = start + datetime.timedelta(days=1)
        hours = int((stop.timestamp()-start.timestamp())/3600)
        ids = [i for i,t in enumerate(times) if start < t <= stop]
        seconds = [value('sunshine_duration',i) for i in ids]
        if len(set(times[i] for i in ids)) == hours and all(v is not None and 0 <= v <= 3600 for v in seconds):
            data['sun'+str(d)] = round(sum(seconds)/60)
    snow = [value('snowfall',idx+i) for i in range(1,6)]
    if all(v is not None and v >= 0 for v in snow):
        data['snow'] = sum(snow)
    # Haurwitz clear-sky GHI approximation at the model timestamp.
    if ephem and 'watts' in data:
        obs = ephem.Observer()
        obs.lat,obs.lon,obs.pressure = str(LAT),str(LON),0
        obs.date = stamp(c['time']).astimezone(UTC).replace(tzinfo=None)
        cosine = math.sin(float(ephem.Sun(obs).alt))
        if cosine >= 0.12:
            reference = 1098*cosine*math.exp(-0.059/cosine)
            data['ratio'] = round(100*data['watts']/reference)
    return data


def adaptive_notice(now, solar, data, hourly, temperature, dew, wind, code, visibility):
    """One optional line, in priority order. Do not infer safety from absent data."""
    if code in (95,96,97,99):
        return ('Burza', 'Możliwy grad' if code in (96,99) else 'Możliwe silne porywy')
    if data.get('snow',0) >= .1:
        return ('Świeży śnieg w 5 h', f"{data['snow']:.1f} cm".replace('.',','))
    if (None not in (temperature,dew,wind) and -15 <= temperature <= 2 and
            0 <= temperature-dew <= 2 and wind <= 12 and code in (0,1,2,45,48)
            and (solar.get('daylight') is False or now.hour < 9)):
        return ('Możliwy szron na szybach', 'Mgła' if code in (45,48) else '')
    if visibility is not None and visibility < 1000 and code in (45,48):
        for i in range(1,6):
            v = nth(hourly.get('visibility',()),i)
            t = nth(hourly.get('time',()),i)
            if v is None or not t: break
            if v >= 1000:
                return ('Poprawa widoczności', stamp(t).astimezone(TZ).strftime('ok. %H:%M'))
    for i,kind in enumerate(hourly.get('weather_code',())[1:6],1):
        if kind in (95,96,97,99) and nth(hourly.get('time',()),i):
            return ('Możliwa burza', stamp(hourly['time'][i]).astimezone(TZ).strftime('ok. %H:%M'))
    if solar:
        if now < solar['rise']:
            return ('Świt' if now < solar['dawn'] else 'Wschód',
                    (solar['dawn'] if now < solar['dawn'] else solar['rise']).strftime('%H:%M'))
        if solar['golden']-datetime.timedelta(minutes=30) <= now < solar['setting']:
            return ('Złota godzina', f"{solar['golden']:%H:%M}–{solar['setting']:%H:%M}")
        if solar['setting'] <= now < solar['dusk']:
            return ('Niebieska godzina', f"{solar['blue']:%H:%M}–{solar['dusk']:%H:%M}")
        if solar['daylight'] and 'ratio' in data:
            ratio = data['ratio']
            return ('Względem pogodnego nieba (szac.)', f"{ratio}%" + (' · ponuro' if ratio < 20 else ''))
    return None


def rain_label(now, amounts, hourly, code):
    if not amounts or any(v is None or v < 0 for v in amounts):
        return 'Opady 5 h'
    active = code in RAIN_CODES or code in SNOW_CODES or code in (95,96,97,99)
    for i,amount in enumerate(amounts):
        if (amount >= .1) != active:
            t = nth(hourly.get('time',()),i)
            if not t or stamp(t) <= now:
                return 'Opady 5 h' if active else 'Opady w tej godzinie'
            kind = nth(hourly.get('weather_code',()),i)
            name = 'Śnieg' if kind in SNOW_CODES else 'Deszcz' if kind in RAIN_CODES else 'Opady'
            return ('Koniec opadów ok. ' if active else name+' od ok. ') + stamp(t).astimezone(TZ).strftime('%H:%M')
    return 'Opady 5 h'


def open_meteo(now):
    params = {'latitude':LAT,'longitude':LON,'timezone':'UTC','past_days':1,'forecast_days':9,'current':','.join((*CURRENT,'rain','showers','snowfall','is_day','cloud_cover','visibility')),'hourly':','.join((*HOURLY,'rain','showers','snowfall','is_day','relative_humidity_2m')),'wind_speed_unit':'kmh'}
    extended = dict(params, current=params['current']+',shortwave_radiation_instant,wind_gusts_10m,snow_depth',
                    hourly=params['hourly']+',sunshine_duration')
    try:
        j = get_json('https://api.open-meteo.com/v1/forecast', params=extended)
    except requests.HTTPError as error:
        if error.response is None or error.response.status_code != 400: raise
        j = get_json('https://api.open-meteo.com/v1/forecast', params=params)
    out=blank(now); c=j['current']; h=j['hourly']; times=[stamp(t) for t in h['time']]
    if abs((now-stamp(c['time'])).total_seconds())>3600: raise ValueError('Stare dane bieżące')
    out['current']={k:number(c.get(k)) for k in CURRENT}
    base=now.astimezone(UTC).replace(minute=0,second=0,microsecond=0)
    idx=times.index(base)
    for k in HOURLY: out['hourly'][k]=[number(nth(h.get(k,[]),idx+i)) for i in range(12)]
    out['hourly']['precipitation_code'] = [number(nth(h.get('weather_code', []), idx+i-1)) for i in range(12)]
    def context(i):
        # The precipitation variables at i+1 describe the hour beginning at i.
        values = [number(nth(h.get(k, []), i+1)) for k in ('rain','showers','snowfall')]
        return om_context(number(nth(h['weather_code'], i)), *values,
                          number(nth(h.get('is_day', []), i)), number(nth(h.get('cloud_cover', []), i)),
                          number(nth(h.get('visibility', []), i)), number(nth(h.get('relative_humidity_2m', []), i)))
    out['hourly']['context'] = [context(idx+i) for i in range(12)]
    out['hourly']['bar_context'] = [context(idx+i-1) for i in range(12)]
    out['current']['context'] = om_context(out['current']['weather_code'],
        *(number(c.get(k)) for k in ('rain','showers','snowfall','is_day','cloud_cover','visibility','relative_humidity_2m')))
    out['daily']['context'] = [None]*8
    out['pressure_previous']=number(nth(h.get('pressure_msl',[]),idx-3)) if idx>=3 else None
    for d in range(8):
        day=now.date()+datetime.timedelta(days=d)
        ids=[i for i,t in enumerate(times) if t.astimezone(TZ).date()==day]
        # Open-Meteo precipitation is the preceding hour: assign by interval start.
        rainids=[i for i,t in enumerate(times) if (t-datetime.timedelta(hours=1)).astimezone(TZ).date()==day]
        def vals(k,indices): return [number(nth(h.get(k,[]),i)) for i in indices]
        def agg(v,f): return f(v) if v and all(x is not None for x in v) else None
        temps=vals('temperature_2m',ids); codes=vals('weather_code',ids)
        for k,v in [('temperature_2m_max',agg(temps,max)),('temperature_2m_min',agg(temps,min)),('weather_code',agg(codes,max)),('precipitation_sum',agg(vals('precipitation',rainids),sum)),('precipitation_probability_max',agg(vals('precipitation_probability',rainids),max))]: out['daily'][k][d]=v
        dominant = out['daily']['weather_code'][d]
        if dominant in (95, 97):
            i = next(i for i in ids if number(h['weather_code'][i]) == dominant)
            out['daily']['context'][d] = context(i)
    try:
        out['adaptive'] = adaptive_forecast(now,c,h,times,idx)
    except (ValueError,TypeError,KeyError,IndexError) as error:
        print('Dane dodatkowe:', error)
    out['source']=out['temperature_source']='OM'
    return out

def met_weather(now):
    import os
    agent=os.getenv('MET_USER_AGENT') or 'KindleWeatherStation/2.0'
    j=get_json('https://api.met.no/weatherapi/locationforecast/2.0/compact',params={'lat':LAT,'lon':LON},headers={'User-Agent':agent})
    rows={stamp(r['time']):r['data'] for r in j['properties']['timeseries']}
    out=blank(now); base=now.astimezone(UTC).replace(minute=0,second=0,microsecond=0)
    if not rows or min(abs((t-now).total_seconds()) for t in rows)>3600: raise ValueError('Brak aktualnej prognozy MET')
    out['hourly']['context'] = []
    out['daily']['context'] = [None]*8
    for i in range(12):
        r=rows.get(base+datetime.timedelta(hours=i),{}); a=r.get('instant',{}).get('details',{}); n=r.get('next_1_hours',{})
        out['hourly']['context'].append(met_context(n.get('summary', {}).get('symbol_code')))
        for k,v in {'temperature_2m':a.get('air_temperature'),'pressure_msl':a.get('air_pressure_at_sea_level'),'cloud_cover':a.get('cloud_area_fraction'),'weather_code':met_to_wmo(n.get('summary',{}).get('symbol_code')),'precipitation':rows.get(base+datetime.timedelta(hours=i-1),{}).get('next_1_hours',{}).get('details',{}).get('precipitation_amount')}.items(): out['hourly'][k][i]=number(v)
    a=rows[min(rows,key=lambda t:abs((t-now).total_seconds()))].get('instant',{}).get('details',{})
    for k,v in {'temperature_2m':a.get('air_temperature'),'relative_humidity_2m':a.get('relative_humidity'),'pressure_msl':a.get('air_pressure_at_sea_level'),'wind_direction_10m':a.get('wind_from_direction'),'apparent_temperature':a.get('apparent_air_temperature')}.items(): out['current'][k]=number(v)
    speed=number(a.get('wind_speed')); out['current']['wind_speed_10m']=speed*3.6 if speed is not None else None
    out['current']['weather_code']=out['hourly']['weather_code'][0]
    out['current']['context'] = out['hourly']['context'][0]
    prev = rows.get(base-datetime.timedelta(hours=1), {}).get('next_1_hours', {}).get('summary', {}).get('symbol_code')
    out['hourly']['bar_context'] = [met_context(prev)] + out['hourly']['context'][:-1]
    out['hourly']['precipitation_code'] = [met_to_wmo(prev)] + out['hourly']['weather_code'][:-1]
    for d in range(8):
        day=now.date()+datetime.timedelta(days=d); rr=[(t,r) for t,r in sorted(rows.items()) if t.astimezone(TZ).date()==day]
        temps=[number(r.get('instant',{}).get('details',{}).get('air_temperature')) for t,r in rr]; temps=[v for v in temps if v is not None]
        if temps and len(temps)==len(rr) and rr[0][0].astimezone(TZ).hour==0 and rr[-1][0].astimezone(TZ).hour>=18:
            out['daily']['temperature_2m_max'][d]=max(temps); out['daily']['temperature_2m_min'][d]=min(temps)
        symbols = [r.get('next_1_hours', r.get('next_6_hours', {})).get('summary', {}).get('symbol_code') for _,r in rr]
        valid = [(met_to_wmo(symbol), symbol) for symbol in symbols if met_to_wmo(symbol) is not None]
        if valid:
            code, symbol = max(valid, key=lambda pair: pair[0])
            out['daily']['weather_code'][d] = code
            out['daily']['context'][d] = met_context(symbol)
        start=datetime.datetime.combine(day,datetime.time(),TZ).astimezone(UTC); end=datetime.datetime.combine(day+datetime.timedelta(days=1),datetime.time(),TZ).astimezone(UTC); t=start; total=0
        while t<end:
            r=rows.get(t,{}); found=False
            for hours in (1,6,12):
                v=number(r.get(f'next_{hours}_hours',{}).get('details',{}).get('precipitation_amount'))
                if v is not None and t+datetime.timedelta(hours=hours)<=end:
                    total+=v; t+=datetime.timedelta(hours=hours); found=True; break
            if not found: break
        if t==end: out['daily']['precipitation_sum'][d]=total
    out['source']=out['temperature_source']='MET'
    return out

def imgw(now):
    j=get_json('https://danepubliczne.imgw.pl/api/data/meteo/id/253180150')
    if isinstance(j,list): j=j[0]
    if str(j.get('kod_stacji'))!='253180150': raise ValueError('Nieprawidłowa stacja')
    result={}
    for key,field,lo,hi,factor in (
        ('temperature_2m','temperatura_powietrza',-80,60,1),
        ('relative_humidity_2m','wilgotnosc_wzgledna',0,100,1),
        ('wind_speed_10m','wiatr_srednia_predkosc',0,100,3.6),
        ('wind_direction_10m','wiatr_kierunek',0,360,1)):
        try:
            t=stamp(j[field+'_data']); age=(now-t).total_seconds(); v=number(j.get(field))
            if v is not None and lo<=v<=hi and 0<=age<=3600:
                result[key]=(v*factor, 'IMGW'+('*' if age>1800 else ''))
        except (KeyError,ValueError,TypeError): pass
    return result

CACHE=Path(os.getenv('WEATHER_CACHE','weather_cache.json'))
CACHE_MAX_BYTES = 2 * 1024 * 1024

def read_cache(now, max_age=3600):
    try:
        if not CACHE.is_file() or CACHE.stat().st_size > CACHE_MAX_BYTES:
            return None, 0
        j=json.loads(CACHE.read_text(encoding='utf-8'))
        age=(now-stamp(j['saved'])).total_seconds()
        weather=j['weather']
        if 0<=age<=max_age and isinstance(weather,dict):
            return weather, int(age//60)
    except (OSError,ValueError,KeyError,TypeError,OverflowError):
        pass
    return None,0

def save_cache(now,out):
    tmp = None
    try:
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        payload=json.dumps({'saved':now.isoformat(),'weather':out},allow_nan=False,separators=(',',':'))
        if len(payload.encode('utf-8')) > CACHE_MAX_BYTES:
            raise ValueError('Cache przekracza limit 2 MiB')
        tmp=CACHE.with_name(CACHE.name+'.tmp')
        tmp.write_text(payload,encoding='utf-8')
        tmp.replace(CACHE)
    except (OSError,ValueError,TypeError) as e:
        print(f'Cache: {e}')
        if tmp:
            try: tmp.unlink(missing_ok=True)
            except OSError: pass

def fetch_weather(now):
    out=blank(now); live=False
    for provider in (open_meteo,met_weather):
        try:
            candidate=provider(now)
            if candidate['current']['temperature_2m'] is None: raise ValueError('Brak temperatury modelowej')
            out=candidate; live=True; break
        except Exception as e: print(f'{provider.__name__}: {e}')
    if not live:
        old,age=read_cache(now)
        if old:
            # Only current model values; never reuse misaligned forecast arrays.
            out['current']=old['current']; out['source']=out['temperature_source']=f"{old['source']} cache {age}m"
    today = now.astimezone(TZ).date()
    daily = fetch_daily_forecast(today)
    if not daily and any(None in out['daily'][field] for field in FORECAST_FIELDS):
        daily = fetch_daily_forecast(today, monthly=False)
    fill_daily(out['daily'], daily, today, replace=True)
    cached, _ = read_cache(now, max_age=24 * 3600)
    if cached:
        fill_daily(out['daily'], cached.get('forecast_cache', {}), today)
    # Save the original forecast, so reusing cache cannot extend its lifetime.
    if live and daily.get('time'):
        out['forecast_cache'] = daily
        save_cache(now, out)
    elif live and not (cached and cached.get('forecast_cache')):
        out['forecast_cache'] = {field: out['daily'][field] for field in FORECAST_FIELDS}
        out['forecast_cache']['time'] = [(today + datetime.timedelta(days=i)).isoformat() for i in range(8)]
        save_cache(now, out)
    out['parameter_sources']={k:out['source'] for k in CURRENT}
    try:
        for k,(v,source) in imgw(now).items():
            out['current'][k]=v; out['parameter_sources'][k]=source
            if k=='temperature_2m': out['temperature_source']=source
    except Exception as e: print(f'IMGW: {e}')
    for d in range(8):
        try:
            day=now.date()+datetime.timedelta(days=d); obs=ephem.Observer(); obs.lat,obs.lon=str(LAT),str(LON)
            obs.date=datetime.datetime.combine(day,datetime.time(),TZ).astimezone(UTC).replace(tzinfo=None)
            for k,fn in [('sunrise',obs.next_rising),('sunset',obs.next_setting)]: out['daily'][k][d]=fn(ephem.Sun()).datetime().replace(tzinfo=UTC).astimezone(TZ).isoformat()
        except Exception as e: print(f'Słońce: {e}')
    out['month_conditions'] = month_conditions(today, dict(zip(daily.get('time') or [],
                                                              daily.get('weather_code') or [])))
    complete_days = sum(all(out['daily'][field][i] is not None
                            for field in ('temperature_2m_max', 'temperature_2m_min',
                                          'precipitation_sum', 'weather_code')) for i in range(1, 8))
    print(f'Prognoza dzienna: komplet danych dla {complete_days}/7 dni.')
    return out

def gios_air(now):
    # Discover local stations dynamically; do not assume historical sensor IDs.
    root='https://api.gios.gov.pl/pjp-api/v1/rest'
    stations=get_json(root+'/station/findAll',params={'size':500})
    rows=stations.get('Lista stacji pomiarowych',[]) if isinstance(stations,dict) else []
    local=[]
    for row in rows:
        if str(row.get('Nazwa miasta','')).casefold()!='grudziądz': continue
        lat=number(row.get('WGS84 φ N')); lon=number(row.get('WGS84 λ E'))
        if lat is not None and lon is not None:
            local.append(((lat-LAT)**2+((lon-LON)*math.cos(math.radians(LAT)))**2,row))
    for _,row in sorted(local,key=lambda x:x[0]):
        sid=row.get('Identyfikator stacji')
        sensors=get_json(root+'/station/sensors/'+str(sid),params={'size':100})
        for sensor in sensors.get('Lista stanowisk pomiarowych dla podanej stacji',[]):
            if sensor.get('Wskaźnik - kod')!='PM2.5': continue
            try:
                data=get_json(root+'/data/getData/'+str(sensor['Identyfikator stanowiska']),params={'size':24})
            except requests.HTTPError as exc:
                if exc.response is not None and exc.response.status_code == 400:
                    continue  # Manual stations do not publish an hourly feed.
                raise
            for entry in data.get('Lista danych pomiarowych',[]):
                v=number(entry.get('Wartość'))
                try: age=(now-stamp(entry['Data'],TZ)).total_seconds()
                except (KeyError,ValueError,TypeError): continue
                if v is not None and v>=0 and 0<=age<=7200: return v
    return None

# Robocze punkty odniesienia indeksu 100%, nie normy medyczne.
POLLEN_REFERENCE = {'alder': ('Olcha', 100), 'birch': ('Brzoza', 100), 'grass': ('Trawy', 50), 'mugwort': ('Bylica', 30), 'ragweed': ('Ambrozja', 20), 'olive': ('Oliwka', 100)}
def pollen_index(values):
    result=[]
    for key,(name,ref) in POLLEN_REFERENCE.items():
        v=number(values.get(key+'_pollen'))
        if v is not None and math.isfinite(v) and v>0:
            result.append((name,max(1,min(100,round(100*v/ref))),v))
    return sorted(result,key=lambda x:(-x[1],x[0]))

def fetch_air_pollen_biomet(pressure,p_prev,wind_spd,wmo_code):
    label,pm,pollen='Brak danych',None,None
    try:
        j=get_json('https://air-quality-api.open-meteo.com/v1/air-quality',params={'latitude':LAT,'longitude':LON,'current':'pm2_5,alder_pollen,birch_pollen,grass_pollen,mugwort_pollen,ragweed_pollen,olive_pollen','timezone':'UTC'})['current']
        if abs((datetime.datetime.now(UTC)-stamp(j['time'])).total_seconds())>7200: raise ValueError('Stare dane CAMS')
        pm=number(j.get('pm2_5'))
        if pm is not None and pm>=0: label='CAMS PM2.5'
        else: pm=None
        pollen=pollen_index(j)
        if not any(number(j.get(k+'_pollen')) is not None for k in POLLEN_REFERENCE): pollen=None
        print('Pyłki CAMS:',pollen)
    except Exception as e: print(f'CAMS: {e}')
    try:
        measured=gios_air(datetime.datetime.now(UTC))
        if measured is not None: label,pm='GIOŚ PM2.5',measured
    except Exception as e: print(f'GIOŚ: {e}')
    bio='Brak danych'
    if None not in (pressure,p_prev,wind_spd,wmo_code):
        diff=abs(pressure-p_prev)
        bio='Niekorzystny' if wmo_code in (95,96,97,99,65,75,82,86) or diff>=3.5 or wind_spd>=38 else 'Obojętny' if wmo_code in (51,53,55,61,63,71,73,80,81,45,48) or diff>=1.5 or wind_spd>=22 else 'Korzystny'
    return label,pm,pollen,(bio,'')

def dew_point(temperature, humidity):
    """Approximate dew point in Celsius from a colocated temperature and RH."""
    if temperature is None or humidity is None or not -50 <= temperature <= 65 or not 0 < humidity <= 100:
        return None
    ratio = math.log(humidity / 100) + 17.62 * temperature / (243.12 + temperature)
    return 243.12 * ratio / (17.62 - ratio)

def moon_times(now):
    """Return local rise, local set and total time above the horizon today."""
    if ephem is None:
        return None, None, None
    day = now.astimezone(TZ).date()
    start = datetime.datetime.combine(day, datetime.time(), TZ).astimezone(UTC)
    end = datetime.datetime.combine(day + datetime.timedelta(days=1), datetime.time(), TZ).astimezone(UTC)
    observer = ephem.Observer()
    observer.lat, observer.lon = str(LAT), str(LON)
    result = []
    for event in (observer.next_rising, observer.next_setting):
        try:
            moment = event(ephem.Moon(), start=start.replace(tzinfo=None)).datetime()
        except (ephem.AlwaysUpError, ephem.NeverUpError):
            result.append(None)
            continue
        result.append(moment.replace(tzinfo=UTC))
    rise, setting = result
    visible = None
    if rise is not None and setting is not None:
        # If setting comes first, visibility spans both sides of the interval below the horizon.
        if rise <= setting:
            visible = min(setting, end) - min(rise, end)
        else:
            visible = (min(setting, end) - start) + (end - min(rise, end))
    return (rise.astimezone(TZ) if rise is not None and rise < end else None,
            setting.astimezone(TZ) if setting is not None and setting < end else None,
            visible)

def get_astro_and_zodiac(now):
    if ephem is None: return None, False, 'Brak efemeryd', '—', [], '—'
    now_utc = now.astimezone(datetime.timezone.utc)
    obs = ephem.Observer()
    obs.lat, obs.lon, obs.date = str(LAT), str(LON), now_utc.strftime("%Y/%m/%d %H:%M:%S")
    moon = ephem.Moon(obs)
    illum = round(moon.phase)
    prev = ephem.Observer()
    prev.date = (now_utc - datetime.timedelta(hours=12)).strftime("%Y/%m/%d %H:%M:%S")
    from lunar_phases import phase_from_ephem
    name, waxing = phase_from_ephem(now, ephem)
    if name == "Pełnia":
        from lunar_full_moons import full_moon_from_ephem
        name = full_moon_from_ephem(now, ephem)
    phase = f"{name} • {illum}%"

    zodiacs = (((1,20),"Koziorożec","♑"),((2,19),"Wodnik","♒"),((3,21),"Ryby","♓"),((4,20),"Baran","♈"),((5,21),"Byk","♉"),((6,21),"Bliźnięta","♊"),((7,23),"Rak","♋"),((8,23),"Lew","♌"),((9,23),"Panna","♍"),((10,23),"Waga","♎"),((11,22),"Skorpion","♏"),((12,22),"Strzelec","♐"),((12,32),"Koziorożec","♑"))
    z_name, z_sym = next(((n, s) for (m, d), n, s in zodiacs if (now.month, now.day) < (m, d)), ("Koziorożec", "♑"))
    signs = ("Baranie","Byku","Bliźniętach","Raku","Lwie","Pannie","Wadze","Skorpionie","Strzelcu","Koziorożcu","Wodniku","Rybach")
    m_sign = nth(signs, int((math.degrees(ephem.Ecliptic(moon).lon) % 360) // 30), "Baranie")

    retro = []
    for pn, ps, pc in (("Merkury","☿",ephem.Mercury),("Wenus","♀",ephem.Venus),("Mars","♂",ephem.Mars)):
        if ((math.degrees(ephem.Ecliptic(pc(obs)).lon) - math.degrees(ephem.Ecliptic(pc(prev)).lon) + 180) % 360 - 180) < 0:
            retro.append(f"{ps} {pn} (R)")
    return illum, waxing, phase, f"{z_sym} {z_name}", retro, f"☽ w {m_sign}"
def _astro_window(now, predicate, hours=18):
    """Sample local geometry at 10-minute intervals; return first future window."""
    step = datetime.timedelta(minutes=10)
    start = None
    for i in range(hours * 6 + 1):
        t = now + i * step
        if predicate(t):
            if start is None: start = t
        elif start is not None:
            return start, t
    return None  # Do not invent an end beyond the calculation horizon.


def get_aurora_and_events(now, hourly=None):
    evs = []
    hourly = hourly or {}
    cloud_by_hour = {}
    for value, cover in zip(hourly.get("time", ()), hourly.get("cloud_cover", ())):
        if cover is not None:
            cloud_by_hour[stamp(value).astimezone(UTC)] = cover

    def clouds(when):
        hour = when.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
        return cloud_by_hour.get(hour)

    def cloud_note(when):
        cover = clouds(when)
        return " · chmury" if cover is not None and cover >= 75 else ""

    def observer(t):
        o = ephem.Observer(); o.lat, o.lon = str(LAT), str(LON)
        o.date = t.astimezone(datetime.timezone.utc).replace(tzinfo=None)
        return o
    def sun_alt(t): return math.degrees(float(ephem.Sun(observer(t)).alt))
    origin = now.astimezone(UTC)
    dark = _astro_window(origin, lambda t: sun_alt(t) <= -12) if ephem else None
    try:
        rows = get_json("https://services.swpc.noaa.gov/products/noaa-planetary-k-index.json")
        observed = stamp(rows[-1][0])
        age = (now-observed).total_seconds()
        kp = float(rows[-1][1])
        if 0 <= age <= 4*3600 and kp >= 6 and dark:
            evs.append(("Możliwa zorza", f"Kp {kp:.1f} · G{min(5,int(kp)-4)}"+cloud_note(dark[0]),
                        {"observation_start": dark[0], "observation_end": dark[1]}))
    except Exception:
        pass
    if ephem:
        from sky_events import (aurora_forecast, comet_events, geometric_events, iss_events,
                                meteor_events, occultation, ovation_index, solar_wind_context)
        if not evs:
            try:
                evs.extend(aurora_forecast(origin, dark, get_json, stamp, clouds))
            except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
                print(f"Prognoza zorzy: {exc}")
        if evs:
            try:
                event = evs[0]
                start = event[2]["observation_start"] if len(event) == 3 else dark[0]
                index = ovation_index(origin, LAT, LON, get_json, stamp, start)
                print(f"NOAA OVATION, indeks lokalnej komórki siatki: {index}")
                if index is not None and index > 0:
                    evs[0] = (event[0], f"{event[1]} · OV {index}", *event[2:])
            except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
                print(f"OVATION: {exc}")
            try:
                speed, density, bz = solar_wind_context(origin, get_json, stamp)
                print(f"NOAA wiatr słoneczny: {speed} km/s, {density} protonów/cm³, Bz GSM {bz} nT")
            except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
                print(f"NOAA wiatr słoneczny: {exc}")
        try:
            evs.extend(comet_events(now, observer, ephem, clouds))
        except (requests.RequestException, ValueError, RuntimeError) as exc:
            print(f"Komety MPC: {exc}")
        nlc = _astro_window(origin, lambda t: (5,15) <= (t.astimezone(TZ).month,t.astimezone(TZ).day) <= (8,15) and -16 <= sun_alt(t) <= -6)
        if nlc:
            evs.append(("Możliwe obłoki srebrzyste", cloud_note(nlc[0]).removeprefix(" · "),
                        {"observation_start": nlc[0], "observation_end": nlc[1]}))
        from lunar_conjunctions import moon_events
        try:
            for name, label, meta in moon_events(now, LAT, LON, ephem):
                evs.append((name, label+cloud_note(meta["closest_visible"]), meta))
                occultation_event = occultation(name, meta, now, observer, ephem)
                if occultation_event:
                    evs.append(occultation_event)
        except Exception as exc:
            print(f"Astronomia: koniunkcje niedostępne: {exc}")
        evs.extend(meteor_events(now, observer, ephem, clouds))
        try:
            evs.extend(geometric_events(now, LAT, LON, observer, ephem, clouds))
        except (ImportError, ValueError, RuntimeError) as exc:
            print(f"Efemerydy planet i zaćmień: {exc}")
        try:
            evs.extend(iss_events(now, observer, ephem, clouds))
        except (requests.RequestException, ValueError) as exc:
            print(f"ISS: {exc}")
    return evs
