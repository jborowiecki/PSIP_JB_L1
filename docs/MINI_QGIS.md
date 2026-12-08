# Mini QGIS

Aplikacja desktopowa Python/PyQt6 dla powiatu sochaczewskiego.
Kod aplikacji znajduje się bezpośrednio w tym repozytorium.

## Uruchomienie

Zainstaluj Python 3.12 i zależności zgodnie z [README.md](../README.md).
Uruchamiaj `python main.py` z katalogu repozytorium, używając interpretera,
w którym zainstalowano `mini_qgis/requirements.txt`.

W PyCharm ustaw interpreter projektu i użyj konfiguracji **Mini QGIS - env-test**.
Jej plik startowy `run_mini_qgis.py` wykrywa środowisko `.venv` projektu,
dotychczasowe środowisko `PSIP_MiniQGIS` albo bieżący interpreter.
Konfiguracja uruchomienia nie zmienia gałęzi Git.

`python main.py --offline` wyłącza podkład OpenStreetMap.
`python main.py --data "ścieżka/do/wyników.gpkg"` wskazuje lokalny GeoPackage.
Bez wygenerowanych wyników dostępna jest granica powiatu z `data/powiat.shp`;
warstwy wynikowe można wczytać z pliku lub z PostGIS.

## Obsługa

- Logowanie: login `psip`, hasło `psip` (wielkość liter ma znaczenie). Puste i błędne dane nie otwierają mapy. Wyloguj wraca do ekranu logowania i czyści pola. Jest to lokalne konto testowe, bez bazy użytkowników.
- Dodaj warstwę: SHP z plikami towarzyszącymi, GeoJSON lub wybrana warstwa z GeoPackage. Import przelicza współrzędne do WGS 84.
- Warstwy: pola wyboru zmieniają widoczność; przeciąganie ustala kolejność i grupy. Wyższe warstwy zasłaniają niższe. Prawy przycisk otwiera tabelę, styl, właściwości i usuwanie z mapy.
- Wyszukaj / Zoom do obiektu: wybierz warstwę, pole oraz warunek tekstowy lub liczbowy. Zaznacz wiersz i wybierz zoom. Nagłówki umożliwiają sortowanie.
- Styl / Klasyfikacja: wybierz pole liczbowe, zakres, kolory, liczbę klas, grubość i krycie. Zastosuj zmienia mapę i legendę; Reset przywraca styl domyślny.
- Pomiar: klikaj wierzchołki trasy. Wynik w metrach i kilometrach pojawia się na mapie i pasku stanu. Dwuklik kończy, Esc czyści. Leaflet liczy odległość na kuli, bez rzeźby terenu.
- Punkty: włącz dodawanie, kliknij mapę i podaj nazwę. Menu Punkty umożliwia zapis SHP z PRJ i CPG lub GeoJSON, w EPSG:4326.
- Analiza: otwórz panel po prawej. Suwaki od −1 do +1 przeliczają miary BDOT10K dla H3 r7/r8/r9. Automat można wyłączyć. Przycisk Przelicz analizę działa ręcznie, a Reset przywraca wagi projektu.
- Kliknięcie obiektu pokazuje atrybuty. Skala otwiera informację o aktualnej skali. Wybór EPSG na pasku stanu zmienia układ współrzędnych kursora.
- Ikona motywu przełącza jasny i ciemny interfejs. Eksport PDF zachowuje zasięg, widoczność, kolejność i style.

## Model i zapis

Oryginalny model `app/python/passability_model.py`: normalizacja maksimum
powiatowym osobno dla rozdzielczości; suma ważonych miar dzielona przez liczbę
kryteriów o niezerowym maksimum. Waga zero pozostaje w dzielniku. Suma wag nie
musi wynosić 1. Założenia są dostępne w ustawieniach analizy.

Warstwy, style i wagi obowiązują w bieżącej sesji. Trwały zapis mapy: PDF;
punktów: SHP/GeoJSON. Źródłowy GeoPackage nie jest nadpisywany. Po zmianie wag
stare pola analizy wrażliwości są usuwane z bieżącej tabeli wyników.

## Testy

`python -m unittest mini_qgis.tests.test_core mini_qgis.tests.test_features`

Testy obejmują eksport, zgodność wyników z GeoPackage, zmianę wag,
reprojekcję i zapis/odczyt SHP/GeoJSON.

`python -m mini_qgis.tests.interactive_check`

Test QtWebEngine sprawdza suwaki, reset, wyszukiwanie, zoom, style, kolejność,
pomiar, punkty, motyw, eksport PDF oraz wylogowanie. Wyniki w `qa/wyniki.json`.

## Poprawki 2.1 — baza danych i pomiar

Kryteria wag mają teraz widoczną geometrię i pełny kod BDOT10K, np.
Miejscowości — punkty · OT_ADMS_P oraz Miejscowości — powierzchnie · OT_ADMS_A.
Pomiar przechwytuje kliknięcia również na poligonach, liniach i punktach;
okna atrybutów nie przejmują kliknięć podczas używania narzędzia.

Przycisk **Baza danych** otwiera połączenie PostgreSQL/PostGIS.
Dla konfiguracji PSIP wybierz host `localhost`, port `5444`, bazę i użytkownika
`psip`. Hasło jest wypełnione wartością lokalnej konfiguracji projektu;
możesz je zmienić. Uruchom wcześniej Docker Desktop i kontener bazy.
Klient `psql.exe` jest wykrywany automatycznie z instalacji PostgreSQL.
Możesz również samodzielnie wskazać ścieżkę do `psql.exe` w formularzu.
Alternatywnie wybierz tryb Docker i podaj nazwę uruchomionego kontenera.

Kliknij **Połącz i pokaż warstwy**, zaznacz wybrane wiersze, potem
**Wczytaj zaznaczone warstwy**. Lista podaje schemat, nazwę, geometrię, EPSG
i kolumnę geometrii. Wczytywane są geometrie oraz wszystkie atrybuty.
Można ograniczyć odczyt do bieżącego widoku mapy. Limit 0 oznacza całość;
warstwy skrócone limitem mają tę informację w nazwie. Dane z bazy trafiają
do grupy PostGIS i działają ze stylami, tabelą, pomiarem oraz eksportem PDF.
Warstwy H3 zawierające miary kryteriów oraz IPT obsługują także suwaki wag.

Odczyt jest wykonywany w transakcji READ ONLY; aplikacja nie zapisuje zmian
do bazy. Hasło nie jest zapisywane na dysku. Warstwy są obrazem danych
w momencie wczytania; ponowny odczyt pobiera aktualny stan.

Dodatkowe testy: `python -m unittest mini_qgis.tests.test_postgis mini_qgis.tests.test_database_dialog`
oraz `node mini_qgis/tests/test_measure_events.cjs`.
Testy połączeń używają kontrolowanych odpowiedzi; odczyt rzeczywistej
bazy wymaga uruchomionego serwera i dostępu do portu 5444.

## Poprawka 2.2 — kolory warstw PostgreSQL

Warstwy wynikowe zawierające pole `ipt` są automatycznie wyświetlane
w skali czerwony–biały–zielony: ujemne IPT — czerwone, 0 — białe, dodatnie
— zielone. Jest to ta sama skala nieliniowa co w lokalnym GeoPackage.
Brak IPT jest oznaczany szaro. Legenda jest dostępna po rozwinięciu warstwy.

Gotowe wyniki projektu znajdują się w schemacie `przejezdnosc`, np.
`przejezdnosc.h3_r8`. Warstwy `analiza.h3_r8` zawierają miary kryteriów.
Przy ich wczytywaniu aplikacja oblicza IPT z aktualnych wag panelu, dodaje
styl i umożliwia dalsze przeliczanie suwakami. Normalizacja używa maksimów
całej tabeli w bazie, również gdy wczytujesz tylko bieżący zasięg lub część
obiektów. Odczyt i obliczenia nie zapisują zmian do PostgreSQL.

Aby zastosować poprawkę, uruchom ponownie aplikację i wczytaj warstwy
z bazy jeszcze raz. Dla gotowych wyników IPT przycisk Reset w oknie Styl
przywraca domyślne kolory czerwony–biały–zielony.
