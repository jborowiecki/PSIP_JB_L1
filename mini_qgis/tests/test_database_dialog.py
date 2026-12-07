import time
import unittest
from unittest.mock import patch

from PyQt6.QtWidgets import QApplication
from mini_qgis.gui.database_dialog import DatabaseDialog
from mini_qgis.services.postgis_service import ConnectionSettings


class DatabaseDialogTests(unittest.TestCase):
    # Tworzę i konfiguruję elementy interfejsu: cls.app.
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    # Wyznaczam self.dialog: tworzy obiekt: okno konfiguracji połączenia i wczytywania warstw PostGIS.
    def setUp(self):
        self.dialog = DatabaseDialog(bounds=[20,52,21,53], settings=ConnectionSettings(password=''))
        # Exercise dialog state transitions deterministically, without a database service.
        self.dialog.task = lambda function, callback: callback(function())

    # Zamyka dany zasób, okno albo strumień.
    def tearDown(self):
        self.dialog.close(); self.dialog.deleteLater(); self.app.processEvents()

    @patch('mini_qgis.gui.database_dialog.list_layers')
    @patch('mini_qgis.gui.database_dialog.load_layer')
    def test_connect_select_import_and_changed_connection(self, load_layer, list_layers):
        metadata = dict(schema_name='bdot',table_name='ot_adms_p',geometry_column='geom',geometry_type='POINT',srid=2180)
        list_layers.return_value = [metadata]
        load_layer.return_value = dict(id='new',truncated=False)
        self.dialog.connect_database()
        self.assertEqual(self.dialog.table.rowCount(),1)
        self.assertEqual(self.dialog.table.item(0,1).text(),'ot_adms_p')
        # Łączy zdarzenia interfejsu z funkcjami obsługi.
        self.assertTrue(self.dialog.import_button.isEnabled())
        self.dialog.table.selectRow(0);self.dialog.in_view.setChecked(True)
        layers=[];self.dialog.layer_ready.connect(layers.append)
        self.dialog.import_layers()
        self.assertEqual(len(layers),1)
        self.assertEqual(load_layer.call_args.args[3],[20,52,21,53])
        # Ustawia wyświetlany tekst.
        self.dialog.database.setText('changed');self.dialog.import_layers()
        self.assertIn('ponownie',self.dialog.status.text())
        self.assertEqual(load_layer.call_count,1)

    # Testuje zachowanie: transport and busy closing; nie jest funkcją normalnego działania aplikacji.
    def test_transport_and_busy_closing(self):
        self.dialog.transport.setCurrentIndex(1)
        self.assertTrue(self.dialog.container.isEnabled());self.assertFalse(self.dialog.port.isEnabled())
        self.dialog.container.setText('psip-postgis-1')
        self.assertEqual(self.dialog.settings().transport,'docker')
        self.dialog.set_busy(True);self.dialog.reject()
        self.assertIn('Poczekaj',self.dialog.status.text())
        self.dialog.set_busy(False)


# Uruchamia program przy bezpośrednim wywołaniu pliku.
if __name__ == '__main__': unittest.main()
