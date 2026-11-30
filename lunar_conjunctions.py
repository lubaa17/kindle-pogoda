"""Topocentric Moon–planet approaches; geometric visibility, UTC internally."""
import datetime as dt
import math
from functools import lru_cache

PLANETS = {'Merkury':'Mercury','Wenus':'Venus','Mars':'Mars','Jowisz':'Jupiter','Saturn':'Saturn','Uran':'Uranus','Neptun':'Neptune'}

def windows(sample, start, end, step=300):
    """Find complete sampled windows and refine transitions to one second."""
    def inside(t):
        sep, moon, planet, sun = sample(t)
        return sep <= 5 and min(moon, planet) >= 5 and sun <= -6
    def boundary(a,b):
        state=inside(a)
        while b-a>1:
            m=(a+b)/2
            if inside(m)==state: a=m
            else: b=m
        return b
    a=start; active=None; result=[]
    while a<end:
        b=min(a+step,end)
        if inside(a)!=inside(b):
            edge=boundary(a,b)
            if inside(b): active=edge
            elif active is not None:
                result.append((active,edge)); active=None
        a=b
    return result

def minimum(sample,a,b,step=300):
    # Refine every sampled local minimum, including window endpoints.
    points=[a]; t=a
    while t<b:
        t=min(t+step,b); points.append(t)
    candidates=[a,b]
    for i in range(1,len(points)-1):
        if sample(points[i])[0]<=min(sample(points[i-1])[0],sample(points[i+1])[0]):
            lo,hi=points[i-1],points[i+1]
            while hi-lo>1:
                x=lo+(hi-lo)/3; y=hi-(hi-lo)/3
                if sample(x)[0]<=sample(y)[0]: hi=y
                else: lo=x
            candidates.append((lo+hi)/2)
    t=min(candidates,key=lambda x:sample(x)[0]); return t,sample(t)[0]

def moon_events(now, lat, lon, ephem):
    if now.utcoffset() is None: raise ValueError('timezone required')
    stamp=now.timestamp()
    @lru_cache(maxsize=20000)
    def bodies(t):
        o=ephem.Observer(); o.lat=str(lat); o.lon=str(lon); o.elevation=0; o.pressure=0
        o.date=dt.datetime.fromtimestamp(t,dt.timezone.utc).replace(tzinfo=None)
        return o,ephem.Moon(o),ephem.Sun(o)
    events=[]
    for name, cls in PLANETS.items():
        @lru_cache(maxsize=10000)
        def sample(t):
            o,m,s=bodies(t); p=getattr(ephem,cls)(o)
            return tuple(map(math.degrees,(float(ephem.separation(m,p)),float(m.alt),float(p.alt),float(s.alt))))
        for a,b in windows(sample,stamp-86400,stamp+172800):
            if b<=stamp or a>stamp+64800: continue
            best,sep=minimum(sample,a,b)
            def utc(t): return dt.datetime.fromtimestamp(t,dt.timezone.utc)
            meta={'observation_start':utc(a),'observation_end':utc(b),'closest_visible':utc(best),'separation_deg':sep,'optical':name in ('Uran','Neptun')}
            label=f'{sep:.1f}°'.replace('.',',')+(' · optyka' if meta['optical'] else '')
            events.append((f'Księżyc + {name}',label,meta)); break
    return sorted(events,key=lambda e:(e[2]['observation_start']>now,e[2]['separation_deg']))
