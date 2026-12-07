from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QCheckBox,QComboBox,QDialog,QDialogButtonBox,QDoubleSpinBox,
    QFormLayout,QLabel,QLineEdit,QListWidget,QPushButton,QSlider,QSpinBox,QVBoxLayout)
from ..services.export_service import ExportOptions
from .widgets import caption,future


class ExportDialog(QDialog):
    def __init__(self,state,parent=None):
        super().__init__(parent)
        self.setWindowTitle('Eksport mapy do PDF');self.setMinimumWidth(500)
        layout=QVBoxLayout(self);layout.setSpacing(15)
        title=QLabel('Eksportuj bieżący widok');title.setObjectName('dialogTitle');layout.addWidget(title)
        layout.addWidget(caption('Do PDF trafi sama mapa i wybrane elementy kartograficzne.'))
        form=QFormLayout();form.setSpacing(12)
        self.title=QLineEdit('Mapa przejezdności terenu — powiat sochaczewski')
        self.title.setMaxLength(180)
        self.format=QComboBox();self.format.addItems(['A4 poziomo','A4 pionowo','A3 poziomo'])
        self.quality=QComboBox();self.quality.addItems(['Standardowa','Wysoka'])
        self.quality.setToolTip('Wysoka jakość rysuje wektory w dwukrotnie większej rozdzielczości; szczegółowość podkładu zależy od kafli OSM.')
        form.addRow('Tytuł mapy',self.title);form.addRow('Format strony',self.format);form.addRow('Jakość eksportu',self.quality)
        # Dodaje podrzędny układ elementów.
        layout.addLayout(form)
        self.checks={}
        for key,text in [('title_enabled','Dodaj tytuł'),('legend','Dodaj legendę'),('scale','Dodaj podziałkę liniową'),
                         ('north','Dodaj strzałkę północy'),('crs','Dodaj informację o układzie współrzędnych')]:
            box=QCheckBox(text);box.setChecked(True);layout.addWidget(box);self.checks[key]=box
        if not state.get('visible_layers'):
            self.checks['legend'].setChecked(False);self.checks['legend'].setEnabled(False)
            layout.addWidget(caption('Brak widocznych danych do legendy tematycznej.'))
        if state.get('offline') or state.get('basemap_incomplete'):
            layout.addWidget(caption('Podkład internetowy jest wyłączony lub niekompletny. PDF zachowa dostępne dane i informację o braku podkładu.'))
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel|QDialogButtonBox.StandardButton.Save)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText('Anuluj')
        buttons.button(QDialogButtonBox.StandardButton.Save).setText('Eksportuj…')
        buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject);layout.addWidget(buttons)

    # Kończę tę funkcję i zwracam: tworzy obiekt: zestaw ustawień eksportu, m.in. format, legenda i skala.
    def options(self):
        return ExportOptions(title=self.title.text().strip() or 'Mapa przejezdności terenu',page_format=self.format.currentText(),
            quality='high' if self.quality.currentIndex()==1 else 'standard',**{key:box.isChecked() for key,box in self.checks.items()})


# Wyświetla orientacyjną skalę aktualnego widoku mapy.
def scale_dialog(state,parent):
    dialog=QDialog(parent);dialog.setWindowTitle('Aktualna skala mapy');dialog.setMinimumWidth(420)
    layout=QVBoxLayout(dialog)
    value=state.get('approximate_scale')
    title=QLabel(f'Skala orientacyjna 1:{value:,.0f}'.replace(',',' ') if value else 'Mapa jeszcze się ładuje')
    title.setObjectName('dialogTitle');layout.addWidget(title)
    layout.addWidget(caption('Wartość dotyczy środka mapy i założenia 96 pikseli CSS na cal. Fizyczny rozmiar na monitorze może się różnić. Podziałka liniowa pokazuje odległości terenowe. W PDF skala jest wyliczana ponownie dla rozmiaru mapy na stronie.'))
    buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Close);buttons.button(QDialogButtonBox.StandardButton.Close).setText('Zamknij')
    buttons.rejected.connect(dialog.reject);layout.addWidget(buttons);dialog.exec()


# Tworzę i konfiguruję elementy interfejsu: titles, dialog, layout, header, układ formularza.
def placeholder_dialog(kind,layers,parent):
    titles={'style':'Styl warstwy','classification':'Klasyfikacja i paleta barw','search':'Wyszukaj obiekt',
            'points':'Dodawanie punktów','add':'Dodaj warstwę','settings':'Ustawienia analizy','properties':'Właściwości warstwy','attributes':'Tabela atrybutów'}
    dialog=QDialog(parent);dialog.setWindowTitle(titles[kind]);dialog.setMinimumWidth(480)
    layout=QVBoxLayout(dialog)
    header=QLabel(titles[kind]);header.setObjectName('dialogTitle');layout.addWidget(header)
    layout.addWidget(caption('Podgląd interfejsu · funkcja zostanie zaimplementowana w kolejnej wersji.'))
    form=QFormLayout();form.setSpacing(12)
    # Tworzę i konfiguruję elementy interfejsu: control.
    def combo(items):
        control=QComboBox();control.addItems(items);return control
    if kind in ['style','classification','search','properties','attributes']:
        form.addRow('Warstwa',combo(layers or ['Brak wczytanych warstw']))
    if kind=='style':
        form.addRow('Sposób stylizacji',combo(['Jednolita','Według atrybutu']))
        form.addRow('Kolor',QLineEdit('#246b50'))
        opacity=QSlider(Qt.Orientation.Horizontal);opacity.setRange(0,100);opacity.setValue(85);form.addRow('Przezroczystość',opacity)
        width=QDoubleSpinBox();width.setRange(.1,10);width.setValue(1);form.addRow('Grubość linii',width)
        form.addRow('Symbol punktowy',combo(['Koło','Kwadrat','Trójkąt']))
    elif kind=='classification':
        form.addRow('Atrybut liczbowy',combo(['ipt — indeks przejezdności']))
        minimum=QDoubleSpinBox();minimum.setRange(-1e6,1e6);minimum.setValue(-1)
        maximum=QDoubleSpinBox();maximum.setRange(-1e6,1e6);maximum.setValue(1)
        classes=QSpinBox();classes.setRange(2,20);classes.setValue(6)
        form.addRow('Minimum',minimum);form.addRow('Maksimum',maximum);form.addRow('Liczba klas',classes)
        form.addRow('Paleta',combo(['Czerwony → biały → zielony']))
        ramp=QLabel('   −1                         0                         +1   ')
        ramp.setStyleSheet('background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #ff0000,stop:0.5 white,stop:1 #00ff00);padding:12px;border-radius:5px;color:#183e32;')
        form.addRow('Podgląd',ramp)
    elif kind=='search':
        form.addRow('Atrybut',combo(['h3_id','ipt']));form.addRow('Wartość',QLineEdit())
    elif kind=='points':
        form.addRow('Nazwa warstwy',QLineEdit('Nowe punkty'));form.addRow('Układ',combo(['EPSG:2180','EPSG:3857','EPSG:4326']))
        form.addRow('Format docelowy',combo(['Shapefile (.shp + .shx + .dbf + .prj)']))
    elif kind=='add':
        form.addRow('Typ źródła',combo(['Shapefile','GeoPackage','PostGIS']))
        field=QLineEdit();field.setPlaceholderText('Importer będzie dostępny w kolejnej wersji');form.addRow('Plik / źródło',field)
        layout.addWidget(caption('Dla SHP wymagany będzie komplet plików .shp, .shx, .dbf i .prj.'))
    elif kind=='settings':
        form.addRow('Normalizacja',combo(['Wartość / maksimum powiatu','Ustawienia docelowe']))
        form.addRow('Układ obliczeń',combo(['EPSG:2180']));form.addRow('Układ wyników',combo(['EPSG:3857']))
    # Dodaje podrzędny układ elementów.
    layout.addLayout(form)
    if kind in ['search','attributes']:
        results=QListWidget();results.setMinimumHeight(130);layout.addWidget(results)
    buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    buttons.button(QDialogButtonBox.StandardButton.Close).setText('Zamknij')
    # Łączy zdarzenia interfejsu z funkcjami obsługi.
    if kind not in ['properties','attributes']:
        apply=buttons.addButton('Wyszukaj' if kind=='search' else 'Zastosuj',QDialogButtonBox.ButtonRole.ActionRole)
        apply.clicked.connect(lambda:future(dialog))
    buttons.rejected.connect(dialog.reject);layout.addWidget(buttons);dialog.exec()
