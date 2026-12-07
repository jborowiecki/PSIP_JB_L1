import json
import subprocess
import unittest
from unittest.mock import patch

from mini_qgis.services.criterion_labels import criterion_label
from mini_qgis.services.layer_service import load_project
from mini_qgis.services.postgis_service import ConnectionSettings, list_layers, load_layer, query, quote_identifier


class PostgisTests(unittest.TestCase):
    metadata = dict(schema_name='bdot', table_name='ot_adms_p', geometry_column='geom', srid=2180, geometry_type='POINT')

    # Testuje zachowanie: labels distinguish all existing criteria; nie jest funkcją normalnego działania aplikacji.
    def test_labels_distinguish_all_existing_criteria(self):
        criteria = load_project()['criteria']
        labels = [criterion_label(c) for c in criteria]
        self.assertEqual(len(labels), len(set(labels)))
        self.assertIn('punkty', criterion_label(dict(id='ot_adms_p', name='Miejscowości')))
        self.assertIn('powierzchnie', criterion_label(dict(id='ot_adms_a', name='Miejscowości')))

    @patch('mini_qgis.services.postgis_service.find_psql', return_value='psql.exe')
    @patch('mini_qgis.services.postgis_service.subprocess.run')
    def test_connection_is_readonly_and_password_not_in_arguments(self, run, _):
        run.return_value = subprocess.CompletedProcess([], 0, stdout='[]\n', stderr='')
        settings = ConnectionSettings(password='test-secret')
        self.assertEqual(list_layers(settings), [])
        args, kwargs = run.call_args
        self.assertNotIn(settings.password, ' '.join(args[0]))
        self.assertEqual(kwargs['env']['PGPASSWORD'], settings.password)
        self.assertIn('BEGIN READ ONLY', kwargs['input'])
        self.assertIn('statement_timeout', kwargs['input'])
        self.assertIn('5444', args[0])

    @patch('mini_qgis.services.postgis_service.shutil.which', return_value='docker.exe')
    @patch('mini_qgis.services.postgis_service.subprocess.run')
    def test_docker_transport_and_safe_container_argument(self, run, _):
        run.return_value = subprocess.CompletedProcess([], 0, stdout='[]', stderr='')
        query(ConnectionSettings(transport='docker', container='psip-postgis-1'), 'SELECT 1;')
        command = run.call_args.args[0]
        self.assertEqual(command[:3], ['docker.exe', 'exec', '-i'])
        self.assertIn('psip-postgis-1', command)
        self.assertNotIn('shell', run.call_args.kwargs)
        with self.assertRaises(ValueError): query(ConnectionSettings(transport='docker', container='--privileged'), 'SELECT 1;')

    @patch('mini_qgis.services.postgis_service.query')
    def test_geojson_attributes_reprojection_limit_and_extent(self, request):
        feature = dict(type='Feature', geometry=dict(type='Point', coordinates=[20.25,52.25]), properties=dict(nazwa='Sochaczew'))
        request.return_value = [feature, feature]
        layer = load_layer(ConnectionSettings(), self.metadata, limit=1, bounds=[20,52,21,53])
        self.assertTrue(layer['truncated']); self.assertEqual(layer['count'], 1)
        self.assertIn('[limit: 1]', layer['title'])
        self.assertEqual(layer['source_epsg'], 2180)
        # Sprawdza oczekiwany warunek testu; niezgodność oznacza niezaliczony test.
        self.assertEqual(layer['geojson']['features'][0]['properties']['nazwa'], 'Sochaczew')
        sql = request.call_args.args[1]
        self.assertIn('ST_Transform', sql); self.assertIn('ST_Intersects', sql); self.assertIn('LIMIT 2', sql)
        load_layer(ConnectionSettings(), self.metadata, limit=0)
        self.assertNotIn('LIMIT', request.call_args.args[1])

    # Testuje zachowanie: identifiers are quoted; nie jest funkcją normalnego działania aplikacji.
    def test_identifiers_are_quoted(self):
        self.assertEqual(quote_identifier('warstwa"; DROP TABLE x;--'), '"warstwa""; DROP TABLE x;--"')
        with self.assertRaises(ValueError): quote_identifier('x\0')

    @patch('mini_qgis.services.postgis_service.find_psql', return_value='psql.exe')
    @patch('mini_qgis.services.postgis_service.subprocess.run')
    def test_connection_failure_and_timeout_are_readable(self, run, _):
        run.return_value = subprocess.CompletedProcess([], 2, stdout='', stderr='test-secret refused')
        with self.assertRaises(ValueError) as raised:
            query(ConnectionSettings(password='test-secret'), 'SELECT 1;')
        self.assertNotIn('test-secret', str(raised.exception))
        run.side_effect = subprocess.TimeoutExpired('psql',45)
        with self.assertRaisesRegex(ValueError, '45 s'): query(ConnectionSettings(), 'SELECT 1;')

    # Testuje zachowanie: empty layer and invalid bounds; nie jest funkcją normalnego działania aplikacji.
    @patch('mini_qgis.services.postgis_service.query', return_value=[])
    def test_empty_layer_and_invalid_bounds(self, _):
        with self.assertRaisesRegex(ValueError, 'nie zawiera'): load_layer(ConnectionSettings(), self.metadata)
        with self.assertRaisesRegex(ValueError, 'zasięg'): load_layer(ConnectionSettings(), self.metadata, bounds=[0,float('nan'),1,2])


# Uruchamia program przy bezpośrednim wywołaniu pliku.
if __name__ == '__main__': unittest.main()
