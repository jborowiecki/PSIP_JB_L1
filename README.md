# PSIP_JB_L1

Projekt z przedmiotu Programowanie Systemów Informacji Przestrzennej:
analiza przejezdności powiatu sochaczewskiego i aplikacja desktopowa **Mini QGIS**.

## Funkcje

- Mapa Leaflet osadzona w interfejsie Python/PyQt6: przesuwanie, zoom i współrzędne.
- Import SHP, GeoJSON, GeoPackage oraz odczyt PostgreSQL/PostGIS.
- Warstwy, grupy, kolejność wyświetlania, tabela atrybutów, wyszukiwanie i style.
- Indeks przejezdności IPT dla siatek H3 i zmiana wag kryteriów suwakami.
- Pomiar odległości, dodawanie i zapis punktów, eksport bieżącego widoku do PDF.
- Lokalne logowanie testowe: login **psip**, hasło **psip**.

## Uruchomienie aplikacji

Wymagany Python 3.12. Z katalogu repozytorium w PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r mini_qgis/requirements.txt
.\.venv\Scripts\python.exe main.py
```

W PyCharm wybierz interpreter utworzonego środowiska `.venv` i uruchom `main.py`
albo konfigurację **Mini QGIS - env-test**. Plik `run_mini_qgis.py` wykrywa `.venv`
projektu, następnie dotychczasowe środowisko `PSIP_MiniQGIS`, a na końcu używa
interpretera, którym sam został uruchomiony.

Opcja `--offline` wyłącza podkład internetowy. Aplikacja wykorzystuje granicę
powiatu z `data/`. Pełne wyniki BDOT/H3 należy wygenerować osobno, wczytać
z PostGIS albo wskazać przez `--data ścieżka/do/wyników.gpkg`.
Wygenerowane duże zbiory danych nie są dołączane do repozytorium.

## Struktura

| Folder lub plik | Zawartość |
| --- | --- |
| `mini_qgis/gui/` | Okna, formularze i narzędzia użytkownika |
| `mini_qgis/map/` | Mapa HTML/JavaScript, Leaflet i komunikacja z Pythonem |
| `mini_qgis/services/` | Import danych, PostGIS, obliczenia i eksport PDF |
| `mini_qgis/styles/` | Style interfejsu Qt |
| `mini_qgis/tests/` | Testy aplikacji i mapy |
| `app/` | Import BDOT10K, generowanie H3, model IPT i konfiguracja wag |
| `docker/`, `docker-compose-*.yml` | Środowiska PostgreSQL/PostGIS i obliczeń |
| `data/` | Granica powiatu; pobrane BDOT są ignorowane przez Git |
| `qgis/` | Skrypty konfiguracji projektów QGIS Desktop |
| `tests/` | Testy modelu IPT i miar przestrzennych |
| `docs/` | Instrukcja aplikacji, materiały laboratoryjne i dokumentacja CI |
| `.github/workflows/` | Testy CI oraz uruchamianie i zatrzymywanie zdalnego środowiska |

## Dokumentacja i testy

- [Obsługa Mini QGIS i testy aplikacji](docs/MINI_QGIS.md)
- [Siatki H3 i laboratorium 2](docs/LAB2.md)
- [Pobieranie i przetwarzanie BDOT10K](docs/BDOT10K.md)
- [Model przejezdności i analiza wrażliwości](docs/PRZEJEZDNOSC.md)

Testy aplikacji, z dodatkowym środowiskiem testowym:

```powershell
.\.venv\Scripts\python.exe -m pip install -r mini_qgis/requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -s mini_qgis/tests -p "test_*.py"
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_passability_model.py"
```

Test `tests/test_bdot_metrics.py` wymaga działającego PostGIS i zależności kontenera
obliczeniowego. Testy połączeń GUI używają kontrolowanych odpowiedzi i nie wymagają
działającej bazy. Polecenia integracyjne QtWebEngine są opisane w [instrukcji Mini QGIS](docs/MINI_QGIS.md).

## Gałęzie

Zmiany powstają na `env-test`, następnie są scalane do `env-qa` i `main` przez
pull requesty. Workflow `CI` sprawdza aplikację, logowanie, eksport, model IPT,
narzędzia mapy i konfigurację Compose po pushu i przy pull requeście.
Testy działają na runnerach GitHuba i nie wymagają własnego serwera ani sekretów.

Wdrożenie bazy jest osobnym etapem po udanym CI dla pushu. Jest domyślnie
pomijane, dopóki administrator nie włączy `ENABLE_REMOTE_DATABASE=true`.
Wymaga własnego runnera Linux i konfiguracji środowisk. Start i zatrzymanie
tej samej bazy korzystają ze wspólnej blokady. Konfiguracja oraz wymagane
kontrole przed scaleniem są opisane w [dokumentacji CI/CD](docs/CI_CD.md).

## Uczestnicy wcześniejszego ćwiczenia Git

- Jan - warszawski
- Dawid - bocheński
- Stanisław - turecki
- Jakub - chełmski
- Jan - miński
- Tymoteusz - toruński
- Marcin - miński
- Dominik - koniński
- Kacper - legnicki
- Bartek - radomszczański
- Julia - hajnowski
- Daniel - sochaczewski
- Michał - biłgorajski
- maciej - kutnowski
