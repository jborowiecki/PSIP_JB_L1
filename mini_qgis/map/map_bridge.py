"""Jawny protokół sygnałów pomiędzy Pythonem a lokalną stroną mapy."""
from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot


class MapBridge(QObject):
    command = pyqtSignal(str)
    ready_received = pyqtSignal()
    position_received = pyqtSignal(float, float, float, float)
    state_received = pyqtSignal(str)
    snapshot_received = pyqtSignal(str)
    event_received = pyqtSignal(str)

    # Emituje sygnał Qt i przekazuje dane podłączonym odbiorcom.
    @pyqtSlot(str)
    def event(self, payload):
        self.event_received.emit(payload)

    # Emituje sygnał Qt i przekazuje dane podłączonym odbiorcom.
    @pyqtSlot()
    def ready(self):
        self.ready_received.emit()

    # Emituje sygnał Qt i przekazuje dane podłączonym odbiorcom.
    @pyqtSlot(float, float, float, float)
    def cursor(self, longitude, latitude, x, y):
        self.position_received.emit(longitude, latitude, x, y)

    # Emituje sygnał Qt i przekazuje dane podłączonym odbiorcom.
    @pyqtSlot(str)
    def viewport(self, state):
        self.state_received.emit(state)

    # Emituje sygnał Qt i przekazuje dane podłączonym odbiorcom.
    @pyqtSlot(str)
    def snapshot(self, payload):
        self.snapshot_received.emit(payload)
