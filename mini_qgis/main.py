import argparse
import logging
from pathlib import Path
import sys

from PyQt6.QtCore import QCoreApplication, QStandardPaths, Qt
from PyQt6.QtWidgets import QApplication,QMessageBox
from PyQt6.QtWebEngineCore import QWebEngineProfile
from .gui.main_window import ApplicationWindow


# Konfiguruje Qt, wygląd aplikacji i dziennik błędów.
def create_application(argv=None):
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app=QApplication(argv or sys.argv)
    app.setOrganizationName('PSIP');app.setApplicationName('MiniQGIS');app.setApplicationVersion('2.2')
    app.setStyle('Fusion')
    app.setStyleSheet((Path(__file__).parent/'styles/light.qss').read_text(encoding='utf-8'))
    folder=Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))
    folder.mkdir(parents=True,exist_ok=True)
    logging.basicConfig(filename=folder/'mini_qgis.log',encoding='utf-8',level=logging.INFO,
                        format='%(asctime)s %(levelname)s %(message)s')
    profile=QWebEngineProfile.defaultProfile()
    profile.setHttpUserAgent('MiniQGIS/1.0 '+profile.httpUserAgent())
    profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.DiskHttpCache)
    # Wywołuje funkcję lub metodę profile.setHttpCacheMaximumSize.
    profile.setHttpCacheMaximumSize(80*1024*1024)
    # Zapisuje nieobsłużony wyjątek w dzienniku i pokazuje komunikat użytkownikowi.
    def handle_error(error_type,error,traceback):
        logging.error('Nieobsłużony błąd aplikacji',exc_info=(error_type,error,traceback))
        QMessageBox.critical(None,'Błąd aplikacji','Operacja nie powiodła się. Szczegóły zapisano w dzienniku Mini QGIS.')
    sys.excepthook=handle_error
    return app


# Uruchamia główny przebieg programu.
def main(argv=None):
    parser=argparse.ArgumentParser(description='Mini QGIS — narzędzia GIS i interaktywna analiza')
    parser.add_argument('--offline',action='store_true',help='Uruchom bez podkładu internetowego')
    parser.add_argument('--data',type=Path,help='Istniejący GeoPackage z wynikami projektu')
    args=parser.parse_args(argv)
    app=create_application()
    window=ApplicationWindow(offline=args.offline,data_path=args.data)
    screen=app.primaryScreen().availableGeometry()
    window.resize(min(1480,screen.width()-30),min(900,screen.height()-40))
    window.move(screen.center()-window.rect().center());window.show()
    return app.exec()


# Uruchamia program przy bezpośrednim wywołaniu pliku.
if __name__=='__main__':
    raise SystemExit(main())
