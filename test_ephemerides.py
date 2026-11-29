"""06A.3.1: independent, read-only Horizons comparison."""
import csv, datetime as dt, itertools, math, pathlib, sys, time
import requests
import ephem

LAT, LON = 53.4578, 18.7556
BODIES = dict(Sun=10, Moon=301, Mercury=199, Venus=299, Mars=499,
              Jupiter=599, Saturn=699, Uranus=799, Neptune=899)
OUT = pathlib.Path('diagnostic_report'); OUT.mkdir(exist_ok=True)
UTC = dt.timezone.utc
START = dt.datetime(2026, 11, 29, tzinfo=UTC)
END = START + dt.timedelta(days=30)
STEP = dt.timedelta(minutes=5)
TIMES = [START+i*STEP for i in range((END-START)//STEP+1)]

def separation(a,b):
    az,alt=map(math.radians,a); bz,blt=map(math.radians,b)
    h=math.sin((alt-blt)/2)**2+math.cos(alt)*math.cos(blt)*math.sin((az-bz)/2)**2
    return math.degrees(2*math.asin(math.sqrt(max(0,min(1,h)))))

def parse(raw):
    block=raw.split('$$SOE')[1].split('$$EOE')[0]
    result={}
    for row in csv.reader(block.strip().splitlines()):
        stamp=dt.datetime.strptime(row[0].strip().removeprefix('A.D. '),'%Y-%b-%d %H:%M').replace(tzinfo=UTC)
        vals=[float(v.strip()) for v in row[1:] if v.strip() and _numeric(v)]
        if len(vals)!=2 or not all(map(math.isfinite,vals)) or stamp in result: raise ValueError(f'Invalid row: {row}')
        result[stamp]=tuple(vals)
    if set(result)!=set(TIMES): raise ValueError('Missing or unexpected timestamps')
    return [result[t] for t in TIMES]

def _numeric(v):
    try: float(v); return True
    except ValueError: return False

def reference(name, code):
    params=dict(format='json', COMMAND=str(code), OBJ_DATA='NO', MAKE_EPHEM='YES', EPHEM_TYPE='OBSERVER', CENTER='coord@399', COORD_TYPE='GEODETIC', SITE_COORD=f'{LON},{LAT},0', START_TIME=START.strftime('%Y-%m-%d %H:%M'), STOP_TIME=END.strftime('%Y-%m-%d %H:%M'), STEP_SIZE='5m', QUANTITIES='4', CSV_FORMAT='YES', APPARENT='AIRLESS', EXTRA_PREC='YES', TIME_DIGITS='MINUTES', TIME_ZONE='+00:00')
    params={k:(v if k=='format' else "'"+v+"'") for k,v in params.items()}
    r=requests.get('https://ssd.jpl.nasa.gov/api/horizons.api',params=params,timeout=(15,180))
    (OUT/f'{name}_raw.json').write_text(r.text,encoding='utf-8'); r.raise_for_status()
    data=r.json()
    if data.get('error'): raise ValueError(data['error'])
    return parse(data['result'])

def local(name):
    o=ephem.Observer(); o.lat=str(LAT); o.lon=str(LON); o.elevation=0; o.pressure=0
    b=getattr(ephem,name)(); result=[]
    for t in TIMES:
        o.date=ephem.Date(t.replace(tzinfo=None)); b.compute(o)
        result.append((math.degrees(float(b.az)),math.degrees(float(b.alt))))
    return result

def windows(mask):
    edges=[]; previous=False
    for i,current in enumerate(mask):
        if current!=previous: edges.append((i,current)); previous=current
    if previous: edges.append((len(mask),False))
    return edges

def minima(s):
    return [i for i in range(1,len(s)-1) if s[i]<=5 and s[i]<s[i-1] and s[i]<=s[i+1]]

def main():
    refs={}; loc={}; failures=[]; lines=[f'PyEphem {ephem.__version__}; UTC {START} – {END}; 5 min; elevation 0 m; airless']
    for name,code in BODIES.items():
        try:
            refs[name]=reference(name,code); loc[name]=local(name)
            err=max(separation(a,b) for a,b in zip(refs[name],loc[name])); lines.append(f'{name}: max position error {err:.6f} deg')
            if err>0.02: failures.append(name+' position')
        except Exception as e: failures.append(name+' unavailable'); lines.append(f'{name}: ERROR {e}')
        time.sleep(1)
    if set(refs)==set(loc)==set(BODIES):
        with (OUT/'pairs.csv').open('w',newline='') as f:
            w=csv.writer(f); w.writerow(['pair','max_sep_error_deg','reference_minima_utc','local_minima_utc','reference_window_edges','local_window_edges','status'])
            for a,b in itertools.combinations([n for n in BODIES if n!='Sun'],2):
                rs=[separation(x,y) for x,y in zip(refs[a],refs[b])]; ls=[separation(x,y) for x,y in zip(loc[a],loc[b])]
                err=max(abs(x-y) for x,y in zip(rs,ls)); rm,lm=minima(rs),minima(ls)
                def edges(data,s): return windows([v<=5 and x[1]>=5 and y[1]>=5 and z[1]<=-6 for v,x,y,z in zip(s,data[a],data[b],data['Sun'])])
                re,le=edges(refs,rs),edges(loc,ls)
                ok=err<=.03 and len(rm)==len(lm) and all(abs(x-y)<=1 for x,y in zip(rm,lm)) and len(re)==len(le) and all(abs(x[0]-y[0])<=1 and x[1]==y[1] for x,y in zip(re,le))
                stamp=lambda i:(START+i*STEP).isoformat()
                w.writerow([a+'-'+b,err,[stamp(i) for i in rm],[stamp(i) for i in lm],[(stamp(i),v) for i,v in re],[(stamp(i),v) for i,v in le],'PASS' if ok else 'REVIEW'])
                if not ok: failures.append(a+'-'+b)
    else: failures.append('Incomplete pair comparison')
    lines+=['RESULT: '+('REVIEW / INCOMPLETE' if failures else 'PASS (sample only)'), 'Issues: '+', '.join(failures), 'Grid-based minima and boundaries; not continuous-time validation. Weather and brightness excluded.']
    report='\n'.join(lines); (OUT/'report.txt').write_text(report,encoding='utf-8'); print(report)
    return bool(failures)

if __name__=='__main__': sys.exit(main())
