import json
import logging
from pathlib import Path
import uuid

from PyQt6.QtCore import QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWebChannel import QWebChannel
from PyQt6.QtWebEngineCore import QWebEngineSettings, QWebEnginePage
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QVBoxLayout, QWidget

from .map_bridge import MapBridge


class MapPage(QWebEnginePage):
    def __init__(self, parent):
        super().__init__(parent)
        self.console_errors = []

    # Otwiera linki internetowe poza osadzoną mapą.
    def acceptNavigationRequest(self, url, kind, is_main_frame):
        if is_main_frame and url.scheme() in ('http','https'):
            if kind == self.NavigationType.NavigationTypeLinkClicked:
                QDesktopServices.openUrl(url)
            return False
        return super().acceptNavigationRequest(url,kind,is_main_frame)

    # Zapisuje błędy JavaScriptu do dziennika.
    def javaScriptConsoleMessage(self, level, message, line, source):
        if level == self.JavaScriptConsoleMessageLevel.ErrorMessageLevel:
            self.console_errors.append(f'{source}:{line}: {message}')
            logging.error('Mapa JavaScript: %s:%s: %s',source,line,message)


class MapWidget(QWidget):
    position = pyqtSignal(float, float, float, float)
    viewport_changed = pyqtSignal(dict)
    snapshot_ready = pyqtSignal(dict)
    failure = pyqtSignal(str)

    def __init__(self, offline=False, parent=None):
        super().__init__(parent)
        self.offline, self.project, self.js_ready = offline, None, False
        self.last_state = {}
        self.request_id = None
        self.view = QWebEngineView(self)
        self.page = MapPage(self.view)
        self.view.setPage(self.page)
        self.page.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
        self.page.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)
        self.page.settings().setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows, False)
        self.bridge = MapBridge()
        self.channel = QWebChannel(self.page)
        # Łączy zdarzenia interfejsu z funkcjami obsługi.
        self.channel.registerObject('bridge', self.bridge)
        self.page.setWebChannel(self.channel)
        self.bridge.ready_received.connect(self._ready)
        self.bridge.position_received.connect(self.position)
        self.bridge.state_received.connect(self._state)
        self.bridge.snapshot_received.connect(self._snapshot)
        self.view.loadFinished.connect(lambda ok: self.failure.emit('Nie udało się załadować modułu mapy.') if not ok else None)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._capture_timeout)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        # Dodaje widżet do kontenera lub układu.
        layout.addWidget(self.view)
        self.view.load(QUrl.fromLocalFile(str(Path(__file__).with_name('map.html'))))

    # Zapamiętuje gotowość JavaScriptu i próbuje zainicjalizować mapę.
    def _ready(self):
        self.js_ready = True
        self._initialize()

    # Aktualizuje dane projektu w mapie lub panelu warstw.
    def set_project(self, project):
        self.project = project
        self._initialize()

    # Wysyła projekt do mapy dopiero, gdy dostępne są dane i gotowy JavaScript.
    def _initialize(self):
        if self.js_ready and self.project is not None:
            self.send('initialize', {'project': self.project, 'offline': self.offline})

    # Przesyła polecenie JSON do mapy JavaScript.
    def send(self, operation, arguments=None):
        if self.js_ready:
            self.bridge.command.emit(json.dumps({'operation': operation, 'arguments': arguments or {}}, ensure_ascii=False))

    # Odczytuje i przekazuje aktualny stan mapy.
    def _state(self, text):
        try:
            self.last_state = json.loads(text)
            self.viewport_changed.emit(self.last_state)
        except (ValueError, TypeError):
            self.failure.emit('Niepoprawna odpowiedź modułu mapy.')

    # Zleca pobranie obrazu mapy i ustawia limit oczekiwania.
    def capture(self, quality):
        if not self.last_state.get('ready'):
            self.failure.emit('Mapa nie jest jeszcze gotowa do eksportu.')
            return False
        if self.request_id:
            return False
        self.request_id = uuid.uuid4().hex
        self.timer.start(20000)
        self.send('capture', {'token': self.request_id, 'factor': 2 if quality == 'high' else 1})
        return True

    # Odbiera JSON obrazu mapy, sprawdza token żądania i emituje wynik albo błąd.
    def _snapshot(self, text):
        try:
            result = json.loads(text)
            if result.get('token') != self.request_id:
                return
            self.request_id = None
            self.timer.stop()
            if result.get('error'):
                self.failure.emit(result['error'])
            else:
                self.snapshot_ready.emit(result)
        # Obsługuje błąd operacji i przekazuje komunikat.
        except (ValueError, TypeError):
            # Kończy oczekiwanie na obraz i zgłasza przekroczenie czasu.
            self._capture_timeout()

    # Zgłasza przekroczenie czasu przygotowania obrazu.
    def _capture_timeout(self):
        self.request_id = None
        self.failure.emit('Przekroczono czas przygotowania mapy do eksportu. Spróbuj ponownie.')

    # Dopasowuje układ po zmianie rozmiaru okna.
    def resizeEvent(self, event):
        super().resizeEvent(event)
        QTimer.singleShot(80, lambda: self.send('resize'))
