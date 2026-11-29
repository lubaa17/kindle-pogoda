"""Traditional labels and explicit distance conventions for full moons."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

NAMES = ('Wilcza','Śnieżna','Robacza','Różowa','Kwiatowa','Truskawkowa','Koźlego Księżyca','Jesiotrowa','Kukurydziana','Myśliwych','Bobrza','Zimna')
AU_KM = 149597870.7

def classify_full_moon(full, moons, autumn, seasons, distance_km):
    local = full.astimezone(ZoneInfo('Europe/Warsaw'))
    moons = sorted(set(moons))
    harvest = min(moons, key=lambda t: abs(t-autumn))
    hunter = next(t for t in moons if t > harvest)
    monthly = [t for t in moons if (t.astimezone(local.tzinfo).year,t.astimezone(local.tzinfo).month)==(local.year,local.month)]
    bounds = sorted(seasons)
    start = max(t for t in bounds if t <= full)
    end = min(t for t in bounds if t > full)
    seasonal = [t for t in moons if start <= t < end]
    name = NAMES[local.month-1]
    if full == harvest: name = 'Żniwiarzy'
    elif full == hunter: name = 'Myśliwych'
    blue = (len(monthly)==2 and full==monthly[1]) or (len(seasonal)==4 and full==seasonal[2])
    if blue: name = 'Błękitna'
    prefix = 'Superpełnia' if distance_km <= 360000 else 'Mikropełnia' if distance_km >= 405000 else 'Pełnia'
    if name in ('Żniwiarzy','Myśliwych','Koźlego Księżyca'): return f'{prefix} {name}'
    return f'{name} {prefix.lower()}' if prefix != 'Pełnia' else f'{name} pełnia'

def full_moon_from_ephem(now, ephem):
    def ed(t): return ephem.Date(t.astimezone(timezone.utc).replace(tzinfo=None))
    def dt(t): return t.datetime().replace(tzinfo=timezone.utc)
    date = ed(now)
    full = min((dt(ephem.previous_full_moon(date)),dt(ephem.next_full_moon(date))),key=lambda t:abs(t-now))
    year = full.astimezone(ZoneInfo('Europe/Warsaw')).year
    start = datetime(year-1,11,1,tzinfo=timezone.utc)
    end = datetime(year+1,3,1,tzinfo=timezone.utc)
    moons=[]; cursor=ed(start)
    while True:
        event=ephem.next_full_moon(cursor); t=dt(event)
        if t>=end: break
        moons.append(t); cursor=ed(t+timedelta(seconds=1))
    # Use the same event object from enumeration to avoid floating-point discrepancies.
    full=min(moons,key=lambda t:abs(t-full))
    autumn=dt(ephem.next_equinox(ed(datetime(year,7,1,tzinfo=timezone.utc))))
    seasons=[]
    for y in (year-1,year,year+1):
        for month,fn in ((1,ephem.next_equinox),(4,ephem.next_solstice),(7,ephem.next_equinox),(10,ephem.next_solstice)):
            seasons.append(dt(fn(ed(datetime(y,month,1,tzinfo=timezone.utc)))))
    distance=float(ephem.Moon(ed(full)).earth_distance)*AU_KM
    return classify_full_moon(full,moons,autumn,seasons,distance)
