import datetime as dt
import json, math, pathlib, unittest
import ephem
from lunar_conjunctions import moon_events, PLANETS

UTC=dt.timezone.utc
LAT,LON=53.4578,18.7556

def geometry(name,t):
    o=ephem.Observer(); o.lat=str(LAT); o.lon=str(LON); o.elevation=0; o.pressure=0
    o.date=t.astimezone(UTC).replace(tzinfo=None)
    m=ephem.Moon(o); p=getattr(ephem,PLANETS[name])(o); s=ephem.Sun(o)
    return tuple(map(math.degrees,(float(ephem.separation(m,p)),float(m.alt),float(p.alt),float(s.alt))))

def main():
    report={'ephem':ephem.__version__,'events':[],'errors':[]}
    seen=set()
    try:
        start=dt.datetime(2026,11,29,tzinfo=UTC)
        for i in range(124):
            now=start+dt.timedelta(hours=6*i)
            for title,label,meta in moon_events(now,LAT,LON,ephem):
                name=title.split(' + ')[1]; a=meta['observation_start']; b=meta['observation_end']; best=meta['closest_visible']
                key=(name,round(a.timestamp()/60))
                if key in seen: continue
                seen.add(key)
                errors=[]
                if not (a<=best<=b and b>now and a<=now+dt.timedelta(hours=18)): errors.append('invalid timing')
                g=geometry(name,best)
                if abs(g[0]-meta['separation_deg'])>1e-6: errors.append('separation mismatch')
                if g[0]>5.01 or min(g[1:3])<4.99 or g[3]>-5.99: errors.append('geometry outside limits')
                t=a
                while t<b:
                    v=geometry(name,t)
                    if v[0]<g[0]-.001: errors.append('sample closer than reported minimum'); break
                    if v[0]>5.01 or min(v[1:3])<4.99 or v[3]>-5.99: errors.append('invalid interior geometry'); break
                    t+=dt.timedelta(seconds=60)
                report['events'].append({'name':name,'label':label,**meta,'geometry':g,'errors':errors})
                report['errors'].extend(errors)
        if not seen: report['errors'].append('no events found')
    except Exception as e:
        report['errors'].append(repr(e))
    finally:
        pathlib.Path('diagnostic_report').mkdir(exist_ok=True)
        pathlib.Path('diagnostic_report/report.json').write_text(json.dumps(report,default=str,ensure_ascii=False,indent=2),encoding='utf8')
    print('Events:',len(seen),'Errors:',report['errors'])
    return bool(report['errors'])
if __name__=='__main__': raise SystemExit(main())
