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
