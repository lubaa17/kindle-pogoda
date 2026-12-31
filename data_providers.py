import re
import json
import os
from pathlib import Path
import math
import datetime
import time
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

# Jedna współdzielona sesja: ograniczona liczba połączeń i ponowienia GET.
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
    # Retry także po zerwaniu połączenia podczas odczytu strumienia.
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


def met_to_wmo(sym):
    s = str(sym or '').split('_')[0]
    if 'thunder' in s: return 95
    if 'sleet' in s: return 68
    if 'snow' in s: return 86 if 'heavy' in s and 'showers' in s else 85 if 'showers' in s else 75 if 'heavy' in s else 71 if 'light' in s else 73
    if 'rain' in s: return 82 if 'heavy' in s and 'showers' in s else 80 if 'showers' in s else 65 if 'heavy' in s else 61 if 'light' in s else 63
    return {'clearsky':0,'fair':1,'partlycloudy':2,'cloudy':3,'fog':45}.get(s)

CURRENT = ('temperature_2m','relative_humidity_2m','apparent_temperature','weather_code','pressure_msl','wind_speed_10m','wind_direction_10m')
HOURLY = ('temperature_2m','weather_code','precipitation','precipitation_probability','pressure_msl','cloud_cover')
DAILY = ('weather_code','temperature_2m_max','temperature_2m_min','sunrise','sunset','precipitation_sum','precipitation_probability_max')

def blank(now):
    base = now.astimezone(UTC).replace(minute=0,second=0,microsecond=0)
    return {'_offset':0,'current':dict.fromkeys(CURRENT),'hourly':{**{k:[None]*12 for k in HOURLY},'time':[(base+datetime.timedelta(hours=i)).astimezone(TZ).isoformat() for i in range(12)]},'daily':{k:[None]*7 for k in DAILY},'source':'—','temperature_source':'—','pressure_previous':None}

def open_meteo(now):
    j=get_json('https://api.open-meteo.com/v1/forecast',params={'latitude':LAT,'longitude':LON,'timezone':'UTC','past_days':1,'forecast_days':9,'current':','.join(CURRENT),'hourly':','.join(HOURLY),'wind_speed_unit':'kmh'})
    out=blank(now); c=j['current']; h=j['hourly']; times=[stamp(t) for t in h['time']]
    if abs((now-stamp(c['time'])).total_seconds())>3600: raise ValueError('Stare dane bieżące')
    out['current']={k:number(c.get(k)) for k in CURRENT}
    base=now.astimezone(UTC).replace(minute=0,second=0,microsecond=0)
    idx=times.index(base)
    for k in HOURLY: out['hourly'][k]=[number(nth(h.get(k,[]),idx+i)) for i in range(12)]
    out['pressure_previous']=number(nth(h.get('pressure_msl',[]),idx-3)) if idx>=3 else None
    for d in range(7):
        day=now.date()+datetime.timedelta(days=d)
        ids=[i for i,t in enumerate(times) if t.astimezone(TZ).date()==day]
        # Open-Meteo precipitation is the preceding hour: assign by interval start.
        rainids=[i for i,t in enumerate(times) if (t-datetime.timedelta(hours=1)).astimezone(TZ).date()==day]
        def vals(k,indices): return [number(nth(h.get(k,[]),i)) for i in indices]
        def agg(v,f): return f(v) if v and all(x is not None for x in v) else None
        temps=vals('temperature_2m',ids); codes=vals('weather_code',ids)
        for k,v in [('temperature_2m_max',agg(temps,max)),('temperature_2m_min',agg(temps,min)),('weather_code',agg(codes,max)),('precipitation_sum',agg(vals('precipitation',rainids),sum)),('precipitation_probability_max',agg(vals('precipitation_probability',rainids),max))]: out['daily'][k][d]=v
    out['source']=out['temperature_source']='OM'
    return out

def met_weather(now):
    import os
    agent=os.getenv('MET_USER_AGENT') or 'KindleWeatherStation/2.0'
    j=get_json('https://api.met.no/weatherapi/locationforecast/2.0/compact',params={'lat':LAT,'lon':LON},headers={'User-Agent':agent})
    rows={stamp(r['time']):r['data'] for r in j['properties']['timeseries']}
    out=blank(now); base=now.astimezone(UTC).replace(minute=0,second=0,microsecond=0)
    if not rows or min(abs((t-now).total_seconds()) for t in rows)>3600: raise ValueError('Brak aktualnej prognozy MET')
    for i in range(12):
        r=rows.get(base+datetime.timedelta(hours=i),{}); a=r.get('instant',{}).get('details',{}); n=r.get('next_1_hours',{})
        for k,v in {'temperature_2m':a.get('air_temperature'),'pressure_msl':a.get('air_pressure_at_sea_level'),'cloud_cover':a.get('cloud_area_fraction'),'weather_code':met_to_wmo(n.get('summary',{}).get('symbol_code')),'precipitation':rows.get(base+datetime.timedelta(hours=i-1),{}).get('next_1_hours',{}).get('details',{}).get('precipitation_amount')}.items(): out['hourly'][k][i]=number(v)
    a=rows[min(rows,key=lambda t:abs((t-now).total_seconds()))].get('instant',{}).get('details',{})
    for k,v in {'temperature_2m':a.get('air_temperature'),'relative_humidity_2m':a.get('relative_humidity'),'pressure_msl':a.get('air_pressure_at_sea_level'),'wind_direction_10m':a.get('wind_from_direction'),'apparent_temperature':a.get('apparent_air_temperature')}.items(): out['current'][k]=number(v)
    speed=number(a.get('wind_speed')); out['current']['wind_speed_10m']=speed*3.6 if speed is not None else None
    out['current']['weather_code']=out['hourly']['weather_code'][0]
    for d in range(7):
        day=now.date()+datetime.timedelta(days=d); rr=[(t,r) for t,r in sorted(rows.items()) if t.astimezone(TZ).date()==day]
        temps=[number(r.get('instant',{}).get('details',{}).get('air_temperature')) for t,r in rr]; temps=[v for v in temps if v is not None]
        if temps and len(temps)==len(rr) and rr[0][0].astimezone(TZ).hour==0 and rr[-1][0].astimezone(TZ).hour>=18:
            out['daily']['temperature_2m_max'][d]=max(temps); out['daily']['temperature_2m_min'][d]=min(temps)
        codes=[met_to_wmo(r.get('next_1_hours',r.get('next_6_hours',{})).get('summary',{}).get('symbol_code')) for t,r in rr]; codes=[v for v in codes if v is not None]
        if codes: out['daily']['weather_code'][d]=max(codes)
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
CACHE_MAX_BYTES = 1024 * 1024

def read_cache(now):
    try:
        if not CACHE.is_file() or CACHE.stat().st_size > CACHE_MAX_BYTES:
            return None, 0
        j=json.loads(CACHE.read_text(encoding='utf-8'))
        age=(now-stamp(j['saved'])).total_seconds()
        weather=j['weather']
        if 0<=age<=3*3600 and isinstance(weather,dict) and isinstance(weather.get('current'),dict):
            if all(k in weather['current'] for k in CURRENT):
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
            raise ValueError('Cache przekracza limit 1 MiB')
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
    if live: save_cache(now,out)
    else:
        old,age=read_cache(now)
        if old:
            # Only current model values; never reuse misaligned forecast arrays.
            out['current']=old['current']; out['source']=out['temperature_source']=f"{old['source']} {age}m"
    out['parameter_sources']={k:out['source'] for k in CURRENT}
    try:
        for k,(v,source) in imgw(now).items():
            out['current'][k]=v; out['parameter_sources'][k]=source
            if k=='temperature_2m': out['temperature_source']=source
    except Exception as e: print(f'IMGW: {e}')
    for d in range(7):
        try:
            day=now.date()+datetime.timedelta(days=d); obs=ephem.Observer(); obs.lat,obs.lon=str(LAT),str(LON)
            obs.date=datetime.datetime.combine(day,datetime.time(),TZ).astimezone(UTC).replace(tzinfo=None)
            for k,fn in [('sunrise',obs.next_rising),('sunset',obs.next_setting)]: out['daily'][k][d]=fn(ephem.Sun()).datetime().replace(tzinfo=UTC).astimezone(TZ).isoformat()
        except Exception as e: print(f'Słońce: {e}')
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
            data=get_json(root+'/data/getData/'+str(sensor['Identyfikator stanowiska']),params={'size':24})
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
        bio='Niekorzystny' if wmo_code in (95,96,99,65,75,82,86) or diff>=3.5 or wind_spd>=38 else 'Obojętny' if wmo_code in (51,53,55,61,63,71,73,80,81,45,48) or diff>=1.5 or wind_spd>=22 else 'Korzystny'
    return label,pm,pollen,(bio,'')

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


def _window_label(now, window):
    start, end = window
    delta = start-now if start > now else end-now
    minutes = max(0, round(delta.total_seconds()/60))
    hours, mins = divmod(minutes, 60)
    parts = ([f'{hours} godz.'] if hours else []) + ([f'{mins} min.'] if mins or not hours else [])
    return ('za ' if start > now else 'poz. ') + ' '.join(parts)


def get_aurora_and_events(now):
    evs = []
    def observer(t):
        o = ephem.Observer(); o.lat, o.lon = str(LAT), str(LON)
        o.date = t.astimezone(datetime.timezone.utc).replace(tzinfo=None)
        return o
    def sun_alt(t): return math.degrees(float(ephem.Sun(observer(t)).alt))
    dark = _astro_window(now, lambda t: sun_alt(t) <= -12) if ephem else None
    try:
        rows = get_json("https://services.swpc.noaa.gov/products/noaa-planetary-k-index.json", timeout=(4, 8))
        stamp = datetime.datetime.fromisoformat(rows[-1][0].replace('Z','+00:00'))
        if stamp.tzinfo is None: stamp = stamp.replace(tzinfo=datetime.timezone.utc)
        age = (now-stamp).total_seconds()
        kp = float(rows[-1][1])
        if 0 <= age <= 4*3600 and kp >= 6 and dark:
            evs.append(("Możliwa zorza", f"Kp {kp:.1f} · ciemność {_window_label(now,dark)}"))
    except Exception:
        pass
    showers = (("Kwadrantydy",(1,1),(1,5),110),("Lirydy",(4,21),(4,24),18),("Perseidy",(8,11),(8,14),100),("Orionidy",(10,20),(10,23),20),("Leonidy",(11,16),(11,19),15),("Geminidy",(12,12),(12,15),120))
    if dark:
        for name, start, end, zhr in showers:
            if start <= (dark[0].month,dark[0].day) <= end:
                evs.append((name, f"ZHR ~{zhr} · {_window_label(now,dark)}"))
    if ephem:
        nlc = _astro_window(now, lambda t: (5,15) <= (t.month,t.day) <= (8,15) and -16 <= sun_alt(t) <= -6)
        if nlc:
            evs.append(("Możliwe obłoki srebrzyste", _window_label(now,nlc)))
        from lunar_conjunctions import moon_events
        try:
            evs.extend(moon_events(now, LAT, LON, ephem))
        except Exception as exc:
            print(f"Astronomia: koniunkcje niedostępne: {exc}")
    return evs
