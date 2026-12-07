import json
import math
from pathlib import Path
import sqlite3

from PyQt6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt, QTimer
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (QApplication, QCheckBox, QColorDialog, QComboBox, QDialog,
    QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QInputDialog,
    QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox, QTableView, QVBoxLayout)

from ..services.editing_service import definition, import_vector, recalculate, save_points


class AttributeModel(QAbstractTableModel):
    def __init__(self, features, parent=None):
        super().__init__(parent); self.features = features
        self.fields = list(dict.fromkeys(k for f in features for k in f['properties']))
    # Zwraca liczbę wierszy modelu tabeli atrybutów.
    def rowCount(self, parent=QModelIndex()): return 0 if parent.isValid() else len(self.features)
    # Zwraca liczbę kolumn modelu tabeli atrybutów.
    def columnCount(self, parent=QModelIndex()): return 0 if parent.isValid() else len(self.fields)
    # Zwraca wartość komórki tabeli odpowiednią do żądanej roli Qt.
    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if index.isValid() and role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            value = self.features[index.row()]['properties'].get(self.fields[index.column()])
            return '' if value is None else str(value)
    # Zwraca opis nagłówka kolumny lub wiersza tabeli.
    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole:
            return self.fields[section] if orientation == Qt.Orientation.Horizontal else str(section + 1)


class AttributeFilter(QSortFilterProxyModel):
    def __init__(self, parent=None):
        super().__init__(parent); self.field = None; self.operator = 'zawiera'; self.query = ''
    # Sprawdza, czy dany obiekt spełnia warunek filtra tabeli.
    def filterAcceptsRow(self, row, parent):
        props = self.sourceModel().features[row]['properties']
        values = [props.get(self.field)] if self.field else list(props.values())
        if not self.query: return True
        if self.operator == 'zawiera': return any(self.query.casefold() in str(v).casefold() for v in values)
        if self.operator == '=': return any(str(v).casefold() == self.query.casefold() for v in values)
        try:
            target = float(self.query.replace(',', '.'))
            return any(self.compare(float(v), target) for v in values if isinstance(v, (float, int)))
        except ValueError: return False
    # Porównuje wartość atrybutu z warunkiem tekstowym albo liczbowym.
    def compare(self, a, b):
        return {'>': a > b, '<': a < b, '>=': a >= b, '<=': a <= b}.get(self.operator, False)
    # Ustala porównywanie rekordów podczas sortowania tabeli.
    def lessThan(self, left, right):
        model = self.sourceModel(); key = model.fields[left.column()]
        a, b = model.features[left.row()]['properties'].get(key), model.features[right.row()]['properties'].get(key)
        if isinstance(a, (float, int)) and isinstance(b, (float, int)): return a < b
        return str(a).casefold() < str(b).casefold()


class FeatureTools:
    def setup_features(self):
        self.analysis_timer = QTimer(self); self.analysis_timer.setSingleShot(True)
        self.analysis_timer.setInterval(300); self.analysis_timer.timeout.connect(self.run_analysis)
        self.layers.order_changed.connect(self.reorder_layers)
        self.map_widget.bridge.event_received.connect(self.map_event)
        self.dark = False; self.points = []; self.dialogs = []; self.analysis_running = False; self.analysis_dirty = False
        self.analysis.auto.toggled.connect(lambda on: self.schedule_analysis() if on else self.analysis_timer.stop())

    # Przekazuje zmianę widoczności warstwy do modelu projektu i mapy.
    def set_visibility(self, key, visible):
        if self.project:
            if key == 'osm': self.project['basemap'] = visible
            for layer in self.project['layers']:
                if layer['id'] == key: layer['visible'] = visible
        self.map_widget.send('visibility', dict(id=key, visible=visible))

    # Wyszukuje definicję aktualnie zaznaczonej warstwy.
    def active_layer(self):
        layers = (self.project or {}).get('layers', [])
        return next((l for l in layers if l['id'] == self.layers.current_id()), None) or next((l for l in layers if l['visible'] and l['kind'] == 'ipt'), None) or (layers[0] if layers else None)

    # Wybiera funkcję do uruchomienia na podstawie identyfikatora narzędzia.
    def dispatch_feature(self, kind):
        actions = {'add': self.add_layer, 'search': self.attribute_table, 'attributes': self.attribute_table,
                   'database': self.open_database,
                   'object': self.attribute_table, 'style': self.style_layer, 'classification': self.style_layer,
                   'theme': self.toggle_theme, 'measure': self.measure, 'points': self.point_tools,
                   'remove': self.remove_layer, 'properties': self.properties, 'run': self.run_analysis, 'settings': self.settings}
        try:
            if kind in actions: actions[kind]()
        except Exception as error: self._error(str(error))

    # Otwiera formularz połączenia z PostGIS.
    def open_database(self):
        from .database_dialog import DatabaseDialog
        if self.project is None:
            self.state.setText('Poczekaj na wczytanie projektu.'); return
        if not hasattr(self, 'database_dialog'):
            self.database_dialog = DatabaseDialog(parent=self)
            self.database_dialog.layer_ready.connect(self.add_definition)
        self.database_dialog.bounds = self.map_widget.last_state.get('bounds')
        self.database_dialog.weights = self.analysis.weights()
        self.database_dialog.in_view.setEnabled(self.database_dialog.bounds is not None and not self.database_dialog.busy)
        self.database_dialog.show(); self.database_dialog.raise_(); self.database_dialog.activateWindow()

    # Otwiera wybór pliku i importuje wskazaną warstwę.
    def add_layer(self):
        filename, _ = QFileDialog.getOpenFileName(self, 'Dodaj warstwę', '', 'Dane wektorowe (*.shp *.geojson *.json *.gpkg)')
        if not filename: return
        table = None; crs = None
        # Łączy zdarzenia interfejsu z funkcjami obsługi.
        if filename.lower().endswith('.gpkg'):
            with sqlite3.connect(Path(filename).resolve().as_uri() + '?mode=ro', uri=True) as conn:
                tables = [r[0] for r in conn.execute('SELECT table_name FROM gpkg_geometry_columns')]
            if not tables: raise ValueError('GeoPackage nie zawiera warstw wektorowych.')
            table, ok = QInputDialog.getItem(self, 'GeoPackage', 'Warstwa:', tables, editable=False)
            if not ok: return
        # Łączy zdarzenia interfejsu z funkcjami obsługi.
        if filename.lower().endswith('.shp') and not Path(filename).with_suffix('.prj').exists():
            crs, ok = QInputDialog.getText(self, 'Brak pliku PRJ', 'Podaj źródłowy układ (np. EPSG:2180):')
            if not ok or not crs: return
        from .main_window import Task
        self.import_task = Task(lambda: import_vector(filename, table, crs))
        self.import_task.signals.finished.connect(self.add_definition); self.import_task.signals.error.connect(self._error)
        # Uruchamia zadanie w tle bez blokowania okna.
        self.state.setText('Importowanie warstwy…'); self.pool.start(self.import_task)

    # Dodaje definicję warstwy do projektu, mapy i drzewa.
    def add_definition(self, layer):
        self.project['layers'].append(layer); self.layers.set_project(self.project, self.map_widget.offline)
        self.map_widget.send('add_layer', layer); self.map_widget.send('fit', {'id': layer['id']})

    # Zmienia kolejność warstw w danych projektu i na mapie.
    def reorder_layers(self, keys):
        by_id = {l['id']: l for l in self.project['layers']}
        self.project['layers'] = [by_id[k] for k in keys if k in by_id]
        self.map_widget.send('order', {'ids': keys})

    # Usuwa wybraną warstwę z bieżącej sesji mapy.
    def remove_layer(self):
        layer = self.active_layer()
        if not layer: return
        self.project['layers'].remove(layer); self.map_widget.send('remove_layer', {'id': layer['id']})
        self.layers.set_project(self.project, self.map_widget.offline)

    # Wyznaczam layer: wyszukuje definicję aktualnie zaznaczonej warstwy.
    def properties(self):
        layer = self.active_layer()
        if layer:
            QMessageBox.information(self, 'Właściwości warstwy', f"{layer['title']}\nObiekty: {layer['count']}\nŹródło: EPSG:{layer['source_epsg']}\nMapa: EPSG:3857\n" + ', '.join(layer['geojson']['features'][0]['properties']))

    # Tworzę i konfiguruję elementy interfejsu: chooser, current.
    def layer_chooser(self, form):
        chooser = QComboBox()
        for layer in self.project['layers']: chooser.addItem(layer['title'], layer['id'])
        current = self.active_layer()
        if current: chooser.setCurrentIndex(chooser.findData(current['id']))
        form.addRow('Warstwa', chooser); return chooser

    # Otwiera tabelę atrybutów z filtrowaniem i sortowaniem.
    def attribute_table(self):
        if not self.active_layer(): return
        dialog = QDialog(self); dialog.setWindowTitle('Tabela atrybutów i wyszukiwanie'); dialog.resize(1000, 600)
        layout = QVBoxLayout(dialog); form = QFormLayout(); chooser = self.layer_chooser(form); layout.addLayout(form)
        row = QHBoxLayout(); field = QComboBox(); operator = QComboBox(); operator.addItems(['zawiera', '=', '>', '<', '>=', '<='])
        query = QLineEdit(); query.setPlaceholderText('Wartość atrybutu…'); query.setClearButtonEnabled(True)
        row.addWidget(field); row.addWidget(operator); row.addWidget(query, 1); layout.addLayout(row)
        table = QTableView(); table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QTableView.SelectionMode.SingleSelection); table.setSortingEnabled(True); layout.addWidget(table, 1)
        count = QLabel(); layout.addWidget(count)
        proxy = AttributeFilter(dialog)
        def update():
            proxy.field = field.currentData(); proxy.operator = operator.currentText(); proxy.query = query.text().strip()
            proxy.invalidateFilter(); count.setText(f'{proxy.rowCount()} z {proxy.sourceModel().rowCount()} obiektów')
        def load():
            layer = next(l for l in self.project['layers'] if l['id'] == chooser.currentData())
            model = AttributeModel(layer['geojson']['features'], dialog); proxy.setSourceModel(model); table.setModel(proxy)
            field.blockSignals(True); field.clear(); field.addItem('Wszystkie pola', None)
            for key in model.fields: field.addItem(key, key)
            field.blockSignals(False); update()
        # Wysyła polecenia aktualizacji do mapy JavaScript.
        def zoom():
            selected = table.selectionModel().selectedRows()
            if selected:
                index = proxy.mapToSource(selected[0]).row()
                self.map_widget.send('feature', {'id': chooser.currentData(), 'index': index})
        chooser.currentIndexChanged.connect(load); query.textChanged.connect(update)
        field.currentIndexChanged.connect(update); operator.currentIndexChanged.connect(update)
        table.doubleClicked.connect(zoom)
        button = QPushButton('Zoom do zaznaczonego obiektu'); button.clicked.connect(zoom); layout.addWidget(button)
        load(); dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose); self.dialogs.append(dialog); dialog.show()

    # Otwiera ustawienia kolorów, zakresu i klasyfikacji warstwy.
    def style_layer(self):
        if not self.active_layer(): return
        dialog = QDialog(self); dialog.setWindowTitle('Styl i klasyfikacja'); dialog.setMinimumWidth(500)
        form = QFormLayout(dialog); chooser = self.layer_chooser(form)
        field = QComboBox(); form.addRow('Kolorowanie według', field)
        colors = {}
        # Tworzę i konfiguruję elementy interfejsu: przycisk, colors[key], color.
        def color_button(key, label, default):
            button = QPushButton(); colors[key] = default
            def refresh(): button.setText(colors[key]); button.setStyleSheet(f'background:{colors[key]};color:{"black" if QColor(colors[key]).lightness()>140 else "white"}')
            def pick():
                color = QColorDialog.getColor(QColor(colors[key]), dialog)
                if color.isValid(): colors[key] = color.name(); refresh()
            button.clicked.connect(pick); form.addRow(label, button); refresh()
            return refresh
        refresh_color = color_button('color', 'Obrys / kolor jednolity', '#247ba0')
        refresh_low = color_button('low', 'Kolor minimum', '#fff7bc')
        refresh_high = color_button('high', 'Kolor maksimum', '#d7301f')
        minimum = QDoubleSpinBox(); maximum = QDoubleSpinBox()
        for control in [minimum, maximum]: control.setRange(-1e15, 1e15); control.setDecimals(8)
        form.addRow('Minimum', minimum); form.addRow('Maksimum', maximum)
        classes = QSpinBox(); classes.setRange(0, 20); classes.setSpecialValueText('Gradient ciągły'); form.addRow('Liczba klas', classes)
        width = QDoubleSpinBox(); width.setRange(0, 12); width.setValue(1.5); form.addRow('Grubość linii', width)
        opacity = QDoubleSpinBox(); opacity.setRange(0, 1); opacity.setSingleStep(.1); opacity.setValue(.8); form.addRow('Przezroczystość (1 = pełne krycie)', opacity)
        def layer(): return next(l for l in self.project['layers'] if l['id'] == chooser.currentData())
        def bounds():
            values = [f['properties'].get(field.currentData()) for f in layer()['geojson']['features']]
            values = [v for v in values if isinstance(v, (int, float)) and math.isfinite(v)]
            if values: minimum.setValue(min(values)); maximum.setValue(max(values))
        def load():
            current = layer(); style = current.get('style', {})
            field.blockSignals(True); field.clear(); field.addItem('Kolor jednolity', '')
            keys = list(dict.fromkeys(k for f in current['geojson']['features'] for k,v in f['properties'].items() if isinstance(v,(float,int))))
            for key in keys: field.addItem(key, key)
            index = field.findData(style.get('field', 'ipt' if current['kind'] == 'ipt' else ''))
            field.setCurrentIndex(max(0,index)); field.blockSignals(False); bounds()
            for key in colors: colors[key] = style.get(key, colors[key])
            refresh_color(); refresh_low(); refresh_high()
            minimum.setValue(style.get('minimum', minimum.value())); maximum.setValue(style.get('maximum', maximum.value()))
            width.setValue(style.get('weight', 1.5)); opacity.setValue(style.get('opacity', .8)); classes.setValue(style.get('classes', 0))
        chooser.currentIndexChanged.connect(load); field.currentIndexChanged.connect(bounds)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Apply | QDialogButtonBox.StandardButton.Close | QDialogButtonBox.StandardButton.Reset)
        # Wysyła polecenia aktualizacji do mapy JavaScript.
        def apply():
            if field.currentData() and minimum.value() >= maximum.value():
                QMessageBox.information(dialog, 'Zakres', 'Maksimum musi być większe od minimum.'); return
            current = layer(); current['style'] = dict(colors, field=field.currentData(), minimum=minimum.value(), maximum=maximum.value(), weight=width.value(), opacity=opacity.value(), classes=classes.value())
            self.map_widget.send('style', {'id': current['id'], 'style': current['style']}); self.layers.set_project(self.project, self.map_widget.offline)
        # Wysyła polecenia aktualizacji do mapy JavaScript.
        def reset():
            current = layer(); current.pop('style', None); self.map_widget.send('style', {'id': current['id'], 'style': None})
            self.layers.set_project(self.project, self.map_widget.offline); load()
        # Łączy zdarzenia interfejsu z funkcjami obsługi.
        buttons.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(apply)
        buttons.button(QDialogButtonBox.StandardButton.Reset).clicked.connect(reset)
        buttons.rejected.connect(dialog.reject); form.addRow(buttons); load(); dialog.exec()

    # Opóźnia przeliczenie po zmianie suwaka.
    def schedule_analysis(self):
        if self.analysis.auto.isChecked(): self.analysis_timer.start()

    # Przelicza wyniki w tle i odświeża mapę.
    def run_analysis(self):
        if not self.project: return
        if self.analysis_running: self.analysis_dirty = True; return
        self.analysis_timer.stop(); self.analysis_running = True; self.analysis_dirty = False
        from .main_window import Task
        layers = list(self.project['layers']); weights = self.analysis.weights()
        self.analysis_task = Task(lambda: recalculate(layers, self.project['criteria'], weights))
        self.analysis.result.setText('Przeliczanie…')
        # Wysyła polecenia aktualizacji do mapy JavaScript.
        def finished(results):
            for layer in self.project['layers']:
                result = results.get(layer['id'])
                if not result: continue
                for feature, score in zip(layer['geojson']['features'], result['scores']):
                    props = feature['properties']; props['ipt'] = score
                    for key in list(props):
                        if key.startswith('n_ot_'):
                            criterion = key[2:].rsplit('_', 1)[0]
                            if criterion in weights: props['wk_' + key[2:]] = props[key] * weights[criterion]
                    for key in ['ipt_min_wrazliwosc','ipt_max_wrazliwosc','znak_stabilny']:
                        props.pop(key, None)
                # Wysyła polecenia aktualizacji do mapy JavaScript.
                self.map_widget.send('scores', {'id': layer['id'], 'scores': result['scores'], 'weights': weights})
            values = [s for result in results.values() for s in result['scores']]
            self.analysis.result.setText(f'Przeliczono {len(values)} komórek H3.\nIPT: {min(values):.6f} … {max(values):.6f}')
            self.analysis_running = False
            if self.analysis_dirty: self.analysis_timer.start()
        # Wyznaczam self.analysis_running: wartość False.
        def failed(message):
            self.analysis_running = False; self.analysis.result.setText('Nie udało się przeliczyć.'); self._error(message)
        # Łączy zdarzenia interfejsu z funkcjami obsługi.
        self.analysis_task.signals.finished.connect(finished); self.analysis_task.signals.error.connect(failed); self.pool.start(self.analysis_task)

    # Wyznaczam config: zamienia tekst JSON na obiekty Pythona.
    def settings(self):
        config = json.loads((Path(__file__).resolve().parents[2] / 'app/config/przejezdnosc_wagi.json').read_text(encoding='utf-8'))
        QMessageBox.information(self, 'Model analizy', 'IPT = suma(waga × miara / maksimum) / liczba obecnych kryteriów.\nKryteria o maksimum 0 są pomijane; waga 0 nie usuwa kryterium z dzielnika.\n\n' + '\n'.join(config['assumptions']))

    # Włącza w JavaScripcie narzędzie pomiaru długości.
    def measure(self):
        self.map_widget.send('mode', {'mode': 'measure'})
        self.state.setText('Pomiar: klikaj wierzchołki; dwuklik kończy, Esc czyści.')

    # Wybiera tryb dodawania punktów lub ich zapis do pliku.
    def point_tools(self):
        choice, ok = QInputDialog.getItem(self, 'Punkty', 'Działanie:', ['Dodawaj punkty na mapie', 'Zapisz punkty SHP / GeoJSON', 'Zakończ dodawanie'], editable=False)
        if not ok: return
        # Wysyła polecenia aktualizacji do mapy JavaScript.
        if choice.startswith('Dodawaj'):
            self.map_widget.send('mode', {'mode': 'point'}); self.state.setText('Kliknij mapę, aby dodać punkt; Esc kończy.')
        elif choice.startswith('Zapisz'):
            if not self.points: QMessageBox.information(self, 'Punkty', 'Najpierw dodaj punkty na mapie.'); return
            filename, selected = QFileDialog.getSaveFileName(self, 'Zapisz punkty', 'punkty.shp', 'Shapefile (*.shp);;GeoJSON (*.geojson)')
            if filename:
                if not Path(filename).suffix: filename += '.geojson' if 'GeoJSON' in selected else '.shp'
                save_points(filename, self.points); self.state.setText('Zapisano punkty: ' + filename)
        else: self.map_widget.send('mode', {'mode': ''})

    # Obsługuje pomiar lub dodanie punktu na mapie.
    def map_event(self, payload):
        event = json.loads(payload)
        if event['type'] == 'measurement':
            # Ustawia wyświetlany tekst.
            self.state.setText(f"Długość na mapie: {event['meters']:.2f} m ({event['meters']/1000:.3f} km)")
        # Wysyła polecenia aktualizacji do mapy JavaScript.
        elif event['type'] == 'point':
            name, ok = QInputDialog.getText(self, 'Nowy punkt', 'Nazwa:', text=f'P{len(self.points)+1}')
            if not ok: return
            self.points.append(dict(type='Feature', geometry=dict(type='Point', coordinates=[event['lon'], event['lat']]), properties=dict(id=len(self.points)+1, nazwa=name.strip() or f'P{len(self.points)+1}')))
            layer = definition(self.points[:], 'Punkty użytkownika', key='user_points')
            existing = next((l for l in self.project['layers'] if l['id'] == 'user_points'), None)
            if existing:
                layer['visible'] = existing['visible']; self.project['layers'][self.project['layers'].index(existing)] = layer
                self.map_widget.send('add_layer', layer); self.layers.set_project(self.project, self.map_widget.offline)
            else: self.add_definition(layer)

    # Przełącza jasny i ciemny motyw aplikacji.
    def toggle_theme(self):
        self.dark = not self.dark
        text = (Path(__file__).resolve().parents[1] / 'styles/light.qss').read_text(encoding='utf-8')
        if self.dark:
            text += '\nQWidget {color:#e5eee9;} QMainWindow,QDialog,QDockWidget,QDockWidget > QWidget {background:#202c28;} QToolBar,QTreeWidget,QLineEdit,QComboBox,QAbstractItemView,QSpinBox,QDoubleSpinBox,QPushButton {background:#293b32;color:#e5eee9;} QLabel#brand,QLabel#heroTitle,QLabel#heroSubtitle {color:#e5eee9;} QTreeWidget::item:selected {background:#426851;color:white;} QDockWidget::title,QStatusBar {background:#293b32;color:#e5eee9;} QScrollArea,QScrollArea > QWidget > QWidget {background:#202c28;} QHeaderView::section {background:#293b32;color:white;} QTableView {background:#202c28;color:white;gridline-color:#526258;}'
        QApplication.instance().setStyleSheet(text); self.map_widget.send('theme', {'dark': self.dark})
