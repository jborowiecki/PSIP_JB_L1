from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSlider, QVBoxLayout, QWidget
from .widgets import caption
from ..services.criterion_labels import criterion_label

class AnalysisPanel(QWidget):
    future_requested = pyqtSignal(str)
    changed = pyqtSignal()

    def __init__(self, parent=None):
        # Tworzy panel wag i przełącznik automatycznej analizy.
        super().__init__(parent)
        self.rows = []; self.criteria = []; self.controls = {}
        layout = QVBoxLayout(self)
        layout.addWidget(caption('Wagi: −1 utrudnia, +1 sprzyja. Normalizacja maksimum powiatowym i dzielnik zgodny z modelem projektu.'))
        self.total = QLabel(); layout.addWidget(self.total)
        self.auto = QCheckBox('Przeliczaj po zmianie suwaka'); self.auto.setChecked(True); layout.addWidget(self.auto)
        # Dodaje przewijaną listę kryteriów.
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        self.container = QWidget(); self.content = QVBoxLayout(self.container)
        scroll.setWidget(self.container); layout.addWidget(scroll, 1)
        # Dodaje przyciski resetu, przeliczenia i ustawień.
        for text, slot in [('Przywróć wagi domyślne', self.reset), ('Przelicz analizę', lambda: self.future_requested.emit('run')), ('Ustawienia i opis modelu', lambda: self.future_requested.emit('settings'))]:
            button = QPushButton(text); button.clicked.connect(slot); layout.addWidget(button)
        self.result = QLabel('Wyniki: zapisany indeks IPT.'); self.result.setWordWrap(True); layout.addWidget(self.result)

    def set_criteria(self, criteria):
        self.criteria = criteria
        # Usuwa poprzednie kontrolki przed odbudową listy.
        while self.content.count():
            item = self.content.takeAt(0)
            if item.widget(): item.widget().deleteLater()
            if item.layout():
                while item.layout().count():
                    child = item.layout().takeAt(0)
                    if child.widget(): child.widget().deleteLater()
        self.rows = []; self.controls = {}
        # Tworzy opis i suwak wagi dla każdego kryterium.
        for criterion in criteria:
            label = QLabel(criterion_label(criterion)); label.setWordWrap(True)
            label.setToolTip(criterion['id'] + '\n' + criterion['reason']); self.content.addWidget(label)
            row = QHBoxLayout(); slider = QSlider(Qt.Orientation.Horizontal); slider.setRange(-100, 100)
            value = round(criterion['weight'] * 100); slider.setValue(value)
            output = QLabel(f'{value / 100:+.2f}'); output.setMinimumWidth(48)
            row.addWidget(slider); row.addWidget(output); self.content.addLayout(row)
            # Odświeża wartość wagi i zgłasza potrzebę przeliczenia.
            slider.valueChanged.connect(lambda v, out=output: (out.setText(f'{v / 100:+.2f}'), self._total(), self.changed.emit()))
            self.rows.append((slider, value)); self.controls[criterion['id']] = slider
        self.content.addStretch(); self._total()

    # Odczytuje wagi w zakresie od -1 do 1.
    def weights(self): return {key: slider.value() / 100 for key, slider in self.controls.items()}

    # Wyświetla sumę wag.
    def _total(self):
        self.total.setText(f'Suma wag: {sum(s.value() for s, _ in self.rows) / 100:+.2f} (bez wymogu sumy 1)')

    # Przywraca domyślne wagi i zgłasza zmianę.
    def reset(self):
        self.set_criteria(self.criteria); self.changed.emit()
