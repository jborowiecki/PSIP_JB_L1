from PyQt6.QtCore import Qt,pyqtSignal
from PyQt6.QtWidgets import QFrame,QHBoxLayout,QLabel,QLineEdit,QPushButton,QVBoxLayout,QWidget
from .widgets import caption,icon


class LoginView(QWidget):
    entered=pyqtSignal(str)

    def __init__(self,parent=None):
        # Tworzy ekran logowania i główny układ.
        super().__init__(parent);self.setObjectName('loginScreen')
        outer=QHBoxLayout(self);outer.setContentsMargins(80,60,80,60);outer.setSpacing(70)
        brand=QVBoxLayout();brand.addStretch()
        logo=QLabel();logo.setPixmap(icon('layers','#24694d').pixmap(54,54));brand.addWidget(logo)
        title=QLabel('Mini QGIS');title.setObjectName('heroTitle');brand.addWidget(title)
        # Dodaje nazwę projektu i opis aplikacji.
        subtitle=QLabel('Analiza przejezdności\nterenu');subtitle.setObjectName('heroSubtitle');brand.addWidget(subtitle)
        brand.addSpacing(18);brand.addWidget(caption('POWIAT SOCHACZEWSKI · PSIP'))
        brand.addSpacing(25)
        description=QLabel('Twoje dane. Czytelna mapa.\nGotowy eksport do PDF.');description.setObjectName('heroDescription');brand.addWidget(description)
        brand.addStretch();brand.addWidget(caption('Dane projektu pozostają na Twoim komputerze.'))
        outer.addLayout(brand,1)
        # Tworzy kartę formularza logowania.
        card=QFrame();card.setObjectName('loginCard');card.setMaximumWidth(410);card.setMinimumWidth(350)
        form=QVBoxLayout(card);form.setContentsMargins(34,34,34,34);form.setSpacing(14)
        badge=QLabel('LOGOWANIE');badge.setObjectName('badge');form.addWidget(badge)
        heading=QLabel('Witaj w projekcie');heading.setObjectName('dialogTitle');form.addWidget(heading)
        form.addWidget(caption('Wprowadź login i hasło, aby otworzyć mapę.'))
        # Dodaje login, maskowane hasło i komunikat błędu.
        form.addSpacing(10);form.addWidget(QLabel('Login'))
        self.username=QLineEdit();self.username.setPlaceholderText('Login');self.username.setAccessibleName('Login');form.addWidget(self.username)
        form.addWidget(QLabel('Hasło'))
        self.password=QLineEdit();self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText('Hasło');self.password.setAccessibleName('Hasło');form.addWidget(self.password)
        self.error=QLabel();self.error.setWordWrap(True);self.error.setAccessibleName('Błąd logowania');self.error.setStyleSheet('color: #b42318;');form.addWidget(self.error)
        # Łączy przycisk i klawisz Enter ze sprawdzeniem danych.
        button=QPushButton('Zaloguj');button.setObjectName('primary');button.setMinimumHeight(42);button.setToolTip('Zaloguj się do Mini QGIS')
        button.clicked.connect(self.enter);form.addWidget(button)
        self.username.returnPressed.connect(self.enter);self.password.returnPressed.connect(self.enter)
        form.addWidget(caption('Lokalne konto projektu PSIP.'))
        outer.addWidget(card,0,Qt.AlignmentFlag.AlignVCenter)

    def enter(self):
        # Sprawdza dane psip/psip; błędne blokują wejście, poprawne otwierają mapę.
        if self.username.text() != 'psip' or self.password.text() != 'psip':
            self.error.setText('Nieprawidłowy login lub hasło.')
            self.password.clear();self.password.setFocus()
            return
        self.error.clear();self.password.clear();self.entered.emit('psip')

    def reset(self):
        # Czyści formularz i ustawia fokus w polu loginu.
        self.username.clear();self.password.clear();self.error.clear()
        self.username.setFocus()
