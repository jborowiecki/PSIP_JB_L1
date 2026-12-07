from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import QAbstractItemView, QInputDialog, QLineEdit, QMenu, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget
from .widgets import caption, tool

# Rysuje małą próbkę koloru do legendy drzewa warstw.
def swatch(color, line=False):
    pix = QPixmap(20, 14); pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix); painter.setPen(QColor(color)); painter.setBrush(QColor(color))
    if line: painter.drawLine(1, 7, 18, 7)
    else: painter.drawRect(1, 1, 17, 11)
    painter.end(); return QIcon(pix)

class LayerTree(QTreeWidget):
    reordered = pyqtSignal()
    # Obsługuje upuszczenie elementu drzewa i zgłasza zmianę kolejności.
    def dropEvent(self, event):
        target = self.itemAt(event.position().toPoint())
        if target and target.data(0, Qt.ItemDataRole.UserRole) and self.dropIndicatorPosition() == QAbstractItemView.DropIndicatorPosition.OnItem:
            event.ignore(); return
        super().dropEvent(event); self.reordered.emit()

class LayerPanel(QWidget):
    visibility = pyqtSignal(str, bool)
    fit_requested = pyqtSignal(str)
    future_requested = pyqtSignal(str)
    order_changed = pyqtSignal(list)

    def __init__(self, parent=None):
        super().__init__(parent); self.project = None; self.offline = False
        layout = QVBoxLayout(self)
        self.filter = QLineEdit(); self.filter.setPlaceholderText('Filtruj warstwy…'); self.filter.setClearButtonEnabled(True); layout.addWidget(self.filter)
        self.tree = LayerTree(); self.tree.setHeaderHidden(True); self.tree.setIndentation(16)
        self.tree.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove); self.tree.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        # Łączy zdarzenia interfejsu z funkcjami obsługi.
        self.tree.itemChanged.connect(self._changed); self.tree.customContextMenuRequested.connect(self._menu)
        self.tree.reordered.connect(self._reordered); layout.addWidget(self.tree, 1)
        self.summary = caption(''); layout.addWidget(self.summary)
        layout.addWidget(tool('Dodaj warstwę', 'plus', lambda: self.future_requested.emit('add')))
        layout.addWidget(tool('Nowa grupa', 'layers', self.add_group)); self.filter.textChanged.connect(self._filter)

    # Odczytuje identyfikator warstwy zapisany w danych elementu drzewa.
    def current_id(self):
        item = self.tree.currentItem()
        return item.data(0, Qt.ItemDataRole.UserRole) if item else None

    # Aktualizuje dane projektu w mapie lub panelu warstw.
    def set_project(self, project, offline=False):
        self.project = project; self.offline = offline
        self.tree.blockSignals(True); self.tree.clear(); groups = {}
        for layer in reversed(project['layers']):
            group = layer.get('group', 'Wyniki przejezdności' if layer['kind'] == 'ipt' else 'Warstwy mapy')
            if group not in groups:
                groups[group] = QTreeWidgetItem(self.tree, [group]); groups[group].setExpanded(True)
                groups[group].setFlags(groups[group].flags() | Qt.ItemFlag.ItemIsEditable)
            item = QTreeWidgetItem(groups[group], [layer['title']]); item.setData(0, Qt.ItemDataRole.UserRole, layer['id'])
            item.setFlags((item.flags() | Qt.ItemFlag.ItemIsUserCheckable) & ~Qt.ItemFlag.ItemIsDropEnabled)
            item.setCheckState(0, Qt.CheckState.Checked if layer['visible'] else Qt.CheckState.Unchecked)
            item.setToolTip(0, f"{layer['count']} obiektów · EPSG:{layer['source_epsg']}\nWyższe warstwy zasłaniają niższe. Przeciągnij, aby zmienić kolejność.")
            style = layer.get('style', {}); color = style.get('color', '#263f36' if layer['kind'] == 'boundary' else '#247ba0')
            item.setIcon(0, swatch(color))
            legends = []
            if layer['kind'] == 'ipt' and not style:
                legends = [('−1 · niższy IPT', '#ff0000'), ('0', '#ffffff'), ('+1 · wyższy IPT', '#00ff00')]
            elif style.get('field'):
                legends = [(f"{style['minimum']:g} · {style['field']}", style['low']), (f"{style['maximum']:g}", style['high'])]
            for text, color in legends:
                child = QTreeWidgetItem(item, [text]); child.setIcon(0, swatch(color)); child.setFlags(Qt.ItemFlag.ItemIsEnabled)
        osm = QTreeWidgetItem(self.tree, ['OpenStreetMap']); osm.setData(0, Qt.ItemDataRole.UserRole, 'osm')
        osm.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
        osm.setCheckState(0, Qt.CheckState.Checked if project.get('basemap', not offline) else Qt.CheckState.Unchecked); osm.setDisabled(offline)
        self.summary.setText(f"{len(project['layers'])} warstw · przeciągnij, aby ustawić kolejność")
        self.tree.blockSignals(False); self._filter(self.filter.text())

    # Emituje zmianę widoczności po zaznaczeniu pola przy warstwie.
    def _changed(self, item, column):
        key = item.data(0, Qt.ItemDataRole.UserRole)
        if key: self.visibility.emit(key, item.checkState(0) == Qt.CheckState.Checked)

    # Odczytuje kolejność i grupy z drzewa, po czym emituje kolejność rysowania.
    def _reordered(self):
        keys = []
        # Wyznaczam key: wywołuje funkcję lub metodę item.data.
        def walk(item, group='Warstwy mapy'):
            key = item.data(0, Qt.ItemDataRole.UserRole)
            if key and key != 'osm':
                keys.append(key)
                for layer in self.project['layers']:
                    if layer['id'] == key: layer['group'] = group
            elif not key:
                for i in range(item.childCount()): walk(item.child(i), item.text(0))
        for i in range(self.tree.topLevelItemCount()): walk(self.tree.topLevelItem(i))
        self.order_changed.emit(list(reversed(keys)))

    # Pyta o nazwę i tworzy edytowalną grupę w drzewie warstw.
    def add_group(self):
        name, ok = QInputDialog.getText(self, 'Nowa grupa', 'Nazwa grupy:')
        if ok and name.strip():
            item = QTreeWidgetItem(self.tree, [name.strip()]); item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable); item.setExpanded(True)

    # Rekurencyjnie ukrywa elementy drzewa niepasujące do wpisanego tekstu.
    def _filter(self, text):
        def visit(item, parent_matches=False):
            matches = parent_matches or text.casefold() in item.text(0).casefold()
            children = [visit(item.child(i), matches) for i in range(item.childCount())]
            visible = matches or any(children); item.setHidden(not visible); return visible
        for i in range(self.tree.topLevelItemCount()): visit(self.tree.topLevelItem(i))

    # Otwiera menu kontekstowe zaznaczonej warstwy.
    def _menu(self, point):
        item = self.tree.itemAt(point)
        if item is None: return
        self.tree.setCurrentItem(item); key = item.data(0, Qt.ItemDataRole.UserRole)
        if not key or key == 'osm': return
        menu = QMenu(self); zoom = menu.addAction('Zoom do warstwy'); zoom.triggered.connect(lambda: self.fit_requested.emit(key))
        for title, kind in [('Tabela i wyszukiwanie', 'attributes'), ('Właściwości', 'properties'), ('Styl i klasyfikacja', 'style'), ('Usuń warstwę', 'remove')]:
            action = menu.addAction(title); action.triggered.connect(lambda checked=False, k=kind: self.future_requested.emit(k))
        menu.exec(self.tree.viewport().mapToGlobal(point))
