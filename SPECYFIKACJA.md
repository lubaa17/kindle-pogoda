# Kindle Weather Station 2.0 --- specyfikacja nadrzędna

Wersja 1.4 • 29.11.2026 • Dokument przekazania projektu do nowych rozmów

## 1. Cel i zasady nadrzędne

Stacja pogodowa dla Grudziądza (Strzemięcin), wyświetlana na Kindle Paperwhite 3, model WP63GW. Użytkownik jest początkujący: instrukcje po polsku, krok po kroku, z dokładnymi nazwami plików i kompletnymi wersjami kodu gotowymi do podmiany po zatwierdzeniu. Nie przebudowywać działającej stacji od zera. Nie usuwać funkcji ani zmieniać zaakceptowanej kompozycji bez zgody. Najpierw audyt, następnie poprawki, rzeczywisty podgląd z kodu, testy i dopiero wdrożenie. Nie przedstawiać makiet ani danych przykładowych jako działającej implementacji.

Statusy: **ISTNIEJE** --- widoczne w udostępnionym kodzie, nie oznacza potwierdzonego działania produkcyjnego; **UZGODNIONE** --- wymaganie docelowe; **PROPOZYCJA** --- do zatwierdzenia/testów; **NAPRAWA** --- znany problem; **DO WERYFIKACJI** --- brak pełnego potwierdzenia.

## 2. Repozytorium i wykonanie

Struktura podana przez użytkownika:

    .github/
      workflows/
        main.yml
        update.yml
      moon.png
    data_providers.py
    requirements.txt
    style.css
    weather.png
    weather_station.py

Produkcja używa kodu z publicznego repozytorium `lubaa17/kindle-pogoda`, gałęzi `kindle-2.0-final`, oraz prywatnego repozytorium `lubaa17/kindle-pogoda-prywatna`, gałęzi `main`. Produkcyjny workflow to wyłącznie `.github/workflows/private-weather.yml` w repozytorium prywatnym. Ma jedną próbę harmonogramową na slot: :19 i :49 w strefie `Europe/Warsaw`, generującą obrazy na :30 i :00. Kindle uruchamia klienta o :29 i :59; klient sprawdza `weather.meta`, a gdy slotu brakuje, sam wywołuje `workflow_dispatch` z dokładnym `rescue_slot`. Google Apps Script watchdog pozostaje wyłączony. Nie uruchamiać drugiego generatora równolegle.

Pipeline: data_providers.py → weather_station.py generuje HTML → style.css → Chromium headless → zrzut → Pillow/skala szarości → weather.png → commit i push tylko przy zmianie. Zależności requirements.txt: requests, Pillow, ephem, imieniny, beautifulsoup4. Obecny workflow instaluje pakiety apt, w tym chromium-browser i fonts-dejavu-core, ale nie instaluje requirements.txt przez pip. Zweryfikować instalację Chromium na aktualnym runnerze, interpreter i zależności; nie zakładać, że pakiet apt chromium-browser działa. Uprawnienia contents: write. Nie umieszczać sekretów w repozytorium. Nie zmieniać adresu publikacji obrazu ani sposobu pobierania na Kindle bez sprawdzenia.

Konfiguracja aktualnego dostawcy: CITY_NAME = GRUDZIĄDZ, Strzemięcin; LAT 53.4578, LON 18.7556, TIMEZONE Europe/Warsaw. Wcześniejsze współrzędne centrum miasta nie zastępują tych wartości. Wszystkie godziny wyświetlane lokalnie, z DST.

## 3. Ekran i wygląd

UZGODNIONE: zachować obecną gazetową kompozycję, poziomą, czytelną na e-ink, białe tło, czerń i szarości, bez dekoracyjnego przeładowania. Aktualny projekt 800×600 px. DO WERYFIKACJI: natywna rozdzielczość Paperwhite 3 w poziomie 1448×1072; wcześniejsza rozmowa wskazywała taki cel, ale nie zmieniać obecnego 800×600 bez testu urządzenia i zgody. Docelowo 16 poziomów szarości, sprawdzić czytelność na fizycznym ekranie.

Górny czarny pasek: miejscowość, dzień tygodnia, data z rokiem, godzina aktualizacji, imieniny, święto/okazja tylko gdy przypada danego dnia, procent wewnątrz ikony baterii. Zachować oszczędność miejsca.

Lewa kolumna: duża temperatura, duża ikona pogody, opis, opad (rodzaj, prawdopodobieństwo, ilość), odczuwalna, wiatr, ciśnienie i trend, jakość powietrza, wilgotność, biomet, pyłki gdy istotne, wschód/zachód Słońca i długość dnia, siedem dni prognozy (min/max, ikona, opis, opady).

Prawa kolumna: wykres godzinowy (obecnie 5 pozycji, dostawca pobiera 12), słupki opadów, astronomia i Księżyc, cztery jasnoszare kafelki: salon, sypialnia, pokój dziecięcy, zodiak/astrologia. Zachować kafelki. Dolna sekcja MZK --- zachować funkcję, nie dodawać ciężkiego dekoracyjnego paska. Przy potwierdzonym braku wszystkich odjazdów ukrywać cały pasek i przekazywać jego miejsce sekcji bezpośrednio nad nim, zgodnie z 9.3. Nie zmieniać rozmiarów innych sekcji w odpowiedzi na liczbę zjawisk astronomicznych.

## 4. Pogoda i dane

ISTNIEJE: MET Norway Locationforecast 2.0 compact, mapowanie symboli na WMO, bieżąca temperatura i prognoza, Ephem dla Słońca. NAPRAWA: mapowanie MET zbyt uproszczone (np. burze zawsze 95, deszcz/mżawka zlane, fair/partlycloudy zlane); poprawić zgodnie z rzeczywistą semantyką źródła. Nie wymyślać gradu, marznących opadów ani prawdopodobieństw, których dostawca nie udostępnia.

NAPRAWA: suma dobowa opadów obecnie bierze pierwszą godzinę dla dziś, zero dla reszty; prawdopodobieństwa 75/15 są sztuczne. Agregować rzeczywiste przedziały bez podwójnego liczenia, według lokalnej doby, uwzględnić rzadsze kroki prognozy. Brak danych oznaczyć jako brak, nie zero. Temperatura odczuwalna obecnie uproszczona; zweryfikować metodę. Wschody/zachody używają ephem.localtime zależnego od hosta i stałych awaryjnych godzin; poprawić strefę i brak danych. Sprawdzić trend ciśnienia, jednostki i różnicę między ciśnieniem zredukowanym a lokalnym.

NAPRAWA: URL jakości powietrza jest błędny (`https://://open-meteo.com`), istnieje nieosiągalny duplikat po return; domyślne PM2.5=12 i „Dobra" udają pomiar. Zweryfikować właściwe API, jednostki, dostępność pyłków i obsługę awarii. Biomet to własna heurystyka, nie oficjalny pomiar; oznaczyć adekwatnie. Pyłki: pokazywać istotne gatunki, ikony drzew/traw/roślin; procent tylko jako jasno opisany względny wskaźnik natężenia, nie prawdopodobieństwo alergii. Progi do uzasadnienia. Brak danych nie oznacza braku pyłków.

### 4.1. Wielu dostawców — UZGODNIONE w 1.1

Integracja rzeczywistych pomiarów IMGW (https://danepubliczne.imgw.pl/apiinfo), z weryfikacją lokalizacji stacji, czasu pomiaru, jednostek i kompletności. Rozważyć ostrzeżenia IMGW, bez zmiany kompozycji bez zgody. MET Norway pozostaje obecnym dostawcą; Open-Meteo (https://open-meteo.com/) jest kandydatem dla prognoz, prawdopodobieństwa opadów i temperatury odczuwalnej. GIOŚ (https://powietrze.gios.gov.pl/) jako kandydat dla pomiarów jakości powietrza, Open-Meteo/CAMS dla prognoz i pyłków. Dobierać źródła według wiarygodności, lokalizacji i rodzaju danych; nie utożsamiać pomiaru odległej stacji z pomiarem na Strzemięcinie. Docelowa temperatura główna nadal z Tuya. Ostateczny wybór dostawców po testach.

### 4.2. Odporność na awarie — UZGODNIONE

Niezależna obsługa źródeł, limity czasu połączeń, walidacja odpowiedzi, kontrola wieku danych i oznaczanie źródła. Awaria jednego dostawcy nie może zatrzymać całej stacji. Dane zastępcze tylko z wiarygodnego źródła, z oznaczeniem wieku i pochodzenia; brak danych nie jest zerem. Nie przedstawiać wartości demonstracyjnych jako pomiarów. Progi świeżości i sposób przechowywania ostatnich poprawnych danych ustalić podczas implementacji.

## 5. Piktogramy

UZGODNIONE: czytelne, spójne monochromatyczne SVG, realistyczniejsze płatki śniegu zamiast plusów, rozróżnienie rodzajów opadów, małe ikony parametrów. Zachować rozróżnienie natężenia zachmurzenia i temperatury Słońca. Wariant roboczy weather_station_ikony.py zawiera cztery odcienie Słońca (\<10°C #EEEEEE, \<20 #CCCCCC, \<30 #999999, pozostałe #555555), poprawioną ikonę częściowego zachmurzenia, sześciopromienne płatki, marznące opady, szadź/mgłę marznącą i eksperymentalny grad 1001. Progi i szczegóły są robocze; sprawdzić kontrast i mapowanie. Nie wdrażać sztucznego kodu gradu bez źródła. Rozróżnić mżawkę, deszcz, deszcz przelotny, śnieg, deszcz ze śniegiem, grad, burzę, mgłę i marznące opady, jeśli dane na to pozwalają.

PROPOZYCJA: cztery poziomy szarości chmur i liścia jakości powietrza; słupki deszczu ciemne, śniegu jasne, deszczu ze śniegiem kreskowane, gradu kropkowane. Sprawdzić widoczność przy małym rozmiarze. Ikony wiatru, ciśnienia, wilgotności, temperatury odczuwalnej, pyłków, biometu, Słońca, zegara, baterii, pomieszczeń i 12 znaków zodiaku. Przygotować pełny katalog wygenerowany z faktycznych funkcji kodu, podpisany po polsku, w tym wszystkie warianty i priorytety astronomiczne. Dotychczasowy katalog v2 nie obejmuje wszystkich tych elementów.

## 6. Księżyc --- najnowsza decyzja nadrzędna

UZGODNIONE: użyć oryginalnego `.github/moon.png` użytkownika (jasna realistyczna tekstura, istniejąca czarna obwódka). NIE generować nowej tekstury, NIE pogrubiać obwódki, NIE zmieniać jasności ani kontrastu pliku, NIE rozciągać. Najnowsza decyzja zastępuje wcześniejszy pomysł proceduralnego Księżyca i dodatkowej obwódki 4 px. Pełnia = oryginalny obraz przeskalowany proporcjonalnie. Python/Pillow nakłada maskę cienia tylko wewnątrz istniejącej obwódki, z zakrzywioną granicą, odpowiednio do oświetlenia i fazy przybywającej/ubywającej. Wszystkie fazy pośrednie, orientacja dla lokalizacji w Polsce (dokładny kąt terminatora do weryfikacji). Zachować procent oświetlenia i nazwę fazy. Opcjonalna informacja o kolejnej fazie, jeśli mieści się w sekcji.

ISTNIEJE: realistic_moon_img generuje sztuczne kratery i własny kontur; nie używa oryginalnego obrazu. Rozmiar 82 px. Ephem liczy oświetlenie i waxing. NAPRAWA: zastąpić proceduralną teksturę maskowaniem oryginału; test pełni, nowiu, obu kwadr i sierpów. Rozmiary 110/82/64 px dla 0/1/2 wydarzeń to propozycja, nie sztywne wymaganie; dopasować do dostępnej wysokości.

### 6.1. Nazwy faz i pełni — UZGODNIONE w 1.2

Osiem faz: nów, sierp przybywający, pierwsza kwadra, Księżyc garbaty przybywający, pełnia, Księżyc garbaty ubywający, ostatnia kwadra, sierp ubywający. Dokładne momenty faz głównych obliczać za pomocą efemeryd; nie utożsamiać arbitralnego progu oświetlenia z momentem pełni lub nowiu. Zachować procent oświetlenia i oryginalny moon.png. Okno prezentowania nazwy pełni wokół jej dokładnego momentu ustalić podczas testów.

Tradycyjne nazwy są kulturowe, nie stanowią oficjalnej klasyfikacji naukowej. Uzgodniony zakres obejmuje poniższy zestaw; wybór krótkiego wariantu na ekranie sprawdzić pod kątem czytelności.

| Miesiąc | Nazwa | Alternatywa |
|---|---|---|
| Styczeń | Wilcza | Lodowa |
| Luty | Śnieżna | Głodowa |
| Marzec | Robacza | Wiosenna |
| Kwiecień | Różowa | Kiełkującej Trawy |
| Maj | Kwiatowa | Mleczna |
| Czerwiec | Truskawkowa | Różana |
| Lipiec | Koźlego Księżyca | Burzowa |
| Sierpień | Jesiotrowa | Zbożowa |
| Wrzesień | Kukurydziana | Grzybiarzy |
| Październik | Myśliwych (tradycyjna nazwa miesięczna) | Łowiecka |
| Listopad | Bobrza | Mroźna |
| Grudzień | Zimna | Długiej Nocy |

Pełnie specjalne: Żniwiarzy — najbliższa równonocy jesiennej; Myśliwych — następna po Żniwiarzy (ta reguła ma pierwszeństwo przed nazwą miesięczną); Błękitny Księżyc — druga pełnia w lokalnym miesiącu kalendarzowym; sezonowy Błękitny Księżyc — trzecia z czterech pełni w astronomicznej porze roku; superpełnia i mikropełnia — według jawnie przyjętych definicji bliskości perygeum/apogeum, progi do ustalenia; Krwawy Księżyc — całkowite zaćmienie Księżyca, z uwzględnieniem lokalnej widoczności. Pełnia Grzybiarzy jest umowną nazwą sezonową, nie odrębnym zjawiskiem. Przy zbiegu nazw wybrać czytelny komunikat bez przeładowania; dokładny priorytet do testów. Po okresie prezentacji pełni wrócić do zwykłej nazwy fazy. Obliczenia lokalne w Pythonie, bez zwiększania częstotliwości odświeżania.

## 7. Astronomia --- dynamiczna sekcja

UZGODNIONE: nie pokazywać zjawisk, których danego dnia nie ma lub których okno obserwacji minęło. Żadnych pustych ramek. Przy braku dodatkowych zjawisk powiększyć i wyśrodkować Księżyc z opisem; przy jednym zjawisku odpowiednio powiększyć jego komunikat w dostępnym miejscu; przy dwóch dopasować układ. Stały zewnętrzny obszar sekcji, dynamiczna zawartość. Przy większej liczbie zdarzeń wybierać najistotniejsze, bez przeładowania. PROPOZYCJA: maksymalnie dwa komunikaty, zależnie od czytelności. Nie usuwać stale wyświetlanej fazy Księżyca.

ISTNIEJE: astro_cls przełącza klasę centered przy braku wydarzeń, astro_sub wyświetla tylko pierwszy element astro_evs, stałe 82 px. Brak priorytetów, dynamicznego rozmiaru, odliczania i większości zjawisk. Dostawca NOAA aktualny Kp \>=6 oraz statyczne przedziały dat sześciu rojów (Kwadrantydy, Lirydy, Perseidy, Orionidy, Leonidy, Geminidy). ZHR jest teoretyczną liczbą meteorów na godzinę w idealnych warunkach, nie gwarancją lokalnej obserwacji.

UZGODNIONE: czas rozpoczęcia, maksimum i koniec/pozostały czas obserwacji w godzinach i minutach, jeśli źródło i obliczenia to umożliwiają. Przed zdarzeniem „za X", w trakcie „pozostało X", po maksimum informacja o spadku aktywności, po zakończeniu usunąć. Odróżnić czas trwania zjawiska od lokalnego okna obserwacji. Nie wymyślać dokładności minutowej dla prognoz Kp lub szerokich maksimów meteorów. Przykład formatu (nie prawdziwa prognoza): „Maksimum Perseidów • ZHR 100/h • szczyt 23:30 • pozostało 1 godz. 25 min".

### Typy zjawisk i parametry docelowe

  -------------------------------------------------------------------------------------------------------------------------------------------------
  Zjawisko                            Parametry, jeśli wiarygodnie dostępne
  ----------------------------------- -------------------------------------------------------------------------------------------------------------
  Zorza polarna                       Kp, skala G, aktualny/ prognozowany przedział, ciemność i zachmurzenie; Kp nie gwarantuje widoczności

  Obłoki srebrzyste                   sezon, depresja Słońca (orientacyjnie 6--16°), okno obserwacji, chmury; brak uniwersalnego indeksu pewności

  Roje meteorów                       ZHR, maksimum, aktywność, lokalne okno, Księżyc i radiant

  Komety                              jasność, kierunek, wysokość, okno obserwacji

  Koniunkcje (w tym Księżyca)         obiekty, separacja kątowa, maksimum, widoczność

  Zaćmienie Słońca                    lokalny typ, początek, maksimum, koniec, zakrycie; ostrzeżenie o ochronie wzroku

  Zaćmienie Księżyca                  typ, faza, maksimum, lokalna widoczność

  Superpełnia                         pełnia, odległość, przyjęta definicja

  Opozycja planety                    planeta, data, jasność i widoczność

  Zakrycie planety                    początek, koniec, lokalna widoczność

  Przelot ISS                         początek/koniec, czas trwania, maks. wysokość, jasność

  Tranzyt                             obiekt, początek/maksimum/koniec, widoczność i bezpieczeństwo
  -------------------------------------------------------------------------------------------------------------------------------------------------

Źródła do zweryfikowania przed wdrożeniem: NOAA SWPC dla Kp i prognoz, IMO dla rojów, efemerydy dla lokalnej geometrii, aktualne dane orbitalne ISS. Nie zakładać dostępności darmowego API dla każdego typu. Warunki lokalne: wysokość obiektu, Słońce, zachmurzenie, mgła, opady, wpływ Księżyca. Nie mylić wystąpienia z możliwością obserwacji. Brak wiarygodnych danych nie jest dowodem braku zdarzenia.

PROPOZYCJA priorytetów: 1 cienka szara ramka (informacyjne), 2 grubsza ramka (istotne), 3 mocna czarna ramka/nagłówek (wyjątkowe). Priorytet zależy od rzadkości, lokalnej widoczności i bliskości czasowej; nie tylko typu. Przykładowo ISS/superpełnia/opozycja 1, rój/NLC/zakrycie 2, silna zorza/zaćmienie/wyjątkowy tranzyt 3, koniunkcje i komety zależnie od parametrów. Każdy typ własny monochromatyczny piktogram. Nie używać przypadkowych kolorowych emoji. Wykonać katalog ramek i ikon dla wszystkich typów.

### 7.1. Zatwierdzone źródła i metody — wersja 1.1

- Zorza: NOAA SWPC (https://www.swpc.noaa.gov/), aktualny i prognozowany Kp, skala G, model OVATION, prędkość i gęstość wiatru słonecznego oraz Bz; lokalna ciemność i zachmurzenie. Kp ani OVATION nie gwarantują obserwacji.
- Obłoki srebrzyste: sezon orientacyjnie od połowy maja do połowy sierpnia, depresja Słońca orientacyjnie 6–16°, zachmurzenie i lokalne okno obserwacji. Źródła referencyjne: https://britastro.org/ oraz https://mst.nerc.ac.uk/nlcs_where-and-when-can-they-be-seen.html. Warunki sprzyjające nie są potwierdzeniem wystąpienia obłoków; nie podawać sztucznego prawdopodobieństwa. NASA AIM nie jest źródłem bieżących obserwacji.
- Meteory: aktualny roczny kalendarz IMO (https://www.imo.net/calendar/), maksimum, ZHR, radiant, ciemność, Księżyc i pogoda; zachować warunki licencyjne i oznaczenie źródła.
- Koniunkcje, komety, opozycje, zakrycia, tranzyty i superpełnie: NASA JPL Horizons (https://ssd-api.jpl.nasa.gov/doc/horizons.html), efemerydy i lokalne obliczenia; dla komet także Minor Planet Center.
- Zaćmienia: katalogi NASA (https://eclipse.gsfc.nasa.gov/) i lokalna geometria; zachować ostrzeżenia o ochronie wzroku.
- ISS: CelesTrak (https://celestrak.org/) i Skyfield (https://rhodesmill.org/skyfield/), kontrola aktualności danych orbitalnych, lokalny przelot i oświetlenie. PyEphem pozostaje dostępną biblioteką obliczeniową.

Wszystkie obliczenia mają działać samodzielnie w Pythonie, bez konieczności korzystania z chatbotów podczas aktualizacji. Dostęp, licencje, formaty, limity i poprawność obliczeń zweryfikować przed wdrożeniem. Wskaźnik jakości warunków obserwacji pozostaje propozycją, nie zatwierdzonym modelem naukowym.

## 8. Astrologia, kalendarz, bateria

Zachować oddzielny kafelek zodiaku, położenie Księżyca w znaku oraz retrogradacje (obecnie Merkury, Wenus, Mars). Koniunkcje Księżyca mają być uwzględnione jako rzeczywiste zdarzenia astronomiczne; nie mieszać astrologii z prognozą naukową. Zweryfikować obliczenia znaków i retrogradacji. Nie dodawać rozbudowanych horoskopów bez zgody.

Kalendarz: zachować wszystkie istniejące okazje, m.in. Dzień Pizzy, Matki, Ojca, Dziecka, Babci, Dziadka, Kobiet, Mężczyzn, Kota, Ziemi, Chłopaka, Walentynki, Prima Aprilis, święta państwowe, Andrzejki, Barbórkę, Mikołajki, Wigilię, Boże Narodzenie i Sylwestra. Uzupełnić święta ruchome i całoroczne imieniny (obecnie IMIENINY_SAMPLE tylko 28.11--06.12); sprawdzić bibliotekę imieniny. Rozróżnić kalendarzowe i astronomiczne początki pór roku. Zachować rok w dacie i procent wewnątrz baterii. KINDLE_BAT obecnie domyślnie 84 --- nie jest rzeczywistym odczytem. Ustalić sposób przekazywania stanu baterii z Kindle; bez danych nie udawać pomiaru.

### 8.1. Rozszerzenie kalendarza — UZGODNIONE w 1.2

Zachować wszystkie dotychczasowe okazje. Dodać Blue Monday (trzeci poniedziałek stycznia, okazja popularna, nie naukowa diagnoza), Tłusty Czwartek (52 dni przed Wielkanocą), Ostatki (47 dni przed), Środę Popielcową (46 dni przed), Wielkanoc, Poniedziałek Wielkanocny (+1 dzień), Boże Ciało (+60 dni), Dzień Fotografii (19 sierpnia), międzynarodowy Dzień Kawy (1 października), Halloween (31 października), Black Friday (piątek po amerykańskim Święcie Dziękczynienia), Cyber Monday (następny poniedziałek), astronomiczne początki pór roku. Święta ruchome obliczać dla każdego roku, a dni ustawowo wolne od pracy weryfikować osobno na potrzeby MZK. Przy zbiegu okazji i długich nazwach sprawdzić czytelność czarnego paska; nie zmieniać jego kompozycji bez zgody.

Imieniny: kompletny lokalny polski kalendarz wszystkich 366 możliwych dat, w tym 29 lutego, po dwa imiona dziennie. Wybrać dwa popularne lub tradycyjne imiona według spójnego, zweryfikowanego źródła; nie istnieje oficjalny ranking dwóch najważniejszych imion. Sprawdzić bibliotekę imieniny i warunki wykorzystania danych; docelowo bez konieczności codziennych zapytań do internetu. Zachować polskie znaki i odpowiednią odmianę. Obecna próbka dziewięciu dni nie jest pełnym kalendarzem. Test kompletności, lat przestępnych i długości tekstu. Nie wdrożono jeszcze nowych danych.

## 9. Tuya i MZK

UZGODNIONE: cztery docelowe czujniki Tuya Wi-Fi bez bramki, jeszcze niekupione: salon, sypialnia, pokój dziecięcy i zewnętrzny. Zewnętrzny zasila dużą temperaturę, pozostałe trzy swoje kafelki (temperatura i wilgotność). Zachować prognozę z API; przed zakupem/konfiguracją duża temperatura z pogody. Po wdrożeniu ustalić fallback i oznaczenie źródła oraz wieku pomiaru. Obecne wartości 21.8°C/46%, 19.4°C/51%, 21.0°C/49% są demonstracyjne, nie pomiary. Nie przechowywać kluczy Tuya w kodzie; GitHub Secrets. Integracja po uzyskaniu modeli i danych dostępowych.

MZK: zachować tramwaj linii 2 i przystanki Śniadeckich, Korczaka, najbliższe odjazdy, kierunki i typ dnia. Obecny get_mzk_live korzysta ze statycznych niepełnych godzin (tramwaj do 3, Śniadeckich linie 12/14, Korczaka 17), MZK_URLS puste. Nie nazywać tego danymi live. Zweryfikować rzeczywiste przystanki, kierunki, rozkłady robocze/sobotnie/świąteczne, święta ruchome, aktualizacje i ewentualne API/GTFS. Brak kursów odróżnić od braku danych.

### 9.1. Aktualny zakres MZK — UZGODNIONE w 1.2, rozszerzone w 1.3 (zastępuje 1.1)

| Przystanek | Linie | Kierunek |
|---|---|---|
| Chełmińska–Kraszewskiego | 2 | Tarpno |
| Śniadeckich | 12 | Poniatowskiego |
| Korczaka–Wyspiańskiego | 4, 19, 10, 16, 21 | W stronę miasta; dokładne kierunki do weryfikacji |
| Korczaka–Wyspiańskiego | N | Poniatowskiego (linia nocna); przystanek i kierunek do potwierdzenia w oficjalnym rozkładzie |

Oficjalne rozkłady miasta: https://transport.grudziadz.pl/rozklady-jazdy-2/ . Korzystać z oficjalnych danych planowych (np. GTFS, jeśli dostępny), zweryfikować format, identyfikatory przystanków, kierunki, licencję i sposób aktualizacji. Rezygnacja z KiedyPrzyjedzie jako preferowanego źródła danych na żywo, opóźnień, śledzenia pojazdów i GTFS-Realtime. Nie zwiększać częstotliwości odświeżania Kindle. Uwzględniać dni robocze, soboty, niedziele, święta, rozkłady szkolne, wakacyjne i sezonowe. Sezonowa linia R jest poza zakresem panelu MZK. Linia N podlega tym samym zasadom dynamicznej prezentacji, z wyjątkiem ostatniej aktualizacji przed przerwą nocną (sekcja 9.3): pokazywać tylko odjazdy w bieżącym cyklu, zgodnie z dniami kursowania i datą rozkładową, także po północy. Uwzględnić kursy przypisane do poprzedniej doby rozkładowej. Łącznie 3 przystanki i 8 linii. Nie rozszerzać harmonogramu aktualizacji na noc; ostatni obraz obejmuje pozostałe nocne odjazdy N zgodnie z sekcją 9.3.

### 9.2. Dynamiczna prezentacja odjazdów — UZGODNIONE w 1.2

Wyświetlać wyłącznie planowe odjazdy przypadające w bieżącym cyklu odświeżania (nominalnie 30 minut), od rzeczywistego czasu generowania do następnej planowanej aktualizacji. Jeden odjazd — jedna godzina; dwa — dwie godziny; więcej — wszystkie, jeśli mieszczą się czytelnie. Brak odjazdu danej linii — ukryć linię. Brak odjazdów z przystanku — ukryć jego blok i wykorzystać miejsce dla pozostałych. Zachować dotychczasowy obszar MZK (obecnie 42 px wysokości), numery linii w małych ramkach, nie powiększać sekcji kosztem innych bez zgody. Brak danych odróżnić od braku kursów. Zachowanie przy braku wszystkich kursów i ostatnim cyklu określa sekcja 9.3. Obsługę przepełnienia, opóźnienia GitHub i ręcznego uruchomienia ustalić w testach; nie wyświetlać minionych odjazdów w nowo generowanym obrazie. Obraz statyczny może pozostać nieaktualny do następnego pobrania przez Kindle. Nie obiecywać aktualności na żywo. Harmonogram pozostaje bez zmian.

### 9.3. Przerwa nocna i dynamiczny układ — UZGODNIONE w 1.4

Podczas ostatniej aktualizacji przed nocną przerwą pokazać wszystkie pozostałe planowe odjazdy linii N w kierunku miasta, od rzeczywistego czasu generowania do pierwszej następnej porannej aktualizacji. Pozostałe linie nadal obejmuje zwykłe okno 30 minut. Pierwsza poranna aktualizacja przywraca standardowy cykl. Nie zwiększać częstotliwości aktualizacji ani wybudzeń Kindle.

Ostatnią i pierwszą aktualizację wyznaczać z lokalnych slotów :30 i :00 w `Europe/Warsaw`, z uwzględnieniem DST i zmiany daty. Próba serwerowa startuje o :19/:49; Kindle sprawdza publikację o :29/:59 i w razie braku uruchamia generowanie. Nie opierać rozpoznania wyłącznie na stałej godzinie UTC. Nie pokazywać odjazdów już minionych w chwili generowania. Nocny obraz jest statyczny i nie usuwa kolejnych odjazdów bez odświeżenia.

Przy potwierdzonym braku odjazdów wszystkich wybranych linii w obowiązujących oknach ukryć cały pasek MZK, bez pustej ramki i bez pozostawiania wolnego miejsca. Odzyskaną przestrzeń przekazać sekcji znajdującej się bezpośrednio nad MZK; odpowiednio powiększyć i wyśrodkować jej zawartość. Zachować wszystkie kafelki, kompozycję pozostałych sekcji oraz całkowitą rozdzielczość 800×600. Gdy odjazdy wrócą, przywrócić zwykły układ. Dokładne skalowanie sprawdzić na rzeczywistym renderze; nie usuwać treści.

Brak danych lub awaria źródła nie oznacza braku kursów. Nie ukrywać całego paska na podstawie niepełnych lub niewiarygodnych danych; zastosować zweryfikowany aktualny rozkład zastępczy albo czytelne oznaczenie braku danych. Szczegóły prezentacji błędu i przepełnienia przy wielu nocnych kursach ustalić podczas testów.

## 10. Stan prac i plan

1.  Zabezpieczyć aktualne pliki GitHub (commit/kopia), dołączyć je do projektu ChatGPT. Oryginalny kod pozostaje punktem odniesienia.
2.  Porównać aktualny weather_station.py, data_providers.py, style.css, requirements.txt i main.yml z niniejszą specyfikacją. Nie zakładać, że robocze poprawki zostały wdrożone.
3.  Naprawić pobieranie danych, czas lokalny, zależności, błędy i brak danych; zachować interfejs między modułami lub aktualizować je razem.
4.  Zintegrować piktogramy i maskę moon.png; wyrenderować rzeczywiste katalogi i testy faz.
5.  Wdrożyć dynamiczną astronomię, odliczanie, priorytety i źródła etapami, testując każde zjawisko osobno.
6.  Uzupełnić kalendarz, MZK, baterię; Tuya dopiero po dostępności sprzętu.
7.  Testy: brak/jedno/dwa/wiele zjawisk, długie polskie nazwy, pełnia/nów/kwadry, różne opady, awaria API, brak pyłków, brak kursów, zmiana doby i DST, 7 dni prognozy, brak przepełnienia 800×600, czytelność 16 szarości. Dane testowe wyraźnie oznaczyć. Test workflow i rzeczywisty Kindle przed uznaniem wersji za finalną.

Dostępne wcześniej szkice: naprawa/data_providers.py, naprawa/weather_station.py, weather_station_ikony.py, katalog_ikon_kindle.png, katalog_ikon_v2.png. Nie są zatwierdzonym wydaniem. Nie przeprowadzono pełnego testu integracyjnego ani wdrożenia GitHub. Nie potwierdzono bieżącej zawartości repozytorium online; specyfikacja opiera się na udostępnionych kopiach i rozmowach. Aktualny style.css i wszystkie historyczne wersje nie zostały ponownie zweryfikowane przy tworzeniu dokumentu. Brakujące ustalenia dopisać, nie zgadywać.

## 11. Organizacja rozmów

Projekt ChatGPT: Kindle Weather Station 2.0. Wspólne pliki: SPECYFIKACJA.md oraz aktualne pliki repozytorium. Czaty: 01 Założenia; 02 Układ; 03 Piktogramy; 04 Astronomia i Księżyc; 05 Dane pogodowe; 06 Tuya; 07 MZK; 08 GitHub; 09 Integracja i testy. Nie trzeba zakładać wszystkich naraz. Po każdym etapie aktualizować specyfikację i zapisywać wersję kodu; nie polegać wyłącznie na pamięci rozmów.

Pierwsza wiadomość w nowym czacie: „Kontynuujemy Kindle Weather Station 2.0. Przeczytaj SPECYFIKACJA.md i aktualne pliki. Zachowaj wszystkie uzgodnione funkcje i układ. Najpierw przedstaw różnice między kodem a specyfikacją, bez zmieniania plików. Nie traktuj szkiców jako wdrożonych zmian. Jestem początkujący, prowadź mnie krok po kroku po polsku."


## 12. Wyniki audytu i przekazywanie projektu — 1.1

Audyt statyczny udostępnionych kopii wykazał: URL jakości powietrza jest już poprawiony, brak domyślnego PM2.5=12 i nieosiągalnego duplikatu. Opis tych usterek w sekcji 4 dotyczy wcześniejszego stanu. Aktualna funkcja realistic_moon_img już otwiera oryginalną teksturę, ale przycina ją, zmienia kontrast i jasność oraz tworzy nową obwódkę; nadal wymaga naprawy zgodnie z sekcją 6. Brak pliku źródłowego może przerwać generowanie. Oryginalny obraz otrzymano w rozmowie jako moon(1).png; docelowa ścieżka repozytorium pozostaje .github/moon.png. Nie potwierdzono dodania go do wspólnych plików projektu.

CSS: 485 + 295 + 10 + 20 = 810 px przy ekranie 800 px; ryzyko przycięcia. Tło #F2F2F2 zamiast białego; konwersja L nie ogranicza obrazu do 16 szarości. Trend ciśnienia porównuje bieżącą wartość z pierwszą pozycją prognozy, a nie historią. Te ustalenia nie oznaczają wdrożenia napraw. Brakuje aktualnego produkcyjnego weather.png i update.yml do weryfikacji. Nie potwierdzono działania API, workflow ani pełnego renderu na Kindle.

Przy wzroście długości i złożoności rozmowy asystent ma proponować przejście do nowego czatu w projekcie, przygotować podsumowanie, stan plików i wiadomość startową oraz w miarę możliwości udostępnić przycisk kopiowania lub przygotowania przekazania. Nowy czat użytkownik tworzy ręcznie; asystent nie monitoruje wydajności przeglądarki ani nie tworzy systemowego przycisku przełączania.

## 13. Historia zmian

- 1.0 — pierwotna specyfikacja i ustalenia.
- 1.1 — zatwierdzone rozszerzenia IMGW, wielu dostawców, KiedyPrzyjedzie, nowej konfiguracji MZK, NLC, zorzy, meteorów, źródeł astronomicznych i odporności na awarie. Dopisano wyniki audytu i zasady przekazywania rozmów. Żaden kod ani workflow nie został zmieniony. Źródła i algorytmy pozostają do testów.

- 1.2 — oficjalne rozkłady MZK zamiast danych na żywo, dynamiczne odjazdy w cyklu i linia R; osiem faz, tradycyjne i specjalne pełnie; święta nietypowe i ruchome oraz dwa imiona dziennie przez cały rok. Zachowano pozostałe wymagania 1.1. Nie zmieniono kodu.

- 1.3 — dodano nocną linię N z przystanku Korczaka–Wyspiańskiego w kierunku Poniatowskiego (do potwierdzenia w oficjalnym rozkładzie). Zachowano wszystkie pozostałe ustalenia 1.2 i harmonogram. Nie zmieniono kodu.

- 1.4 — ostatnia aktualizacja pokazuje pozostałe nocne odjazdy N; automatyczne rozpoznanie przerwy nocnej i DST; ukrywanie całego MZK przy potwierdzonym braku kursów i powiększanie sekcji nad nim; rozróżnienie awarii od braku kursów. Zachowano harmonogram, rozdzielczość i pozostałe ustalenia. Nie zmieniono kodu.

### Testy uzupełniające 1.2

MZK: zero/jeden/dwa/wiele odjazdów, granica cyklu, opóźnione i ręczne uruchomienie, ostatni cykl, zmiana doby i DST, brak danych, brak wszystkich kursów, pominięcie sezonowej linii R, święta oraz czytelność 42 px. Księżyc: osiem faz, dokładne momenty faz głównych, Żniwiarzy i Myśliwych w różnych miesiącach, oba typy Błękitnego Księżyca, zbieg nazw, superpełnia/mikropełnia i zaćmienie. Kalendarz: 366 dat, dwa imiona na dzień, lata przestępne, święta ruchome i zbiegi okazji. Wszystkie testy pozostają do wykonania.

### Testy uzupełniające 1.3

MZK: linia N w dniach kursowania i poza nimi, odjazdy przed i po północy, przypisanie do doby rozkładowej, ukrywanie poza bieżącym cyklem, ostatni cykl i nocna przerwa aktualizacji. Potwierdzić przystanek, kierunek i identyfikatory w oficjalnym rozkładzie. Testy pozostają do wykonania.

### Testy uzupełniające 1.4

Sprawdzić ostatni cykl zimą i latem, noc zmiany czasu, odjazdy N przed i po północy aż do pierwszej porannej aktualizacji, powrót do zwykłego cyklu, opóźnione uruchomienie, brak wszystkich odjazdów, awarię lub częściowy brak danych, ponowne pojawienie się paska oraz skalowanie i wyśrodkowanie sekcji nad MZK bez przepełnienia obrazu 800×600. Testy pozostają do wykonania.

## Aktualizacja – ikony główne, astronomia i pyłki
- Główna ikona chmur poszerzona niezależnie od ikon prognozy; dopasowanie viewBox do obrysu SVG.
- Astronomia: główne wydarzenie z ikoną, pozostałe jako mniejsze ikony; ISS, komety i zaćmienia nadal wymagają źródeł danych.
- Pyłki: sześć grup CAMS, robocza normalizacja procentowa; dalsze gatunki i progi wymagają weryfikacji.
- Test HTML wykorzystuje dane sztuczne oraz zastępczy wycinek obrazu Księżyca. Render PNG niepotwierdzony.


### Korekta wizualna
- Piktogram pylenia SVG, 17 px, widoczny tylko przy danych o pyleniu.
- Obrysy głównych ikon pogodowych cieńsze o 18%; małe ikony bez zmian.
- Czas astronomiczny w formacie godz./min., bez zerowych minut.
- Prognoza siedmiodniowa bez zmian.

### Panel diagnostyczny
38 syntetycznych scenariuszy renderowanych przez build_html; oryginalny moon.png, maska cienia bez zmiany kontrastu. Nazwy specjalnych pełni w testach są wymuszone; automatyczne obliczenia nadal do wdrożenia.

## Korekta maski Księżyca
- Przezroczystość poza tarczą, maska dopasowana do oryginału 134 × 132 px, bez zmiany kontrastu pełni.
- 42 automatyczne kontrole wymiarów i alfa oraz 38 scenariuszy HTML zaliczone; dane syntetyczne, bez weryfikacji efemeryd i renderu Chromium.
- Układ CSS i dostawcy danych bez zmian.

## 06A.1 – wersja testowa
- Zastąpiono progi oświetlenia momentami faz PyEphem; robocze okno nazwy ±12 godzin, obliczenia w UTC. Oświetlenie pozostaje niezależne.
- Nowy moduł lunar_phases.py i test_lunar_phases.py. Test granic syntetycznych zaliczony; test rzeczywisty pominięty z powodu braku PyEphem w środowisku. 38 scenariuszy HTML wygenerowano ponownie. Nie zatwierdzono wdrożenia.
- Grafika, CSS i renderer bez zmian. Kolejne podetapy 06A pozostają otwarte.

### 06A.2 — wdrożenie testowe
Nazwy miesięczne według lokalnej daty pełni (Europe/Warsaw), Żniwiarzy najbliższa równonocy jesiennej, Myśliwych następna. Błękitna (miesięczna lub sezonowa) ma pierwszeństwo w krótkiej etykiecie. Robocza konwencja odległości geocentrycznej w momencie pełni: superpełnia <= 360 000 km, mikropełnia >= 405 000 km; nie są to uniwersalne definicje ani obliczenia dokładnego momentu perygeum/apogeum. Zbiegi z odległością łączone w etykiecie. Okno ±12 h bez zmian. Krwawy Księżyc odłożony do zaćmień. 38 dotychczasowych scenariuszy i 18 dodatkowych syntetycznych. Testy klasyfikacji lokalne; rzeczywiste PyEphem niedostępne w środowisku, wymagają weryfikacji. CSS i moon.png bez zmian. 06A.1 zaakceptowany przez użytkownika.

### 06A.2a — piktogramy i kontrast maksimum (do akceptacji)
- Nowe autorskie minimalistyczne SVG, `currentColor`, kontur 1,7; siedem istniejących kategorii ikon, zachowana hierarchia wydarzeń.
- Odstęp dodatkowych ikon od głównej ramki: 4 px. Ramka zachowuje wymiary: normalna #ddd/#aaa, od 30 min przed maksimum czarny obrys 2 px (wewnętrzny cień), w maksimum #171717 i biały tekst oraz ikona. Po maksimum normalna.
- Opcjonalny trzeci element krotki wydarzenia: słownik `peak_start`, `peak_end` (daty ze strefą czasową). Maksimum w przedziale [start,end), stan ostrzegawczy od 30 min przed startem. Brak poprawnych danych oznacza stan normalny. Dotychczasowi dostawcy nie przekazują tych pól; integracja rzeczywistych maksimów w kolejnych etapach. Nie wydłużamy sztucznie maksimum.
- 71 scenariuszy (56 zachowanych + 15 nowych), test granic czasowych zaliczony. Chromium 800×600: odstęp 4 px, brak wyjścia ramki/ikon poza sekcję we wszystkich scenariuszach, wysokość ramki 40 px w nowych scenariuszach. PyEphem niedostępny lokalnie. Akceptacja wizualna użytkownika oczekuje.


### 06A.2a – korekta licznika
Opcjonalne pole observation_end (datetime ze strefą) określa koniec lokalnego okna. Przed maksimum wyświetlamy oba czasy, podczas i po maksimum pozostały czas. Po końcu okna zdarzenie znika. Brak pola zachowuje dotychczasowy komunikat. Testy syntetyczne; integracja rzeczywistych maksimów pozostaje do wykonania. CSS i ikony bez zmian.

### 06A.2a – akceptacja i wydanie
Użytkownik zaakceptował wygląd i korektę licznika. Zamknięto prace graficzne sekcji astronomicznej; przygotowano wydanie do ręcznego wdrożenia na GitHub. Ponowne testy jednostkowe: 5 zaliczonych, 1 pominięty (brak PyEphem). Integracja rzeczywistych maksimów oraz weryfikacja efemeryd pozostają otwarte. Wdrożenie na GitHub nie zostało jeszcze potwierdzone.

### 06A.3.1 — kontrola efemeryd
Raport raport-06A31.zip: PyEphem 4.2.1, NASA JPL Horizons, 29.11–29.12.2026 UTC, krok 5 min, 0 m, bez refrakcji. PASS w próbkach; maksymalny błąd położenia 0,000827°. Nie potwierdza dokładności ciągłej ani faz Księżyca.

### 06A.3.2 — wersja robocza do testów
Nowy lunar_conjunctions.py zastępuje poprzednią pętlę pięciu planet. Siedem planet, geometria topocentryczna bez refrakcji, separacja <=5°, wysokość obu >=5°, Słońce <=-6°. Zachowano 18 h wyprzedzenia; przeszukiwanie od -24 h do +48 h w UTC. Granice wykrytych okien i lokalne minimum doprecyzowane numerycznie; krótkie okna między próbkami mogą zostać pominięte. Najmniejsza separacja w oknie nie jest formalną koniunkcją ani globalnym minimum. Uran/Neptun oznaczone optyka. Licznik przed i podczas okna; bez sztucznego przedziału maksimum. Podłączenie maksimum i pogody pozostaje otwarte. CSS i moon.png identyczne bajtowo. 85 scenariuszy HTML, 8 testów zaliczonych, 1 pominięty; brak lokalnego PyEphem i ponownej kontroli wizualnej Chromium. Nie wdrożono; wymagana akceptacja i test rzeczywistych obliczeń.

### 06A.3.2 — akceptacja i diagnostyka rzeczywista
Użytkownik zaakceptował panel 85 scenariuszy. Raport `raport-06A32 (1).zip`, PyEphem 4.2.1: cztery wykryte okna, zero błędów zgłoszonych przez test. Kontrola geometrii co minutę wewnątrz wykrytych okien, wywołania algorytmu co 6 h; brak niezależnego testu kompletności i wpływu pogody. Akceptacja zakresu testu, nie wdrożenie produkcyjne. UI STABLE.

## Przyspieszony plan zaakceptowany przez użytkownika
1. Kompletna astronomia (w tym pozostałe podetapy 06A.3).
2. Kompletna meteorologia.
3. Kalendarz i MZK.
4. Tuya i bateria Kindle.
5. Testy i wydanie FINAL 2.0.
Pakiety zbiorcze, wspólne testy i jedna akceptacja wizualna na pakiet; zachowanie dotychczasowych funkcji i grafiki, kompletne pliki, jawne ograniczenia. Integracje zależne od sprzętu lub źródeł zewnętrznych mogą wymagać osobnej diagnostyki. Nie uznawać niezweryfikowanych funkcji za zakończone.

## Stan wydania 2.0 — gałąź testowa

Bazowy commit repozytorium to `9ab73cc`. Kompozycja panelu, style.css i .github/moon.png pochodzą z tej bazy. Wdrożenie na gałęzi testowej generuje artefakt z obrazem. Produkcyjny harmonogram znajduje się w prywatnym repozytorium i używa lokalnych slotów :30/:00. Workflow w publicznej gałęzi testowej służy wyłącznie do podglądu/testów; nie jest produkcyjnym schedulerem.

| Obszar | Implementacja w kandydacie | Otwarte |
| --- | --- | --- |
| Pogoda | Open-Meteo, MET, IMGW, strefa Warszawa, rzeczywiste sumy, cache bieżącej pogody z oznaczeniem, CAMS i zapytanie o automatyczne PM2,5 w GIOŚ | Walidacja dobowa na dłuższej serii, dokładniejszy trend w trybie MET oraz v2 pyłków |
| Astronomia | Fazy i pełnie, koniunkcje, lokalne okna NLC, bieżący i prognozowany Kp, geometryczne zakrycia planet podczas widocznych zbliżeń, widoczne przeloty ISS z TLE, obliczane zaćmienia oraz opozycje i tranzyty, sześć rojów wg IMO 2026/27 | Komety, niezależne testy zakryć, OVATION i parametry wiatru słonecznego, niezależna kalibracja efemeryd, widok Krwawego Księżyca, odświeżenie IMO po 2027 |
| Dni i imieniny | Wielkanoc i święta ruchome, daty komercyjne, zmiana pór roku, 366 dat z dwiema etykietami | Pełna odmiana językowa nowych imion. Na nowych datach zapis mianownikowy. |
| MZK | Oficjalny indeks i PDF, wybór po dacie, odjazdy planowe w cyklu, nocny cykl linii N, przegląd RSS komunikatów | Listopadowy rozkład 21 omówiono w sekcji RC3. RSS sygnalizuje zmiany, ale same komunikaty opisowe nie przeliczają rozkładu. Godziny rozkładu opartego na czasach przejazdu są przybliżeniem zgodnie z treścią PDF. |
| Tuya i bateria | Cztery czujniki w Smart Life, prywatny kolektor Device Sharing SDK, weryfikacja czasu, ikona Wi-Fi dla ostatniego raportu o niepotwierdzonym wieku, alarmy baterii 10% i 3%, adapter lokalny lub HTTPS dla baterii Kindle | Podłączenie skryptu pobierania na WP63GW i rzeczywisty odczyt baterii Kindle |
| Utrzymanie | Dane publiczne i GitHub Actions. Obraz z Tuya zapisuje się w osobnym prywatnym repozytorium. | Czas pracy prywatnego workflow podlega limitom konta GitHub. |

### Pochodzenie danych i informacje bezpieczeństwa

- Imieniny: autorzy polskiej Wikipedii i imiennie.pl. Plik `imieniny_pl.json` zachowuje listę wersji i linki do historii źródeł oraz licencję CC BY-SA 4.0. Z eksportu usunięto odwrócony indeks, a do wyświetlania wybierane są dwa krótsze imiona. https://imiennie.pl/o-danych/
- Meteory: International Meteor Organization, Jürgen Rendtel, kalendarze 2026 i 2027, tabela 5. Podawany ZHR to tempo idealne publikowane przez IMO. Okno wynika z wysokości radiantu i Słońca. https://www.imo.net/calendar/
- ISS: CelesTrak GP TLE, NORAD 25544, odrzucanie epok starszych niż trzy doby oraz widoczność geometryczna w PyEphem. https://celestrak.org/NORAD/documentation/gp-data-formats.php
- Zaćmienia i tranzyty Słońca obserwuj wyłącznie z ochroną przeznaczoną do obserwacji Słońca, np. okularami zaćmieniowymi zgodnymi z ISO 12312-2. Teleskop, lornetka i aparat wymagają odpowiedniego filtrowania przed obiektywem. https://science.nasa.gov/eclipses/safety/
- MZK: Wydział Transportu w Grudziądzu, oficjalne rozkłady i komunikaty. https://transport.grudziadz.pl/rozklady-jazdy-2/

### Aktualizacja astronomii i MZK

- Komety: publiczny katalog elementów MPC w formacie XEphem. Etykieta pokazuje szacowaną jasność, kierunek i lokalne okno przy wysokości co najmniej 15° i Słońcu co najmniej 12° pod horyzontem. Próg 8 mag ogranicza wynik do jaśniejszych obiektów. Obserwacja zależy od warunków i rozmiaru kątowego komety. https://minorplanetcenter.net/iau/Ephemerides/Comets/
- OVATION: przy sygnale zorzy dziennik zapisuje świeży indeks najbliższej komórki modelu NOAA. Dane mają osobny znacznik czasu; indeks nie jest szansą obserwacji ze Strzemięcina. Wiatr słoneczny pozostaje otwarty. https://services.swpc.noaa.gov/json/
- MZK: śledzenie oficjalnych komunikatów może uzupełnić indeks o datowany PDF, jeżeli format daje się zweryfikować i istnieje określony horyzont ważności komunikatu. Rozkład indeksowany przez miasto ma pierwszeństwo dla tej samej daty. Komunikaty tekstowe sygnalizujemy na pasku. PDF listopadowej linii 21 był obrazem. Pasek skraca listę tylko wtedy, gdy czcionka i liczba kursów powodują przekroczenie dostępnej wysokości. Pokazuje liczbę pominiętych kursów.
- Cztery fizyczne czujniki odczytano przez prywatny workflow. Wdrożenie i test na fizycznym Kindle WP63GW są otwarte.

### RC3 — rozkład 21, kierunkowe wyłączenia przystanków i dane NOAA

- Linia 21: rozkład obowiązujący 1–30 listopada 2026 przepisano z oficjalnego PDF i sprawdzono na obrazie tabeli. Przed użyciem danych program weryfikuje SHA-256 oryginalnego PDF. Od 1 grudnia używany jest nowy rozkład miasta. https://transport.grudziadz.pl/wp-content/uploads/2026/10/21-01-11-2026-1.pdf
- Objazdy: komunikat wprost wymieniający przystanek autobusowy, kierunek i okno godzinowe może automatycznie ukryć odjazdy z tego przystanku. Pozostałe komunikaty pozostają sygnalizowane do sprawdzenia.
- Zorza: dodatni lokalny indeks OVATION pojawia się w istniejącej ramce, gdy świeża prognoza modelu pokrywa się czasowo z początkiem okna obserwacji. To indeks komórki modelu, a prawdopodobieństwo lokalnej obserwacji zależy także od chmur, ciemności i horyzontu. Wiatr słoneczny, gęstość protonów i Bz GSM są zapisywane diagnostycznie przy sygnale zorzy. Dane z nieaktywnych lub przeterminowanych rekordów są pomijane. https://services.swpc.noaa.gov/json/rtsw/

### RC4 — piktogramy i słupki opadów

- Śnieg: sześciopromienne płatki z rozgałęzieniami. Deszcz ze śniegiem łączy krople i płatek w jednej ikonie. Grad w burzy ma kształt oszlifowanej bryłki lodu.
- Słupki godzinowe i dzienne używają wspólnego wzoru zależnego od kodu opadu: krople, płatki, kropla obok płatka lub bryłki gradu. Dla nierozpoznanego rodzaju pozostaje osobna szara sygnatura. Wysokości słupków zachowują dotychczasową skalę.
- Dwa podglądy diagnostyczne używają kontrolowanych danych testowych, żeby zestawić wszystkie rodzaje opadów oraz sprawdzić czytelność bardzo niskich słupków. Obraz pogody nadal powstaje z rzeczywistych danych.

### RC5 — czytelność opadów, bieżąca temperatura i MZK

- Słupki pokazują typ jasnością wypełnienia: ciemny deszcz, jasny śnieg, średnioszary grad. Dla kodu mieszanego deszczu ze śniegiem zastosowano skośne pasy w odcieniach obu opadów. Zestaw kodów nie rozróżnia osobnego opadu śniegu z gradem. Wysokość słupka wynika z tej samej skali.
- Duży piktogram ustawiono niżej, w węższym polu. Pole temperatury dostaje szerokość potrzebną do wyświetlenia tekstu, a skrajnie długi odczyt może zmniejszyć czcionkę. Płatki i krople zachowują swój kształt.
- Kierunki MZK zaczynają od pełnych nazw. Dłuższe nazwy dostają wielokropek po wyczerpaniu miejsca. Mechanizm próbuje przywrócić pełne nazwy, gdy skrócenie innych odjazdów zwolni miejsce.

### RC6 — etykieta aktualizacji

- Górny pasek zaczyna od „Aktualizacja HH:MM”. Skrót „Akt.” jest używany, gdy pełne etykiety się nie mieszczą. Po załadowaniu czcionki dopasowanie liczy się od nowa. Jeśli inne skróty zwolnią miejsce, program próbuje przywrócić pełne etykiety.


### Filtr obserwacji ISS

Komunikat pojawia się maksymalnie 60 minut przed początkiem dogodnego okna. Przelot musi mieć co najmniej 120 sekund ciągłej widoczności geometrycznej na wysokości co najmniej 25° i osiągnąć przynajmniej 40°. ISS pozostaje oświetlona przez Słońce, a lokalnie Słońce jest co najmniej 6° pod horyzontem. Dla trwającego przelotu musi pozostać co najmniej minuta obserwacji. Dopisek o chmurach wykorzystuje prognozę dla punktu maksymalnej wysokości.

### Przegląd pogody i czytelność ekranu 800 × 600

- Pierścień przy danych pogodowych podsumowuje bieżący miesiąc kalendarzowy. Open-Meteo podaje dzienne kody WMO od pierwszego dnia miesiąca do 16. dnia prognozy włącznie (licząc dziś jako pierwszy dzień). Na resztę miesiąca rozdziela się dni według częstości dla danego miesiąca w lokalnej reanalizie ERA5 z lat 2016–2025. Dane referencyjne dla Grudziądza pochodzą z Open-Meteo Historical Weather API (`/v1/archive`, `daily=weather_code`, `models=era5`, lokalne dni). Rozkład przybliżony oznacza podpis „Szacunek”. Zmiana współrzędnych wymaga przeliczenia referencji, aby szacować dalszą część miesiąca.
- Dzienny kod przypisuje dzień do grupy bez opadów, z deszczem (w tym burze bez gradu) albo ze śniegiem/lodem (w tym opady mieszane, marznące i grad). Liczby w legendzie oznaczają dni. Przy brakach danych miesięcznych wraca pierścień siedmiodniowy, o ile prognoza tygodniowa jest kompletna. Przy kolizji z odczytami lub ostrzeżeniami pierścień się ukrywa. Prognoza dzienna pod spodem nadal pokazuje siedem dni.
- Odczyty mają równą interlinię. Punkt rosy oznacza kropla z kropką, widoczność oko, zachmurzenie chmurka, UV promienie, a sumę i maksymalne prawdopodobieństwo opadów w ciągu 5 godzin oznacza zegar. Przy pyłkach jednostka to `ziar/m³`; procent jest względnym wskaźnikiem natężenia. Podgląd pełnego obciążenia mieści sześć gatunków w dwóch wierszach.
- Pastylka MZK z jednym lub dwoma odjazdami centruje tytuł i powiększa odjazdy, jeśli mieszczą się pełne etykiety. Przy większej liczbie kursów lub ciasnym układzie pozostaje standardowa wielkość tekstu.

W prognozie siedmiodniowej szare tło przysługuje wyłącznie sobocie i niedzieli według daty lokalnej kafelka. Święto ustawowo wolne od pracy dostaje niezależną cienką obwódkę, także gdy przypada w weekend. Zwykła niedziela ma jedynie szare tło.

### ALFA — komunikaty hydrologiczne dla Grudziądza

W istniejącym pasku IMGW stacja pokazuje także informacje z oficjalnego kanału warningshydro. Podpis „Dolina Dolnej Wisły” dotyczy kujawsko-pomorskiej części odcinka Wisły od Torunia do Tczewa. Filtr sprawdza kod rzeki R_G_KP_2_C lub dokładną nazwę odcinka w opisie obszaru. Komunikat bez stopnia ma sam opis i termin ważności. Komunikaty stopniowane mają pierwszeństwo.

### Piktogramy pogody ALFA
Kod 97 oznacza silną burzę. Kody 96 i 99 rozróżniają grad. Rodzaj opadu przy wyładowaniach pochodzi z symbolu MET Norway albo z oddzielnych składowych opadu Open-Meteo dla danego przedziału. Godzinowe sumy opadu są przypisane do poprzedzającej godziny. Brak danych składowych pozostawia sam piorun. W prognozie dziennej szczegóły burzy pochodzą z reprezentatywnego przedziału. Warianty przejaśnień godzinowych uwzględniają dzień i noc. Trójkąty ostrzeżeń pozostają powiązane z komunikatami IMGW.

### ALFA — integracja baterii Paperwhite 3 WP63GW (ustalenia z 4 grudnia 2026)

Etap oczekuje na fizyczny czytnik. Przy każdym półgodzinnym odświeżeniu skrypt urządzenia ma odczytać lokalny procent baterii i umieścić go w istniejącej ikonie na górnym pasku. W tym samym cyklu Wi-Fi ma wysłać procent oraz czas pomiaru przez HTTPS do pliku `kindle-battery.json` w prywatnym repozytorium. Zapis korzysta z osobnego poświadczenia ograniczonego do tego repozytorium. Poświadczenie pozostaje poza obrazem, logami i publicznym kodem.

Kolejne generowanie PNG ma wczytać ostatni ważny odczyt. Brak lub przeterminowanie pomiaru oznacza kreskę. Nieudana wysyłka nie blokuje lokalnego wyświetlenia ani uśpienia. Następna próba następuje przy zwykłym odświeżeniu. Zapis telemetrii nie powinien uruchamiać dodatkowego zadania Actions. Laptop i telefon nie uczestniczą w tym procesie.

Po dostawie sprawdzić wersję firmware, możliwość uruchamiania skryptu, odczyt i położenie procentu, połączenie HTTPS, zapis i odbiór pomiaru przez generator, zachowanie po utracie Wi-Fi oraz uśpienie i kolejne półgodzinne wybudzenie. Sprawdzić na urządzeniu czas rzeczywistej zmiany obrazu względem lokalnego slotu :30/:00.

### Kolejność i układ ostrzeżeń IMGW

Panel pokazuje wszystkie lokalne ostrzeżenia po nazwie. Alerty obowiązujące lub zaczynające się w ciągu 60 minut mają pierwszeństwo przed późniejszymi. W grupie decyduje stopień malejąco, a przy remisie pierwszeństwo ma alert już obowiązujący. Komunikaty bez stopnia trafiają na koniec. Pierwszy alert wyznacza ikonę przy głównej pogodzie. Komunikaty zawijają się według szerokości. Przy kilku wierszach generator dobiera odczyty do wolnego miejsca obok pierścienia.

### Słońce i zamglenie

Osiem krótkich promieni otacza tarczę o wypełnieniu zależnym od temperatury (poniżej 18°C, od 18°C, od 30°C). Duża ikona i prognoza godzinowa mogą pokazać „Możliwe zamglenie” na podstawie jednego zestawu danych Open-Meteo: dzień, kod 0–2, zachmurzenie poniżej 75%, wilgotność co najmniej 95% i widoczność 1–5 km. Pasma ciemnieją przy widoczności poniżej 3,5 km i ponownie poniżej 2 km. Jest to oszacowanie stacji. Mgła, szadź i opady zachowują własne symbole.


## Audyt przyczyn i naprawa łańcucha odświeżania — 31 grudnia 2026

### Ustalone przyczyny
- Zielony status GitHub Actions potwierdzał jedynie wygenerowanie i publikację PNG. Nie potwierdzał pobrania pliku przez Kindle ani aktualizacji fizycznego ekranu.
- Historia prywatnego repozytorium wykazała, że po zdarzeniu harmonogramowym nr 724 (31.12.2026, 12:22 UTC) kolejne automatyczne zdarzenia `schedule` nie pojawiły się w historii uruchomień. Workflow był aktywny, ale sam cron GitHuba nie zapewniał ciągłości.
- Dotychczasowy skrypt pobierania nie uruchamiał sam generatora; oczekiwał na zewnętrzne wyświetlanie. Skrypt godzinowy i dokumentacja były niespójne z półgodzinnymi slotami produkcyjnymi.
- Samo porównanie lokalnego PNG z pobranym plikiem nie może być traktowane jako dowód, że ekran e-ink został odświeżony.

### Zmiana architektury
- Prywatny workflow ma jedną próbę harmonogramową na slot (:19 i :49, Europe/Warsaw). Kindle uruchamia klienta w :29 i :59. Jeśli `weather.meta` nie zawiera żądanego slotu, Kindle wywołuje `workflow_dispatch` z dokładnym czasem Unix slotu.
- Klient czeka na `weather.meta` z właściwym slotem, pobiera PNG i weryfikuje sumę POSIX `cksum` oraz rozmiar względem metadanych. Dopiero potem wyświetla obraz.
- Lokalny plik jest podmieniany dopiero po powodzeniu polecenia wyświetlającego. Wyświetlanie jest wywoływane przy każdym slocie również wtedy, gdy bajty PNG się nie zmieniły.
- Domyślnym mechanizmem wyświetlania jest Kindle `eips`: odświeżenie częściowe w zwykłych cyklach i pełne dwa razy dziennie. Można wskazać własny program wyświetlający.
- Token Kindle wymaga tylko `Actions: Read and write` oraz `Contents: Read-only` w prywatnym repozytorium. `GITHUB_TOKEN` workflowu odpowiada za zapis PNG i metadanych.
- Cron urządzenia w strefie Europe/Warsaw: `29,59 0,5-23 * * *`. Obejmuje sloty 00:30 i 01:00, potem 05:30–00:00; nie budzi czytnika w przerwie 01:00–05:30. Google Apps Script watchdog pozostaje wyłączony.

### Weryfikacja i status
- Potwierdzono w logach prywatnego uruchomienia nr 729: render 800×600, publikacja PNG i `weather.meta`; nie jest to dowód fizycznego odświeżenia Kindle.
- Lokalny test skryptu klienta przeszedł: użycie już opublikowanego slotu bez dispatch, uruchomienie dispatch przy brakującym slocie, oczekiwanie na metadane, kontrola CRC/rozmiaru oraz zachowanie poprzedniego pliku przy błędnej sumie.
- Pozostaje wdrożenie tokenu i crona na WP63GW oraz potwierdzenie `eips -g` na tym firmware. Tego nie da się potwierdzić z samego GitHuba. Do czasu instalacji klienta na czytniku harmonogram GitHuba pozostaje dodatkową próbą, nie gwarancją.
- Przy 40 slotach dziennie i średnio jednej minucie runnera na render daje to orientacyjnie około 1200 minut prywatnego workflow miesięcznie. Rzeczywiste zużycie zależy od czasu każdego zadania i dodatkowych uruchomień; trzeba kontrolować limit rozliczeniowy GitHub.



## 13. Audyt integracji Kindle ALFA — 31.12.2026

### Potwierdzona przyczyna luki w odświeżaniu

Przeanalizowano pełny plik `ALFA.sh` r7a przechowywany w bibliotece projektu. Skrypt pobierał `weather.meta` i `weather.png`, sprawdzał CRC/rozmiar i sygnaturę PNG, a następnie wyświetlał obraz przez `eips`. Obsługiwał ponawianie pobierania, ale **nie wywoływał** endpointu GitHub `workflow_dispatch`. Ponawianie GET nie mogło spowodować wygenerowania nowego obrazu.

Wcześniejszy watchdog Google Apps Script uruchamiał prywatny workflow przez `workflow_dispatch`. Po wyłączeniu watchdoga i pominięciu zaplanowanego uruchomienia GitHub nie było aktywnego mechanizmu, który zleciłby brakujący render. To tłumaczy, dlaczego samo poprawne działanie generatora nie gwarantowało aktualizacji planszy.

### Wdrożona poprawka klienta

Dodano `deploy/ALFA.sh` — aktualizację istniejącego klienta do wersji r7b. Zachowuje dotychczasową pętlę, wybudzanie, logowanie, weryfikację obrazu i sposób wyświetlania. Nowa funkcja ratunkowa:
- wykrywa brakujące lub starsze metadane bieżącego slotu;
- sprawdza, czy wyliczony przez Kindle slot jest zgodny z 13-minutowym wyprzedzeniem prywatnego workflow;
- wywołuje `workflow_dispatch` z dokładnym `rescue_slot`;
- oczekuje maksymalnie 180 sekund na metadane tego slotu;
- dopiero potem pobiera i wyświetla obraz.

Nie wymaga Google Apps Script, KUAL, SSH, osobnego crona ani instalowania dodatkowych skryptów pomocniczych. Wymaga jednorazowej podmiany istniejącego `/mnt/us/ALFA.sh` i ponownego uruchomienia procesu. Dotychczasowe `alfa_token.txt`, `weather.png`, `alfa_status` i `alfa_battery` pozostają na miejscu.

Token fine-grained PAT w `/mnt/us/alfa_token.txt` musi mieć dla prywatnego repozytorium `kindle-pogoda-prywatna` uprawnienia `Actions: write` oraz `Contents: read`. Brak Actions: write zostanie zapisany w logu jako `RESCUE denied`. Tokenu nie wolno udostępniać.

### Weryfikacja

- `sh -n deploy/ALFA.sh` — składnia POSIX shell.
- `deploy/test-alfa-rescue.sh` — scenariusze odpowiedzi HTTP 204, 403 i niezgodnego slotu.
- GitHub Actions run #328: krok `Testy klienta Kindle ALFA` zakończony sukcesem.
- **Nie wykonano testu na fizycznym Kindle.** Poprawne testy serwerowe nie potwierdzają jeszcze, że nowy skrypt został podmieniony, uruchomiony, pobrał obraz i wyświetlił go na ekranie. Po instalacji wymagane jest sprawdzenie `alfa_test.log`, w szczególności wpisów `RESCUE accepted`, `SYNC confirmed` i `DISPLAY accepted`.
