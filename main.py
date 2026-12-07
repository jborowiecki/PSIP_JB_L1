"""Uruchomienie niezależnego interfejsu Mini QGIS (bez QGIS Desktop)."""
from mini_qgis.main import main

# Uruchamia program przy bezpośrednim wywołaniu pliku.
if __name__ == '__main__':
    raise SystemExit(main())
