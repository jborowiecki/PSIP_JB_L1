from PyQt6.QtCore import QByteArray, Qt
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import QLabel,QToolButton,QMessageBox


PATHS={
 'layers':'<path d="m3 7 9-5 9 5-9 5Z M3 12l9 5 9-5 M3 17l9 5 9-5"/>',
 'export':'<path d="M14 2H5v20h14V7Z M14 2v6h5 M12 18V10 M9 13l3-3 3 3"/>',
 'plus':'<path d="M12 4v16 M4 12h16"/>',
 'search':'<circle cx="10" cy="10" r="6"/><path d="m15 15 6 6"/>',
 'ruler':'<path d="m3 16 13-13 5 5L8 21Z M10 9l3 3 M14 5l3 3 M6 13l3 3"/>',
 'point':'<path d="M12 22s8-8 8-14a8 8 0 0 0-16 0c0 6 8 14 8 14Z"/><circle cx="12" cy="8" r="3"/>',
 'home':'<path d="m3 11 9-8 9 8 M5 10v11h14V10 M10 21v-7h4v7"/>',
 'scale':'<path d="M3 5h18v14H3Z M6 5v5 M10 5v3 M14 5v5 M18 5v3"/>',
 'analysis':'<path d="M5 3v18 M12 3v18 M19 3v18"/><circle cx="5" cy="8" r="2" fill="white"/><circle cx="12" cy="16" r="2" fill="white"/><circle cx="19" cy="10" r="2" fill="white"/>',
 'theme':'<path d="M20 15A9 9 0 0 1 9 4a9 9 0 1 0 11 11Z"/>',
 'user':'<circle cx="12" cy="7" r="4"/><path d="M4 22v-3a8 8 0 0 1 16 0v3"/>',
 'logout':'<path d="M10 3H3v18h7 M8 12h14 M17 7l5 5-5 5"/>',
 'style':'<path d="m4 18 9-14 7 7-14 9Z M3 22h18"/>',
 'target':'<circle cx="12" cy="12" r="7"/><path d="M12 1v6 M12 17v6 M1 12h6 M17 12h6"/>',
}


# Buduje ikonę interfejsu z grafiki SVG.
def icon(name,color='#244c40'):
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{PATHS[name]}</svg>'
    pix=QPixmap();pix.loadFromData(QByteArray(svg.encode()),'SVG')
    return QIcon(pix)


# Tworzy przycisk narzędzia, nadaje ikonę i podłącza obsługę kliknięcia.
def tool(text,kind,callback,tooltip=None,primary=False):
    button=QToolButton()
    button.setText(text);button.setIcon(icon(kind,'#ffffff' if primary else '#244c40'))
    button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    button.setToolTip(tooltip or text)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    if primary:button.setObjectName('primaryTool')
    button.clicked.connect(callback)
    return button


# Tworzy etykietę z pomocniczym stylem tekstu.
def caption(text):
    label=QLabel(text);label.setObjectName('caption');label.setWordWrap(True)
    return label


# Wywołuje funkcję lub metodę QMessageBox.information.
def future(parent):
    QMessageBox.information(parent,'Funkcja w przygotowaniu','Funkcja zostanie zaimplementowana w kolejnej wersji.\nTa operacja nie zmienia danych ani wyników analizy.')
