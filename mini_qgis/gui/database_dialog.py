"""Asynchronous connection, selection and import of existing PostGIS layers."""
import os

from PyQt6.QtCore import QThreadPool, pyqtSignal
from PyQt6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
    QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox, QCheckBox,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..services.postgis_service import ConnectionSettings, list_layers, load_layer


class DatabaseDialog(QDialog):
    layer_ready = pyqtSignal(object)

    def __init__(self, bounds=None, settings=None, parent=None, weights=None):
        super().__init__(parent); self.setWindowTitle('Baza danych · PostgreSQL / Docker'); self.resize(820, 650)
        self.bounds = bounds; self.metadata = []; self.tasks = []; self.busy = False
        self.weights = weights
        self.pool = QThreadPool.globalInstance(); self.connection = None
        previous = settings or ConnectionSettings(password=os.environ.get('PGPASSWORD', 'psip'))
        layout = QVBoxLayout(self)
        intro = QLabel('Połącz się z PostgreSQL/PostGIS i wczytaj wybrane warstwy do mapy. Połączenie służy wyłącznie do odczytu danych.')
        intro.setWordWrap(True); layout.addWidget(intro)
        self.form_widget = QWidget(); form = QFormLayout(self.form_widget); layout.addWidget(self.form_widget)
        self.transport = QComboBox(); self.transport.addItems(['PostgreSQL · host i port', 'Docker · lokalny kontener'])
        self.transport.setCurrentIndex(1 if previous.transport == 'docker' else 0); form.addRow('Sposób połączenia', self.transport)
        address = QHBoxLayout(); self.host = QLineEdit(previous.host); self.port = QSpinBox(); self.port.setRange(1, 65535); self.port.setValue(previous.port)
        address.addWidget(self.host, 1); address.addWidget(self.port); form.addRow('Host i port', address)
        self.container = QLineEdit(previous.container); self.container.setPlaceholderText('Nazwa kontenera z docker ps'); form.addRow('Kontener Docker', self.container)
        self.database = QLineEdit(previous.database); form.addRow('Baza danych', self.database)
        self.user = QLineEdit(previous.user); form.addRow('Użytkownik', self.user)
        self.password = QLineEdit(previous.password); self.password.setEchoMode(QLineEdit.EchoMode.Password); form.addRow('Hasło', self.password)
        self.client = QLineEdit(previous.client); self.client.setPlaceholderText('Automatyczne wykrywanie klienta psql')
        client_row = QHBoxLayout(); client_row.addWidget(self.client, 1)
        browse = QPushButton('Wskaż psql.exe'); browse.clicked.connect(self.browse_client); client_row.addWidget(browse); form.addRow('Klient PostgreSQL', client_row)
        self.connect_button = QPushButton('Połącz i pokaż warstwy'); self.connect_button.clicked.connect(self.connect_database); layout.addWidget(self.connect_button)
        self.table = QTableWidget(0, 5); self.table.setHorizontalHeaderLabels(['Schemat', 'Warstwa', 'Geometria', 'EPSG', 'Kolumna geometrii'])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); layout.addWidget(self.table, 1)
        filters = QHBoxLayout(); self.limit = QSpinBox(); self.limit.setRange(0, 500000); self.limit.setValue(50000); self.limit.setSpecialValueText('Wszystkie')
        filters.addWidget(QLabel('Maks. obiektów na warstwę:')); filters.addWidget(self.limit)
        self.in_view = QCheckBox('Tylko bieżący zasięg mapy'); self.in_view.setEnabled(bounds is not None); filters.addWidget(self.in_view); filters.addStretch(); layout.addLayout(filters)
        note = QLabel('Limit 0 = wszystkie obiekty. Wczytanie stanowi obraz danych w chwili odczytu; ponowne wczytanie pobiera aktualny stan bazy. Hasło pozostaje wyłącznie w pamięci aplikacji.')
        note.setWordWrap(True); layout.addWidget(note)
        self.status = QLabel('Domyślne ustawienia odpowiadają lokalnej bazie projektu PSIP (port 5444).'); self.status.setWordWrap(True); layout.addWidget(self.status)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        self.import_button = QPushButton('Wczytaj zaznaczone warstwy'); self.import_button.setEnabled(False)
        self.import_button.clicked.connect(self.import_layers); buttons.addButton(self.import_button, QDialogButtonBox.ButtonRole.ActionRole)
        buttons.rejected.connect(self.reject); layout.addWidget(buttons)
        self.transport.currentIndexChanged.connect(self.transport_changed); self.transport_changed()

    # Otwiera wybór pliku wykonywalnego klienta psql.
    def browse_client(self):
        filename, _ = QFileDialog.getOpenFileName(self, 'Wskaż klienta PostgreSQL', '', 'Klient psql (psql.exe);;Wszystkie pliki (*)')
        if filename: self.client.setText(filename)

    # Dostosowuje aktywność pól do transportu przez host/port albo Docker.
    def transport_changed(self):
        docker = self.transport.currentIndex() == 1
        self.host.setEnabled(not docker); self.port.setEnabled(not docker); self.client.setEnabled(not docker); self.container.setEnabled(docker)

    # Kończę tę funkcję i zwracam: tworzy obiekt: dane połączenia z bazą; hasło nie jest pokazywane przez repr.
    def settings(self):
        return ConnectionSettings(host=self.host.text().strip(), port=self.port.value(),
            database=self.database.text().strip(), user=self.user.text().strip(), password=self.password.text(),
            transport='docker' if self.transport.currentIndex() else 'postgres', container=self.container.text().strip(), client=self.client.text().strip())

    # Blokuje lub odblokowuje formularz na czas operacji w tle.
    def set_busy(self, busy):
        self.busy = busy; self.form_widget.setEnabled(not busy); self.table.setEnabled(not busy)
        self.connect_button.setEnabled(not busy); self.import_button.setEnabled(not busy and bool(self.metadata))
        self.limit.setEnabled(not busy); self.in_view.setEnabled(not busy and self.bounds is not None)

    # Zleca funkcję do wykonania w tle i podłącza obsługę wyniku lub błędu.
    def task(self, function, callback):
        from .main_window import Task
        task = Task(function); self.tasks.append(task)
        task.signals.finished.connect(callback); task.signals.error.connect(self.failed); self.pool.start(task)

    # Ustawia wyświetlany tekst.
    def failed(self, text):
        self.status.setText(text); self.set_busy(False)

    # Odczytuje ustawienia i zleca pobranie dostępnych warstw z bazy.
    def connect_database(self):
        settings = self.settings()
        if not settings.database or not settings.user:
            self.status.setText('Podaj nazwę bazy i użytkownika.'); return
        self.set_busy(True); self.metadata = []; self.table.setRowCount(0)
        self.status.setText('Łączenie z bazą i odczytywanie listy warstw…')
        # Tworzę i konfiguruję elementy interfejsu: self.connection, self.metadata.
        def loaded(metadata):
            self.connection = settings; self.metadata = metadata; self.table.setRowCount(len(metadata))
            for row, layer in enumerate(metadata):
                for column, key in enumerate(['schema_name','table_name','geometry_type','srid','geometry_column']):
                    self.table.setItem(row, column, QTableWidgetItem(str(layer[key])))
            self.table.resizeColumnsToContents()
            self.status.setText(f'Połączono. Dostępne warstwy: {len(metadata)}.' if metadata else 'Połączono. Brak dostępnych warstw PostGIS dla tego użytkownika.')
            self.set_busy(False)
        # Zleca funkcję do wykonania w tle i podłącza obsługę wyniku lub błędu.
        self.task(lambda: list_layers(settings), loaded)

    # Wczytuje warstwy i przygotowuje je do dalszej pracy.
    def import_layers(self):
        if self.settings() != self.connection:
            self.status.setText('Ustawienia połączenia zostały zmienione. Kliknij „Połącz i pokaż warstwy” ponownie.'); return
        rows = sorted({index.row() for index in self.table.selectionModel().selectedRows()})
        if not rows: self.status.setText('Zaznacz co najmniej jedną warstwę.'); return
        self.set_busy(True); settings = self.connection
        limit = self.limit.value(); bounds = self.bounds if self.in_view.isChecked() else None
        selected = [dict(self.metadata[row]) for row in rows]
        weights = dict(self.weights) if self.weights else None
        self.status.setText(f'Wczytywanie {len(selected)} warstw…')
        # Import each layer independently so an empty or unsupported layer does not discard the others.
        # Wyznaczam (layers, errors): tworzy krotkę (kolekcję niezmienną): [], [].
        def work():
            layers, errors = [], []
            for metadata in selected:
                try: layers.append(load_layer(settings, metadata, limit, bounds, weights=weights))
                except Exception as error: errors.append(f"{metadata['schema_name']}.{metadata['table_name']}: {error}")
            return layers, errors
        def imported(result):
            layers, errors = result
            for layer in layers: self.layer_ready.emit(layer)
            truncated = sum(layer['truncated'] for layer in layers)
            message = f'Wczytano warstw: {len(layers)}.'
            if truncated: message += f' Warstwy ograniczone limitem: {truncated}; ich nazwy zawierają [limit]. Ustaw 0, aby wczytać całość.'
            if errors: message += '\n' + '\n'.join(errors)
            if any(layer.get('kind') == 'ipt' for layer in layers):
                message += '\nWyniki IPT otrzymały styl czerwony–biały–zielony.'
            self.status.setText(message); self.set_busy(False)
        # Zleca funkcję do wykonania w tle i podłącza obsługę wyniku lub błędu.
        self.task(work, imported)

    # Obsługuje anulowanie okna; formularz bazy sprawdza trwającą pracę.
    def reject(self):
        if self.busy:
            self.status.setText('Poczekaj na zakończenie odczytu (maks. 45 s na warstwę).'); return
        super().reject()
