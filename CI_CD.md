# Testy i wdrożenia

## CI bez własnego serwera

`ci.yml` uruchamia się dla pushu i pull requestów do `env-test`, `env-qa`
i `main`. Można go też uruchomić ręcznie w zakładce Actions.

- **Mini QGIS tests**: Windows, Python 3.12, zależności z requirements-dev,
  testy aplikacji i modelu IPT oraz test JavaScript narzędzi mapy przez Node 22.
- **Compose configuration**: Ubuntu, sprawdzenie Compose dla trzech środowisk;
  bez uruchamiania bazy i bez sekretów.

Testy funkcji używają niewielkiej tymczasowej bazy geometrii i miar.
Nie wymagają pobrania BDOT ani dużego GeoPackage. Dwa testy porównujące pełne
wyniki powiatu są pomijane, jeśli nie ma lokalnego GeoPackage.
Połączenia z bazą w testach GUI mają kontrolowane odpowiedzi. Test
`tests/test_bdot_metrics.py` pozostaje testem integracyjnym z PostGIS,
uruchamianym podczas wdrażania danych na env-test.

Zadania mają limity czasu. Nowy push przerywa starszy CI dla tej samej
gałęzi. Token workflow ma wyłącznie uprawnienie odczytu repozytorium.

## Opcjonalne wdrożenie bazy

Nie należy zastępować runnera zdalnej bazy przez `ubuntu-latest`:
kontenery na tymczasowym runnerze GitHuba zniknęłyby po zakończeniu zadania.

Przed włączeniem wdrożeń:

1. Na docelowym serwerze Linux zainstaluj Docker Engine i Docker Compose.
2. W Settings → Actions → Runners zarejestruj runner z etykietami
   `self-hosted` i `Linux`, uruchomiony jako usługa z dostępem do Dockera.
3. Utwórz GitHub Environments `env-test`, `env-qa` i `main`. W każdym ustaw
   sekrety `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_PORT`.
   Wspólny serwer musi używać różnych portów dla poszczególnych środowisk.
4. Dopiero gdy runner jest online, w Settings → Secrets and variables →
   Actions → Variables ustaw zmienną repozytorium `ENABLE_REMOTE_DATABASE`
   na tekst `true`. Bez niej oba workflow wdrożeniowe są pomijane i nie
   tworzą kolejki oczekującej na niedostępny serwer.

Start następuje po udanym workflow **CI** wywołanym przez push. Pobierany
jest dokładnie przetestowany commit. CI z pull requestu nie wdraża kodu.
Pliki workflow muszą znajdować się na domyślnej gałęzi, aby obsługiwać
zdarzenie `workflow_run`. Start można też wywołać ręcznie na jednej
z trzech gałęzi; ręczne uruchomienie jest operacją administracyjną
i nie czeka na CI.

Zatrzymanie: Actions → **Stop Remote Database** → Run workflow → wybierz
środowisko. Pobierana jest jego gałąź i sekrety. Wspólna grupa
`database-<środowisko>` zapobiega równoczesnemu startowi i zatrzymaniu.
Polecenie `down` nie usuwa wolumenów z danymi.

Uruchomienia oczekujące sprzed poprawki należy anulować w Actions.
Zmiana pliku YAML nie zmienia konfiguracji istniejących uruchomień.

## Zasady scalania

Zalecana kolejność: `env-test` → pull request do `env-qa` → pull request
do `main`. Dla `main` i `env-qa` w Settings → Branches ustaw ochronę:

- Require a pull request before merging.
- Require status checks to pass: **Mini QGIS tests** i **Compose configuration**.
- Require branches to be up to date before merging.
- Bez force push i bez usuwania chronionych gałęzi.

Dla projektu jednej osoby nie jest potrzebna obowiązkowa akceptacja innej
osoby. Kontrole można wybrać po pierwszym uruchomieniu nowego CI.
Ochrona gałęzi jest ustawieniem GitHuba; sam plik YAML jej nie włącza.
