import base64
from datetime import datetime
import json
import logging
from pathlib import Path

from PyQt6.QtCore import QObject,QRunnable,QThreadPool,QTimer,Qt,QUrl,pyqtSignal
from PyQt6.QtGui import QAction,QDesktopServices
from PyQt6.QtWidgets import (QComboBox,QDialog,QDockWidget,QFileDialog,QHBoxLayout,QLabel,
    QMainWindow,QMessageBox,QSizePolicy,QStackedWidget,QToolBar,QVBoxLayout,QWidget)

from ..map.map_widget import MapWidget
from ..services.export_service import export_pdf
from ..services.layer_service import load_project
from .analysis_panel import AnalysisPanel
from .dialogs import ExportDialog,placeholder_dialog,scale_dialog
from .layer_panel import LayerPanel
from .login_window import LoginView
from .widgets import caption,future,icon,tool
from .feature_tools import FeatureTools


class Signals(QObject):
    finished=pyqtSignal(object)
    error=pyqtSignal(str)


class Task(QRunnable):
    def __init__(self,function):
        super().__init__();self.function=function;self.signals=Signals()

    def run(self):
        try:self.signals.finished.emit(self.function())
        except Exception as error:
            logging.exception('Niepowodzenie zadania Mini QGIS')
            self.signals.error.emit(str(error))


class Workspace(FeatureTools,QMainWindow):
    logout_requested=pyqtSignal()

    def __init__(self,offline=False,data_path=None,parent=None):
        super().__init__(parent)
        self.project=None;self.last_position=None;self.export_pending=None;self.export_busy=False
        self.pool=QThreadPool(self)
        self.map_widget=MapWidget(offline,self);self.setCentralWidget(self.map_widget)
        self.map_widget.position.connect(self._position)
        self.map_widget.viewport_changed.connect(self._viewport)
        self.map_widget.snapshot_ready.connect(self._snapshot)
        self.map_widget.failure.connect(self._error)
        self.layers=LayerPanel();self.analysis=AnalysisPanel()
        self.left=QDockWidget('Warstwy',self);self.left.setObjectName('layersDock');self.left.setWidget(self.layers)
        self.right=QDockWidget('Analiza przejezdności',self);self.right.setObjectName('analysisDock');self.right.setWidget(self.analysis)
        for dock in [self.left,self.right]:
            dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable|QDockWidget.DockWidgetFeature.DockWidgetMovable)
            dock.setMinimumWidth(230)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea,self.left)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea,self.right)
        self.right.hide();self.resizeDocks([self.left,self.right],[280,320],Qt.Orientation.Horizontal)
        # Łączy zdarzenia interfejsu z funkcjami obsługi.
        self.layers.visibility.connect(self.set_visibility)
        self.layers.fit_requested.connect(lambda key:self.map_widget.send('fit',{'id':key}))
        self.layers.future_requested.connect(self._placeholder);self.analysis.future_requested.connect(self._placeholder)
        self._header();self._tools();self._status();self.setup_features()
        self.loader=Task(lambda:load_project(data_path));self.loader.signals.finished.connect(lambda project:self._loaded(project,offline));self.loader.signals.error.connect(self._error)
        self.pool.start(self.loader)

    # Tworzy górny pasek aplikacji.
    def _header(self):
        bar=QToolBar('Aplikacja');bar.setObjectName('applicationHeader');bar.setMovable(False);self.addToolBar(bar)
        widget=QWidget();layout=QHBoxLayout(widget);layout.setContentsMargins(16,10,16,10);layout.setSpacing(13)
        mark=QLabel();mark.setPixmap(icon('layers').pixmap(32,32));layout.addWidget(mark)
        title_box=QVBoxLayout();title_box.setSpacing(0)
        title=QLabel('Mini QGIS');title.setObjectName('brand');title_box.addWidget(title)
        subtitle=caption('Analiza przejezdności terenu');subtitle.setWordWrap(False)
        title_box.addWidget(subtitle);layout.addLayout(title_box)
        county=QLabel('Powiat sochaczewski');county.setObjectName('countyTag');county.setMaximumHeight(34);layout.addWidget(county)
        layout.addStretch()
        layout.addWidget(tool('Dodaj warstwę','plus',lambda:self._placeholder('add')))
        self.export_button=tool('Eksportuj PDF','export',self.start_export,'Zapisz aktualny widok mapy do PDF',True);self.export_button.setEnabled(False);layout.addWidget(self.export_button)
        layout.addWidget(tool('','theme',lambda:self._placeholder('theme'),'Przełącz jasny / ciemny motyw'))
        avatar=QLabel();avatar.setPixmap(icon('user','#627969').pixmap(19,19));avatar.setToolTip('Zalogowany użytkownik');layout.addWidget(avatar)
        self.user=QLabel('Student');self.user.setObjectName('userTag');layout.addWidget(self.user)
        layout.addWidget(tool('Wyloguj','logout',self.logout_requested.emit,'Wróć do ekranu logowania'))
        bar.addWidget(widget);bar.setSizePolicy(bar.sizePolicy().horizontalPolicy(),bar.sizePolicy().verticalPolicy())
        widget.setMinimumWidth(0)
        self.header_widget=widget

    # Tworzy pasek narzędzi mapy.
    def _tools(self):
        self.addToolBarBreak()
        bar=QToolBar('Narzędzia mapy');bar.setMovable(False);bar.setObjectName('mapTools');self.addToolBar(bar)
        # Wysyła polecenia aktualizacji do mapy JavaScript.
        for dock,kind in [(self.left,'layers')]:
            action=dock.toggleViewAction();action.setIcon(icon(kind));action.setToolTip('Pokaż lub zwiń panel warstw');bar.addAction(action)
        bar.addWidget(tool('Baza danych','layers',lambda:self._placeholder('database'),'Połącz z PostgreSQL / PostGIS w Dockerze'))
        bar.addWidget(tool('Dopasuj','home',lambda:self.map_widget.send('fit'),'Dopasuj widok do rzeczywistego obszaru projektu'))
        bar.addWidget(tool('Skala','scale',lambda:scale_dialog(self.map_widget.last_state,self),'Pokaż aktualną skalę orientacyjną'))
        bar.addSeparator()
        for text,kind,dialog in [('Wyszukaj','search','search'),('Pomiar','ruler','measure'),('Punkty','point','points'),
                                 ('Zoom do obiektu','target','object'),('Styl','style','style'),('Klasyfikacja','layers','classification')]:
            bar.addWidget(tool(text,kind,lambda checked=False,k=dialog:self._placeholder(k),text))
        spacer=QWidget();spacer.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred);bar.addWidget(spacer)
        action=self.right.toggleViewAction();action.setText('Analiza');action.setIcon(icon('analysis'));action.setToolTip('Pokaż panel ustawień analizy — podgląd interfejsu');bar.addAction(action)
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)

    # Tworzy pasek współrzędnych, skali i komunikatów.
    def _status(self):
        status=self.statusBar();status.setSizeGripEnabled(True)
        self.coords=QLabel('X: —   Y: —');self.coords.setMinimumWidth(290);status.addWidget(self.coords)
        self.crs=QComboBox();self.crs.setObjectName('statusCrs');self.crs.addItems(['EPSG:4326','EPSG:3857'])
        self.crs.setToolTip('Układ współrzędnych kursora: X = długość / easting, Y = szerokość / northing')
        self.crs.currentIndexChanged.connect(self._show_position);status.addWidget(self.crs)
        self.scale=QLabel('Skala: —');self.scale.setMinimumWidth(155);status.addWidget(self.scale)
        self.state=QLabel('Wczytywanie projektu…');status.addPermanentWidget(self.state,1)

    # Dopasowuje układ po zmianie rozmiaru okna.
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'header_widget'):self.header_widget.setFixedWidth(max(900,self.width()-4))

    # Przekazuje projekt do mapy oraz paneli warstw i wag.
    def _loaded(self,project,offline):
        self.project=project;self.layers.set_project(project,offline);self.analysis.set_criteria(project['criteria'])
        self.map_widget.set_project(project)
        self.analysis.changed.connect(self.schedule_analysis)
        if project['warnings']:
            self.state.setToolTip('\n'.join(project['warnings']))

    # Zapamiętuje współrzędne kursora i odświeża ich prezentację.
    def _position(self,lon,lat,x,y):
        self.last_position=(lon,lat,x,y);self._show_position()

    # Wyświetla pozycję kursora w wybranym układzie współrzędnych.
    def _show_position(self):
        if self.last_position:
            lon,lat,x,y=self.last_position
            self.coords.setText(f'X: {lon:.6f}°   Y: {lat:.6f}°' if self.crs.currentIndex()==0 else f'X: {x:.2f} m   Y: {y:.2f} m')

    # Odświeża skalę, status mapy i dostępność eksportu.
    def _viewport(self,state):
        if state.get('approximate_scale'):
            self.scale.setText(f"Skala ok. 1:{state['approximate_scale']:,.0f}".replace(',',' '))
        self.export_button.setEnabled(state.get('ready',False) and not self.export_busy)
        if not self.export_busy:
            self.state.setText('Gotowe · podkład offline' if state.get('offline') else 'Ładowanie podkładu…' if state.get('tile_loading') else 'Gotowe · podkład niekompletny' if state.get('basemap_incomplete') else 'Gotowe')

    # Wywołuje funkcję lub metodę self.dispatch_feature.
    def _placeholder(self,kind):
        self.dispatch_feature(kind)

    # Zbiera ustawienia PDF i zleca pobranie obrazu mapy.
    def start_export(self):
        if self.export_busy:return
        if not self.map_widget.last_state.get('ready'):
            self._error('Mapa jeszcze się ładuje.');return
        dialog=ExportDialog(self.map_widget.last_state,self)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return
        options=dialog.options()
        default=Path.home()/'Documents'/f"Mapa_przejezdnosci_{datetime.now():%Y%m%d_%H%M%S}.pdf"
        filename,_=QFileDialog.getSaveFileName(self,'Zapisz mapę do PDF',str(default),'Dokument PDF (*.pdf)')
        if not filename:return
        self.export_pending=(filename,options);self.export_busy=True;self.export_button.setEnabled(False);self.state.setText('Przygotowywanie eksportu…')
        if not self.map_widget.capture(options.quality):
            self.export_busy=False;self.export_button.setEnabled(True)

    # Dekoduje obraz otrzymany z mapy i zleca zapis PDF w tle.
    def _snapshot(self,snapshot):
        if self.export_pending is None:return
        filename,options=self.export_pending;self.export_pending=None
        try:image=base64.b64decode(snapshot['image'].split(',',1)[1],validate=True)
        except (ValueError,KeyError,IndexError):self._error('Nie udało się odczytać obrazu mapy.');return
        self.export_task=Task(lambda:export_pdf(filename,image,snapshot['state'],options))
        self.export_task.signals.finished.connect(self._exported);self.export_task.signals.error.connect(self._error)
        self.pool.start(self.export_task)

    # Potwierdza zapis PDF i umożliwia jego otwarcie.
    def _exported(self,path):
        self.export_busy=False;self.export_button.setEnabled(True);self.state.setText('PDF zapisany')
        message=QMessageBox(self);message.setWindowTitle('Eksport zakończony');message.setText('Mapa została zapisana do PDF.')
        message.setInformativeText(str(path));open_button=message.addButton('Otwórz PDF',QMessageBox.ButtonRole.ActionRole)
        message.addButton('Zamknij',QMessageBox.ButtonRole.RejectRole);message.exec()
        if message.clickedButton()==open_button:QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    # Tworzę i konfiguruję elementy interfejsu: self.export_busy, self.export_pending, box.
    def _error(self,text):
        self.export_busy=False;self.export_pending=None
        self.export_button.setEnabled(self.map_widget.last_state.get('ready',False))
        self.state.setText('Operacja nie powiodła się')
        box=QMessageBox(self);box.setIcon(QMessageBox.Icon.Warning);box.setWindowTitle('Nie udało się wykonać operacji')
        box.setText('Nie udało się zakończyć operacji.')
        box.setInformativeText(text);box.setStandardButtons(QMessageBox.StandardButton.Ok);box.exec()


class ApplicationWindow(QMainWindow):
    def __init__(self,offline=False,data_path=None):
        super().__init__();self.setWindowTitle('Mini QGIS — Analiza przejezdności terenu');self.setWindowIcon(icon('layers'))
        self.resize(1366,860);self.setMinimumSize(1050,680)
        self.stack=QStackedWidget();self.setCentralWidget(self.stack)
        self.login=LoginView();self.workspace=Workspace(offline,data_path)
        self.stack.addWidget(self.login);self.stack.addWidget(self.workspace)
        self.login.entered.connect(self.enter_workspace)
        self.workspace.logout_requested.connect(self.logout)
        self.stack.setCurrentWidget(self.login)

    # Przełącza na mapę po poprawnym zalogowaniu.
    def enter_workspace(self,username='Student'):
        self.workspace.user.setText(username);self.stack.setCurrentWidget(self.workspace)
        QTimer.singleShot(100,lambda:(self.workspace.map_widget.send('resize'),self.workspace.map_widget.send('fit')))

    # Wraca do logowania i czyści formularz.
    def logout(self):
        self.workspace.user.clear();self.stack.setCurrentWidget(self.login);self.login.reset()

    # Sprawdza trwające operacje przed zamknięciem okna.
    def closeEvent(self,event):
        if self.workspace.export_busy:
            QMessageBox.information(self,'Eksport trwa','Poczekaj na zakończenie eksportu PDF.');event.ignore();return
        # Czytanie lokalnych plików kończy się przed zwolnieniem wątku.
        self.workspace.pool.waitForDone(5000)
        super().closeEvent(event)
