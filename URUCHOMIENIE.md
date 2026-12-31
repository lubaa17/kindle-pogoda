# Kindle Weather Station 2.0 — kandydat wydania

Wersja testowa do porównania z działającą stacją. Kandydat wymaga domknięcia punktów w sekcji „Stan wydania” w pliku SPECYFIKACJA.md.

## Podgląd z rzeczywistymi danymi

Na GitHub otwórz **Actions → Pogoda Kindle → Run workflow**, wybierz gałąź `kindle-2.0-final` i uruchom. Po wykonaniu testów oraz wygenerowaniu obrazu pobierz artefakt `kindle-weather-preview` z zakończonego uruchomienia. Publikację `weather.png` wykonuje tylko workflow uruchomiony na `main`.

Lokalnie zainstaluj Python 3.12, Chrome lub Chromium, czcionki DejaVu i Lato oraz narzędzie `pdftotext` z Popplera. Uruchom w głównym katalogu pakietu:

```sh
python -m pip install -r requirements.txt
python -m unittest test_lunar_conjunctions test_release
python weather_station.py
```

Sam test scenariuszy `python test_panel.py` zapisuje osobny HTML z danymi syntetycznymi. Uruchamiaj go osobno od generatora pogody, bo zapisuje również roboczy `dashboard.html`. Plik `weather.png` z repozytorium jest obrazem zastanym w bazowym commicie. Świeży PNG tworzy generator.

## Tuya i bateria Kindle

Panel akceptuje prywatny plik JSON wskazany przez `DEVICE_READINGS_FILE` albo prywatny endpoint HTTPS wskazany przez sekrety GitHub `DEVICE_READINGS_URL` i `DEVICE_READINGS_TOKEN`. Endpoint zwraca odpowiedź JSON po sprawdzeniu nagłówka `Authorization: Bearer …`. Domyślnie oba wejścia są wyłączone.

Czujniki outdoor, living, bedroom i child podają `temperature_c` oraz opcjonalne `humidity_pct`. Każdy rekord zawiera `measured_at` w ISO 8601 ze strefą albo osobne `temperature_at` i `humidity_at`. Bateria Kindle używa klucza kindle z polami `battery_pct` i `measured_at`. Dane czujników starsze niż 2 godziny oraz bateria starsza niż 12 godzin są pomijane. Źródłem temperatury zewnętrznej staje się outdoor dopiero po przyjęciu poprawnego odczytu.

Jeśli masz działający Home Assistant, plik `collect_devices.py` pobiera encje skonfigurowane przez `HA_URL`, `HA_TOKEN`, `HA_OUTDOOR_TEMPERATURE`, `HA_LIVING_TEMPERATURE`, `HA_BEDROOM_TEMPERATURE`, `HA_CHILD_TEMPERATURE`, odpowiadające zmienne z końcówką `_HUMIDITY` i opcjonalne `HA_KINDLE_BATTERY`. Wskaż `DEVICE_READINGS_FILE` dla kolektora i renderera. Weryfikacja znaczników i jednostek na urządzeniu zależy od konkretnych encji. Pliku telemetrycznego i tokenów nie dodawaj do publicznego repozytorium.

Odczyt baterii wymaga dostępnej encji albo mechanizmu odczytu na Kindle. Gotowy kontrakt przyjmuje procent z rzeczywistego odczytu. Ścieżki na Kindle, uprawnienia, harmonogram odczytu oraz dostarczanie danych do GitHub Actions dobierz po sprawdzeniu oprogramowania WP63GW i modeli czujników. Lokalny wariant działa bez opłat za API przy istniejącym hoście Home Assistant.

### Tuya Device Sharing SDK na gałęzi testowej

Czujniki pozostają na koncie Smart Life. Kolektor dopasowuje nazwy urządzeń:
`Balkon`, `Salon`, `Sypialnia`, `Sypialnia dziecka`. Korzysta wyłącznie
z pomiarów temperatury i wilgotności, statusu baterii i czasu aktualizacji
statusu urządzenia. Gdy API nie podaje czasu konkretnego pomiaru, stacja może
użyć ostatniej wartości zwróconej przez chmurę dla czujnika online. Mała ikona
Wi-Fi oznacza, że dokładny czas pomiaru jest niepotwierdzony.
Znany pomiar starszy niż 2 godziny nadal jest pomijany.

Jeśli czujnik zgłasza procent baterii, panel pokazuje lekko wypełnioną ikonę
przy poziomie od ponad 3% do 10%, a od 0% do 3% włącznie pokazuje baterię
przekreśloną. Gdy czujnik zwraca jedynie stan `low`, panel pokazuje słabą
baterię bez progu procentowego. Bateria Balkonu pojawia się nad głównym
piktogramem pogody, w osi z ostrzeżeniem IMGW. W kafelkach poziome ikony
baterii są w prawych górnych rogach. Opcjonalne pola w danych wejściowych to
`battery_pct` lub `battery_state` oraz `battery_at`. Dane o baterii czujnika
starsze niż 12 godzin są pomijane. Krok Actions „Odczyty Tuya” zapisuje
format dostępny dla każdego czujnika bez wartości odczytów baterii.

1. Załóż osobne **prywatne** repozytorium i zaznacz dodanie pliku README.
2. Utwórz token GitHub typu *fine-grained* dla tego jednego repozytorium.
   Nadaj mu uprawnienie **Contents: Read and write**.
3. Na swoim komputerze zainstaluj biblioteki i uruchom parowanie:

   ```powershell
   python -m pip install "tuya-device-sharing-sdk==0.2.15" cryptography "qrcode[pil]==8.2"
   python .\tuya_readings.py --pair
   ```

   Wpisz nazwę prywatnego repozytorium, token GitHub i kod użytkownika
   Smart Life. Zeskanuj QR w Smart Life. Aplikacja zapisze sesję w prywatnym
   repozytorium. Zachowuj je jako prywatne. Nie przesyłaj nikomu tokenu ani QR.
4. W repozytorium stacji dodaj zmienną Actions `TUYA_STATE_REPO` z nazwą
   prywatnego repozytorium w formacie `właściciel/nazwa` oraz sekret Actions
   `TUYA_STATE_PAT` z tym samym tokenem.
5. Uruchom workflow **Pogoda Kindle** dla gałęzi `kindle-2.0-final`. W kroku
   **Odczyty Tuya** pojawi się liczba urządzeń, które zwróciły dane.
   Test przy włączonej integracji pomija publiczne artefakty PNG z odczytami.
   Harmonogram publikacji na `main` jest osobnym etapem wdrożenia.

Po jednorazowej konfiguracji laptop może być wyłączony. Tuya odświeża sesję
w razie potrzeby, a Actions zapisuje jej nowe dane do prywatnego repozytorium.
Po wygaśnięciu tokenu GitHub trzeba zastąpić go nowym w sekrecie
`TUYA_STATE_PAT`. Jeżeli Tuya cofnie autoryzację, ponów parowanie.

### Automatyczne pobieranie i wyświetlanie prywatnego obrazu

Token zapisany na Kindle musi być tokenem fine-grained ograniczonym do prywatnego repozytorium `kindle-pogoda-prywatna`, z uprawnieniami:
- **Actions: Read and write** — do uruchomienia workflow przez Kindle;
- **Contents: Read-only** — do pobrania `weather.meta` i `weather.png`.

Nie dawaj temu tokenowi uprawnienia `Contents: Read and write`. Publikację obrazu wykonuje `GITHUB_TOKEN` wewnątrz prywatnego workflow.

Produkcja obrazu odbywa się w prywatnym repozytorium `kindle-pogoda-prywatna`.
Nie kopiuj ponownie `deploy/private-weather.yml` do tego repozytorium:
to starszy szablon godzinowy, a aktywny workflow ma osobny mechanizm slotów
co 30 minut i ochronę przed podwójną publikacją.

Workflow prywatny przygotowuje obrazy dla lokalnych slotów :30 i :00
(strefa `Europe/Warsaw`). Kindle musi pobierać i wyświetlać obraz w tych samych
slotach. Samo wygenerowanie i opublikowanie PNG na GitHubie nie odświeża
fizycznego ekranu.

Na Kindle zaplanuj uruchomienie skryptu w ostatniej minucie każdego slotu:
`29,59 0,5-23 * * *` — przy strefie urządzenia `Europe/Warsaw`.
Czytnik najpierw sprawdza `weather.meta`; jeśli GitHub nie opublikował jeszcze
żądanego slotu, sam wywołuje `workflow_dispatch` w prywatnym repozytorium,
podając dokładny czas slotu. Następnie czeka na zgodne metadane, pobiera PNG,
sprawdza jego CRC i rozmiar względem `weather.meta`, a dopiero potem wyświetla.
Daje to odświeżenia o 00:30, 01:00, następnie od 05:30 do 00:00; nie budzi
czytnika w przerwie 01:00–05:30. Jeśli zegar Kindle pracuje w innej strefie,
najpierw przelicz godziny crona. Skrypt toleruje opóźnienie startu do 10 minut
po granicy slotu oraz uruchomienie w ostatnich 90 sekundach przed slotem.
Nie wymaga dokładnego trafienia w jedną sekundę.

Umieść pliki `refresh-kindle-on-slot.sh` i `fetch-kindle-weather.sh` w tym samym katalogu na Kindle. Jeśli istniejący cron nadal wywołuje `refresh-kindle-on-hour.sh`, skopiuj również ten mały plik zgodności — on także uruchamia nowy skrypt z tego samego katalogu.

Wywołanie na Kindle:

```sh
sh refresh-kindle-on-slot.sh właściciel/repo plik_tokenu ścieżka_do_weather.png
```

Bez czwartego argumentu skrypt używa wbudowanego polecenia Kindle `eips`:
odświeżenie częściowe przy zwykłych cyklach i pełne dwa razy dziennie
(o 00:00 i 12:00). Token musi mieć oba zakresy uprawnień wymienione wyżej;
sam token tylko do odczytu nie może uruchomić generowania. Można podać czwarty argument z własnym programem
wyświetlającym, jeśli urządzenie korzysta z innego mechanizmu.
Polecenie wyświetlające musi przyjąć ścieżkę do pobranego PNG jako jedyny
argument.

Skrypt pobiera obraz do pliku tymczasowego, sprawdza sygnaturę PNG i porównuje
go z lokalną kopią. Lokalną kopię podmienia dopiero po pomyślnym zakończeniu
wyświetlania. Jeśli pobieranie lub wyświetlenie się nie powiedzie, poprzedni
plik pozostaje zachowany. Skrypt `refresh-kindle-on-hour.sh` pozostaje
kompatybilnym wejściem dla istniejącego zadania, ale nowe zadanie powinno
wywoływać `refresh-kindle-on-slot.sh`.

Na WP63GW trzeba jeszcze potwierdzić na urządzeniu, że `eips -g` poprawnie
wyświetla używany PNG 800×600 i że zadanie crona faktycznie wybudza Kindle
oraz uruchamia Wi-Fi. Sama poprawna publikacja na GitHubie nie potwierdza
tych dwóch etapów.

### Wskazania temperatury i wilgotności w pokojach

Szare etykiety sygnalizują odczyty poza zakresem komfortu: salon 20–26°C,
sypialnie 18–23°C, wilgotność poniżej 30% lub od 60%. To progi prezentacji
panelu. Dla pokoju dziecka po ustawieniu zmiennej środowiskowej
`KINDLE_CHILD_BIRTH_DATE` (format ISO) panel od dnia narodzin do pierwszych
urodzin stosuje zakres 16–20°C dla snu niemowlęcia. Potem wraca do domyślnego
profilu sypialni. Kafelki pozostałych pomieszczeń korzystają ze swoich progów.
[Temperatura podczas snu niemowlęcia – NHS](https://family.kentcht.nhs.uk/baby/you-and-your-baby-birth-to-1-year/sleep-for-you-and-your-baby/)
[Wilgotność pomieszczeń – EPA](https://www.epa.gov/mold/mold-course-chapter-2)

### Ostrzeżenia meteorologiczne IMGW

Panel pobiera publiczny kanał ostrzeżeń meteorologicznych i wybiera komunikaty
dla miasta Grudziądza (TERYT 0462). Pokazuje ostrzeżenia trwające lub
zaczynające się w ciągu 12 godzin. Źródłem danych jest IMGW-PIB, a nazwy,
godziny i stopnie są przetwarzane na potrzeby ekranu Kindle.
[Dokumentacja danych IMGW](https://danepubliczne.imgw.pl/apiinfo)
