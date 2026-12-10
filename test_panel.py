import weather_station as s, data_providers as d, datetime, os, json, html, sys
from pathlib import Path
from zoneinfo import ZoneInfo
from imgw_warnings import Warning
class Fixed(datetime.datetime):
 date_parts = (2026, 9, 26)
 @classmethod
 def now(cls,tz=None): return cls(*cls.date_parts,17,43,tzinfo=tz)
now=Fixed.now(ZoneInfo(s.TIMEZONE)); s.datetime.datetime=Fixed
css=Path('style.css').read_text(); cases=[]
phases=[(0,True,'Nów'),(15,True,'Przybywający sierp'),(50,True,'Pierwsza kwadra'),(85,True,'Garbaty przybywający'),(100,True,'Pełnia'),(100,True,'Pełnia Grzybiarzy'),(100,True,'Superpełnia'),(75,False,'Garbaty ubywający'),(50,False,'Ostatnia kwadra'),(10,False,'Malejący sierp')]
events=[('Zorza polarna','Kp 9 · pozostały 2 godz.'),('Perseidy','ZHR 100'),('Możliwe obłoki srebrzyste','za 1 godz.'),('Księżyc + Jowisz','3,2°'),('ISS','22:15'),('Kometa','22:40')]
zodiacs=['Baran','Byk','Bliźnięta','Rak','Lew','Panna','Waga','Skorpion','Strzelec','Koziorożec','Wodnik','Ryby']
base_device_readings = s.device_readings
def render(label,phase=phases[5],code=99,temp=-12,load=2,z='Lew',custom_events=None,hourly_codes=None,hourly_precipitation=None,full_board=False):
 w=d.blank(now); w.update(source='TEST',temperature_source='TEST',pressure_previous=1000)
 w['current'].update(temperature_2m=temp,apparent_temperature=temp-8,relative_humidity_2m=99,wind_speed_10m=89,wind_direction_10m=225,pressure_msl=987,weather_code=code)
 w['hourly'].update(temperature_2m=[temp+i for i in range(12)],weather_code=[code]*12,precipitation=([0,12,8,4,15,1]*2 if load else [0]*12),precipitation_probability=[100 if load else 0]*12)
 if full_board:
  w['hourly'].update(visibility=[12500]*12, cloud_cover=[100]*12, uv_index=[4.2]*12,
                     dew_point_2m=[-12.1]*12)
  today = now.date()
  first = today.replace(day=1)
  w['month_conditions'] = d.month_conditions(
   today, {(first + datetime.timedelta(days=i)).isoformat(): [3, 61, 99][i % 3]
           for i in range(today.day + d.MONTH_FORECAST_DAYS - 1)})
 w['daily'].update(weather_code=[0,99,75,68,65,45,2,0],temperature_2m_max=[4,-10,-2,3,12,21,30,35],temperature_2m_min=[0,-24,-15,-5,0,8,15,20],precipitation_sum=[0,40,25,12,35,0,0,0] if load else [0]*8,sunrise=['2026-09-26T06:22']*8,sunset=['2026-09-26T18:12']*8)
 if hourly_codes is not None:
  w["hourly"]["weather_code"] = hourly_codes
  w["hourly"]["precipitation_code"] = hourly_codes
 if hourly_precipitation is not None:
  w["hourly"]["precipitation"] = hourly_precipitation
 s.fetch_weather=lambda n:w
 pollen=d.pollen_index({'alder_pollen':120,'birch_pollen':85,'grass_pollen':30,'mugwort_pollen':20,'ragweed_pollen':18,'olive_pollen':5}) if load==2 else []
 s.fetch_air_pollen_biomet=lambda *a:('TEST',150 if load else 5,pollen,('Niekorzystny' if load else 'Korzystny',''))
 i,wa,name=phase;s.get_astro_and_zodiac=lambda n:(i,wa,f'{name} • {i}%','♌ '+z,['☿ Merkury (R)','♀ Wenus (R)','♂ Mars (R)'] if load==2 else [],'☽ w Skorpionie')
 s.get_aurora_and_events=lambda n,hourly=None:custom_events if custom_events is not None else events if load==2 else events[:1] if load==1 else []
 s.departure_board=lambda n: (([( (n,"2","Tarpno"))] if load else [], [(n,"12","Poniatowskiego")] if load else [], []), [False]*3, False)
 s.device_readings = base_device_readings
 s.fetch_warnings = lambda n: []
 if full_board:
  s.fetch_warnings = lambda n: [
    Warning("Burze", 2, n - datetime.timedelta(hours=1), n + datetime.timedelta(hours=3)),
    Warning("Silny wiatr", 1, n + datetime.timedelta(hours=1), n + datetime.timedelta(hours=6)),
  ]
  s.device_readings = lambda n, **kwargs: ({"outdoor": (temp, 99), "living": (27.2, 66),
                                "bedroom": (25.2, 48), "child": (15, 27)}, 8,
                                {"outdoor": (10, None), "living": (3, None),
                                 "bedroom": (None, "low"), "child": (0, None)},
                                {"outdoor", "living", "child"})
  def departures(n):
   def trip(minutes,line,direction):
    return n + datetime.timedelta(minutes=minutes), line, direction
   return ([
    [trip(2,"2","Tarpno"),trip(12,"2","Tarpno")],
    [trip(6,"12","Poniatowskiego"),trip(22,"12","Poniatowskiego")],
    [trip(3,"4","Lipowa"),trip(10,"19","Poniatowskiego"),trip(16,"21","Przychodnie")],
   ],[False]*3,True)
  s.departure_board=departures
 s.DEFAULT_SALON=('24°C','65%') if load else ('—','—');s.DEFAULT_SYPIALNIA=s.DEFAULT_DZIECKO=s.DEFAULT_SALON
 os.environ['KINDLE_BAT']='8' if load==2 else '100';s.build_html()
 page=Path('dashboard.html').read_text().replace('<link rel="stylesheet" href="style.css">','<style>'+css+'</style>')
 assert f'{name} • {i}%' in page and 'data:image/png;base64,' in page and f'{temp}°C' in page
 cases.append([label,page])
if "--ring-preview" in sys.argv:
 from bs4 import BeautifulSoup
 import shutil
 import subprocess
 from tempfile import TemporaryDirectory
 render("Pierścień i odczyty", code=97, full_board=True)
 source = Path("dashboard.html").read_text()
 browser = os.environ.get("CHROMIUM_BIN") or shutil.which("google-chrome") or shutil.which("chromium")
 checks = """
 document.fonts.ready.then(() => {
   const ring = document.querySelector('.week-ring').getBoundingClientRect();
   const metrics = [...document.querySelectorAll('.air-biomet > span')];
   const rows = {};
   for (const item of metrics) {
     const box = item.getBoundingClientRect();
     const y = Math.round(box.top);
     rows[y] = (rows[y] || 0) + 1;
   }
   const text = document.createTreeWalker(document.querySelector('.det'), NodeFilter.SHOW_TEXT);
   const range = document.createRange();
   let collision = false;
   while (text.nextNode()) {
     if (!text.currentNode.textContent.trim() || text.currentNode.parentElement.closest('.week-ring')) continue;
     range.selectNodeContents(text.currentNode);
     for (const box of range.getClientRects()) {
       if (box.left < ring.right && box.right > ring.left && box.top < ring.bottom && box.bottom > ring.top)
         collision = true;
     }
   }
   const output = document.createElement('pre');
   output.id = 'ring-result';
   output.textContent = JSON.stringify({visible:ring.width > 0, collision, rows:Object.values(rows),
     belowNotice:ring.top >= document.querySelector('.weather-notices').getBoundingClientRect().bottom,
     aboveSun:ring.bottom <= document.querySelector('.sun-bar').getBoundingClientRect().top});
   document.body.append(output);
 });
 """
 with TemporaryDirectory(dir=".") as workspace:
  folder = Path(workspace)
  shutil.copyfile("style.css", folder / "style.css")
  for scenario in ("full", "morning", "missing"):
   page = BeautifulSoup(source, "html.parser")
   if scenario == "morning":
    page.select_one(".notice-name").string = "Dolina Dolnej Wisły · susza hydrologiczna"
    page.select(".weather-notice")[1].decompose()
    page.select_one(".pollen-row").decompose()
    page.select_one(".air-biomet > span b").string = "Czyste"
    page.select(".air-biomet > span b")[1].string = "Obojętny"
   if scenario == "missing":
    for el in page.select(".air-biomet > span")[2:]:
     el.decompose()
   check = page.new_tag("script")
   check.string = checks
   page.body.append(check)
   fixture = folder / "ring.html"
   fixture.write_text(str(page))
   result = subprocess.run([browser, "--headless", "--no-sandbox", "--disable-gpu",
       "--window-size=800,600", "--virtual-time-budget=5000", "--dump-dom", fixture.resolve().as_uri()],
       capture_output=True, text=True, check=True, timeout=60)
   report = json.loads(BeautifulSoup(result.stdout, "html.parser").select_one("#ring-result").text)
   assert report["visible"] and report["aboveSun"] and report["belowNotice"] and not report["collision"], (scenario, report)
   assert sum(report["rows"]) == (2 if scenario == "missing" else 6), (scenario, report)
   if scenario == "morning":
    assert report["rows"] == [2, 2, 2], report
   print(scenario, report)
 sys.exit(0)

for p in phases: render('Księżyc: '+p[2],p,load=0)
for c in [0,1,2,3,45,51,61,65,68,71,75,95,99]: render('Pogoda: '+s.wmo_info(c)[0],code=c,temp=40 if c==0 else -35 if c==75 else -12,load=1)
for z in zodiacs: render('Zodiak: '+z,z=z,load=0)
render('Maksymalne obciążenie');render('Jedno zjawisko',load=1);render('Brak zjawisk',load=0)
# Additional full-moon labels, preserving all 38 original scenarios.
from lunar_full_moons import NAMES
for name in NAMES:
 label = ('Pełnia '+name) if name in ('Koźlego Księżyca','Myśliwych') else name+' pełnia'
 render('06A.2: '+label,(100,True,label),load=0)
for label in ('Pełnia Żniwiarzy','Błękitna pełnia','Wilcza superpełnia','Błękitna superpełnia','Mikropełnia Koźlego Księżyca','Superpełnia Żniwiarzy'):
 render('06A.2: '+label,(100,True,label),load=2)
# 06A.2a: synthetic peak intervals, including exact boundaries.
for label, minutes in [('Normalny',31),('Granica 30 min',30),('Za 1 min',1),('Początek maksimum',0),('W maksimum',-10),('Koniec maksimum',-20),('Po maksimum',-21)]:
 start=now+datetime.timedelta(minutes=minutes)
 event=('Perseidy',label,{'peak_start':start,'peak_end':start+datetime.timedelta(minutes=20),'observation_end':now+datetime.timedelta(hours=2,minutes=35)})
 for load in (1,2):
  others=[e for e in events if e[0] not in ('Perseidy','Zorza polarna','Kometa')] if load==2 else []
  render('06A.2a: '+label+' / '+str(load),load=load,custom_events=[event]+others)
render('06A.2a: wszystkie ikony',load=2,custom_events=[('Zaćmienie','Test')]+events)
# 06A.3.2 synthetic geometry metadata; no fabricated peak interval.
for planet in ('Merkury','Wenus','Mars','Jowisz','Saturn','Uran','Neptun'):
 for offset in (60,-60):
  start=now+datetime.timedelta(minutes=offset)
  meta={'observation_start':start,'observation_end':start+datetime.timedelta(hours=3),'closest_visible':start+datetime.timedelta(hours=1)}
  render('06A.3.2: '+planet+' / '+str(offset),load=1,custom_events=[('Księżyc + '+planet,'0,6°'+(' · optyka' if planet in ('Uran','Neptun') else ''),meta)])
if "--precipitation-preview" in sys.argv:
 codes = [73, 73, 63, 68, 99, 73] * 2
 render("Opady — porównanie",code=73,load=1,hourly_codes=codes,hourly_precipitation=[0,1.6,1.6,1.6,1.6,0.2]*2)
 s.render_png("podglad-opadow.png")
 render("Opady — deszcz ze śniegiem",code=68,load=1,hourly_codes=codes,hourly_precipitation=[0,0.4,0.4,0.4,0.4,0.4]*2)
 s.render_png("podglad-malych-opadow.png")
 Fixed.date_parts = (2026, 6, 23)
 now = Fixed.now(ZoneInfo(s.TIMEZONE))
 render("Pełne obciążenie — Dzień Ojca i wszystkie sekcje",code=99,load=2,hourly_codes=codes,full_board=True)
 s.render_png("podglad-pelne-obciazenie.png")

 def timed_event(title, caption, begin, maximum=None, key="peak_time"):
  timing = {"observation_start": now + datetime.timedelta(minutes=begin),
            "observation_end": now + datetime.timedelta(hours=9)}
  if maximum is not None:
   timing[key] = now + datetime.timedelta(minutes=maximum)
  return title, caption, timing

 timed_events = [timed_event("Zorza polarna","Kp 9",50),
                 timed_event("Perseidy","ZHR 100",157),
                 timed_event("Możliwe obłoki srebrzyste","",42),
                 timed_event("Księżyc + Jowisz","3,2°",72,176,"closest_visible"),
                 timed_event("ISS","58° nad horyzontem",267,272),
                 timed_event("Kometa","Około 6 mag",297)]
 render("Pełne obciążenie — godziny zjawisk",code=99,load=2,hourly_codes=codes,
        full_board=True,custom_events=timed_events)
 s.render_png("podglad-godziny-zjawisk.png")
 render("Pełne obciążenie — dwa rzędy zjawisk",code=99,load=2,hourly_codes=codes,full_board=True,
        custom_events=timed_events + [timed_event("Tranzyt","Wenus",115,202),
                                      timed_event("Zakrycie Marsa","Widoczne",151),
                                      timed_event("Opozycja Saturna","",101,261)])
 s.render_png("podglad-pelne-obciazenie.png")

 # Exercise geometry in the same Chromium and with the production CSS and script.
 from bs4 import BeautifulSoup
 import subprocess
 soup = BeautifulSoup(Path("dashboard.html").read_text(), "html.parser")
 shell = str(soup.select_one(".curr-row"))
 script = soup.find("script").string
 codes = [None, 0, 1, 2, 3, 45, 48, *s.RAIN_CODES, *s.SNOW_CODES, 68, 95, *s.HAIL_CODES]
 temperatures = [-100, -99, -12, -1, 0, 9, 40, 99, 100, None]
 battery_icon = str(soup.select_one(".hero-icon > .sensor-battery"))
 weather_warning = str(soup.select_one(".hero-warning"))
 combinations = [[s.fmt(value, "°C"), s.weather_svg(code, value, 192), extras]
                 for value in temperatures for code in codes
                 for extras in ("", battery_icon, battery_icon + weather_warning)]
 geometry_js = r"""
 const row = document.querySelector('.curr-row');
 const program = () => {PRODUCTION_SCRIPT};
 const output = document.createElement('pre');
 output.id = 'geometry-result';
 document.body.append(output);
 document.fonts.ready.then(() => {
   const failures = [];
   const cases = CASES;
   for (const [temperature, icon, extras] of cases) {
     row.querySelector('.temp-big').textContent = temperature;
     row.querySelector('.temp-big').style.fontSize = '';
     row.querySelector('.hero-icon').innerHTML = icon + extras;
     program();
     const text = document.createRange();
     text.selectNodeContents(row.querySelector('.temp-big'));
     const glyphs = text.getBoundingClientRect();
     const box = row.querySelector('.hero-icon').getBoundingClientRect();
     if (box.left - glyphs.right < 7 || box.width < 114 || box.right > row.getBoundingClientRect().right)
       failures.push([temperature, box.left - glyphs.right, box.width]);
     const battery = row.querySelector('.sensor-battery')?.getBoundingClientRect();
     const warning = row.querySelector('.hero-warning')?.getBoundingClientRect();
     const artwork = row.querySelector('.hero-icon > svg:first-child').getBoundingClientRect();
     if (battery && (battery.right > box.right || battery.left < artwork.right ||
                     battery.bottom > artwork.top ||
                     (warning && (battery.bottom > warning.top ||
                      Math.abs((battery.left + battery.right - warning.left - warning.right) / 2) > 1))))
       failures.push({temperature, battery, warning, artwork});
   }
   const bar = document.querySelector('.top-l');
   const update = bar.querySelectorAll('.top-info')[1];
   const fullUpdate = /^Aktualizacja \d{2}:\d{2}$/.test(update.textContent);
   bar.style.maxWidth = '350px';
   program();
   const shortenedUpdate = /^Akt\. \d{2}:\d{2}$/.test(update.textContent);
   const compactFits = bar.scrollWidth <= bar.clientWidth;
   if (!(fullUpdate && shortenedUpdate && compactFits))
     failures.push({fullUpdate, shortenedUpdate, compactFits});
   output.textContent = JSON.stringify({cases: cases.length, failures});
 }).catch(error => {
   output.textContent = JSON.stringify({failures: [String(error)]});
 });
 """
 geometry_js = geometry_js.replace("PRODUCTION_SCRIPT", script).replace("CASES", json.dumps(combinations))
 filename = Path("test-geometrii.html")
 filename.write_text(f'<!doctype html><meta charset="utf-8"><style>{css}</style>'
                     f'<div class="main"><div class="left-col">{shell}</div></div>'
                     f'{soup.select_one(".top")}<script>{geometry_js}</script>',encoding="utf-8")
 result = subprocess.run(["google-chrome","--headless","--no-sandbox","--disable-gpu","--virtual-time-budget=5000","--dump-dom",
                          filename.resolve().as_uri()],capture_output=True,text=True,check=True,timeout=60)
 evidence = BeautifulSoup(result.stdout,"html.parser").select_one("#geometry-result")
 assert evidence is not None, "Brak wyniku kontroli geometrii w Chromium"
 report = json.loads(evidence.get_text())
 assert not report["failures"], report
 print("Sprawdzone kombinacje ikony i temperatury:", report["cases"])

 layout_js = """
 document.fonts.ready.then(() => {
   const rect = selector => document.querySelector(selector).getBoundingClientRect();
   const measure = () => {
     const rooms = rect('.rooms');
     const mzk = document.querySelector('.mzk');
     const gap = (mzk ? mzk.getBoundingClientRect().top : document.body.clientHeight) - rooms.bottom;
     const clipped = [...document.querySelectorAll('.rcell')].some(cell => {
       const tile = cell.getBoundingClientRect();
       return [...cell.children].some(child => {
         const content = child.getBoundingClientRect();
         return content.bottom > Math.min(rooms.bottom, tile.bottom) + 1
           || content.left < tile.left - 1 || content.right > tile.right + 1;
       });
     });
     const forecastBottom = Math.max(...[...document.querySelectorAll('.dcol, .dcol > *')]
       .map(el => el.getBoundingClientRect().bottom));
     const forecastGap = (mzk ? mzk.getBoundingClientRect().top : document.body.clientHeight)
       - forecastBottom;
     const clockBottom = Math.max(...[...document.querySelectorAll('.astro-clock')]
       .map(el => el.getBoundingClientRect().bottom));
     const extra = rect('.weather-extra');
     const detailsFit = [...document.querySelectorAll('.weather-extra > span')]
       .every(item => item.getBoundingClientRect().right <= extra.right);
     const strip = rect('.weather-notices');
     const hero = rect('.hero-icon');
     const warning = rect('.hero-warning');
     const warningsFit = warning.top >= hero.top && warning.bottom <= hero.bottom
       && rect('.curr-row').bottom <= rect('.desc-big').top
       && rect('.desc-big').bottom <= strip.top && strip.bottom <= rect('.det').top
       && [...document.querySelectorAll('.weather-notices > *')]
          .every(item => item.getBoundingClientRect().right <= strip.right + 1);
     return {gap, forecastGap, roomHeight: rooms.height, clipped,
             astroGap: rooms.top - rect('.astro').bottom,
             moonGap: rooms.top - rect('.moon-bar').bottom,
             detailsFit, warningsFit,
             clockGap: rooms.top - clockBottom};
   };
   const temps = [...document.querySelectorAll('.dtemp')];
   const range = document.createRange();
   const temperaturesFit = temps.every(temp => {
     range.selectNodeContents(temp);
     const glyphs = range.getBoundingClientRect();
     const cell = temp.closest('.dcol').getBoundingClientRect();
     return glyphs.left >= cell.left + 1 && glyphs.right <= cell.right - 1;
   });
   const badges = [...document.querySelectorAll('.mzk-stop .badge')];
   const badgesClean = badges.every(badge => /^([0-9]+|[RN])$/.test(badge.textContent));
   const bounds = badges.map(badge => badge.getBoundingClientRect());
   const badgesOverlap = bounds.some((a,i) => bounds.slice(i+1).some(b =>
     a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom));
   const hasTwoRows = new Set(bounds.map(b => Math.round(b.top))).size >= 2;
   const header = document.querySelector('.top-l');
   const headerFits = header.scrollWidth <= header.clientWidth
     && header.textContent.includes('Dzień Ojca') && document.querySelector('.bat-txt').textContent.includes('%');
   const withStops = measure();
   const roomBatteries = [...document.querySelectorAll('.rcell > .sensor-battery')];
   const roomBatteriesFit = roomBatteries.length === 3 && roomBatteries.every(icon => {
     const battery = icon.getBoundingClientRect();
     const tile = icon.parentElement.getBoundingClientRect();
     const room = icon.nextElementSibling.getBoundingClientRect();
     return battery.width > battery.height && battery.left > room.right
       && battery.top - tile.top >= 7 && battery.top - tile.top <= 8
       && tile.right - battery.right >= 8 && tile.right - battery.right <= 9;
   });
   document.querySelector('.mzk').remove();
   document.querySelector('.rooms').style.height = '290px';
   const result = document.createElement('pre');
   result.id = 'room-layout-result';
   result.textContent = JSON.stringify({
     withStops, noStops: measure(), temperaturesFit, badgesClean, badgesOverlap, hasTwoRows, headerFits, roomBatteriesFit
   });
   document.body.append(result);
 });
 """
 layout_file = Path("test-kafelkow.html")
 layout_file.write_text(str(soup).replace("</body>", f"<script>{layout_js}</script></body>"), encoding="utf-8")
 layout_dom = subprocess.run(["google-chrome","--headless","--no-sandbox","--disable-gpu",
                              "--window-size=800,600","--virtual-time-budget=5000","--dump-dom",
                              layout_file.resolve().as_uri()],
                             capture_output=True,text=True,check=True,timeout=60)
 layout_evidence = BeautifulSoup(layout_dom.stdout,"html.parser").select_one("#room-layout-result")
 assert layout_evidence is not None, "Brak wyniku kontroli kafelków w Chromium"
 layout = json.loads(layout_evidence.get_text())
 for state in (layout["withStops"], layout["noStops"]):
  assert state["gap"] >= 5 and state["forecastGap"] >= 5 and state["astroGap"] >= 5 and state["clockGap"] >= 5 and state["moonGap"] >= 5 and state["detailsFit"] and state["warningsFit"] and not state["clipped"], layout
 assert layout["temperaturesFit"] and layout["badgesClean"] and not layout["badgesOverlap"], layout
 assert layout["hasTwoRows"] and layout["headerFits"], layout
 assert layout["roomBatteriesFit"], layout
 assert len(soup.select(".desc-big > .tuya-snapshot")) == 1
 assert len(soup.select(".rtitle > .tuya-snapshot")) == 2
 assert len(soup.select(".astro-clock strong")) == 8
 assert soup.select_one(".zretro strong").get_text() == "Retrogradacja"
 assert soup.select_one(".zretro span").get_text() == "Merkury, Wenus, Mars"

 assert layout["withStops"]["roomHeight"] < layout["noStops"]["roomHeight"], layout
 print("Odstępy i wysokości kafelków:", layout)

 Fixed.date_parts = (2026, 12, 2)
 now = Fixed.now(ZoneInfo(s.TIMEZONE))
 render("Pierścień miesiąca — pełne obciążenie", code=99, load=2, hourly_codes=[73,63,68,99,73,73]*2,
        full_board=True)
 s.render_png("podglad-pierscienia-miesiecznego.png")

 holiday_dates = {"2026-12-24", "2026-12-25", "2026-12-26", "2027-01-01",
                  "2027-03-28", "2027-03-29"}
 starts = [(2026, 12, day) for day in range(22, 29)] + [(2027, 3, 23)]
 for Fixed.date_parts in starts:
  now = Fixed.now(ZoneInfo(s.TIMEZONE))
  render("Prognoza — weekend i święta " + str(now.date()), full_board=True)
  page = BeautifulSoup(cases[-1][1], "html.parser")
  tiles = page.select(".days > .dcol")
  assert len(tiles) == 7
  for index, tile in enumerate(tiles):
   day = now.date() + datetime.timedelta(days=index+1)
   expected_weekend = {5: {"sat"}, 6: {"sun"}}.get(day.weekday(), set())
   classes = set(tile["class"])
   assert tile.select_one("time.ddate")["datetime"] == day.isoformat()
   assert tile.select_one(".dname").get_text() == ("PON", "WTO", "ŚRO", "CZW", "PIĄ", "SOB", "NIE")[day.weekday()]
   assert classes.intersection({"sat", "sun"}) == expected_weekend
   assert ("statutory-holiday" in classes) == (day.isoformat() in holiday_dates)
  if Fixed.date_parts == starts[0]:
   s.render_png("podglad-weekendu-i-swiat.png")
 print("Sprawdzone początki prognozy i święta:", len(starts))


# Self-contained iframe keeps original dashboard CSS and JS isolated.
Path('Kindle_panel_diagnostyczny.html').write_text('''<!doctype html><meta charset=utf-8><title>Kindle – panel diagnostyczny</title><style>body{font:16px system-ui;background:#eee;margin:16px}iframe{width:800px;height:600px;border:1px solid #999;background:white}select,button{font:inherit;padding:8px}p{max-width:800px}</style><h1>Kindle – panel diagnostyczny</h1><p>Dane syntetyczne, nie prognoza. Wybierz scenariusz. Dashboard 800 × 600.</p><select id=s></select> <button id=prev>←</button> <button id=next>→</button><p id=status></p><iframe id=f title="Dashboard"></iframe><script>const cases='''+json.dumps(cases,ensure_ascii=False).replace('</','<\\/')+''';const s=document.querySelector('#s'),f=document.querySelector('#f');cases.forEach((c,i)=>s.add(new Option(c[0],i)));function show(){f.srcdoc=cases[+s.value][1];document.querySelector('#status').textContent=(+s.value+1)+' / '+cases.length;}s.onchange=show;prev.onclick=()=>{s.selectedIndex=(s.selectedIndex+cases.length-1)%cases.length;show()};next.onclick=()=>{s.selectedIndex=(s.selectedIndex+1)%cases.length;show()};s.selectedIndex=cases.length-3;show();</script>''',encoding='utf8')
print('Scenariusze:',len(cases))
