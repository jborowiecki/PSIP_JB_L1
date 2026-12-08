from copy import deepcopy
import unittest
from unittest.mock import patch

from mini_qgis.services.analysis_style import attach_scores, default_criteria, metric_fields
from mini_qgis.services.editing_service import recalculate
from mini_qgis.services.layer_service import load_project
from mini_qgis.services.postgis_service import ConnectionSettings, load_layer


# Kończę tę funkcję i zwracam: tworzy słownik.
def feature(properties):
    return dict(type='Feature', geometry=dict(type='Point', coordinates=[20.25,52.25]), properties=properties)


class AnalysisStyleTests(unittest.TestCase):
    metadata = dict(schema_name='analiza',table_name='h3_r8',geometry_column='geom',srid=2180,geometry_type='MULTIPOLYGON')

    @patch('mini_qgis.services.postgis_service.query')
    def test_results_without_raw_criteria_receive_ipt_style(self, request):
        request.return_value = [feature(dict(ipt=value)) for value in [-.02,0,.02]]
        layer = load_layer(ConnectionSettings(),self.metadata)
        self.assertEqual(layer['kind'],'ipt');self.assertFalse(layer['can_analyze'])
        self.assertEqual(request.call_count,1)
        self.assertEqual([f['properties']['ipt'] for f in layer['geojson']['features']],[-.02,0,.02])

    @patch('mini_qgis.services.postgis_service.query')
    def test_raw_analysis_is_calculated_using_whole_table_maxima(self, request):
        request.side_effect = [[feature(dict(h3_id='x',ot_skdr_l_m=10,ot_ptwp_a_m2=10))],
                               dict(ot_skdr_l_m=100,ot_ptwp_a_m2=20)]
        weights={c['id']:c['weight'] for c in default_criteria()}
        layer=load_layer(ConnectionSettings(),self.metadata,limit=1,bounds=[20,52,21,53],weights=weights)
        self.assertEqual(layer['kind'],'ipt');self.assertTrue(layer['can_analyze'])
        self.assertAlmostEqual(layer['geojson']['features'][0]['properties']['ipt'],-.2)
        maxima_sql=request.call_args.args[1]
        self.assertIn('MAX("ot_skdr_l_m")',maxima_sql)
        self.assertNotIn('LIMIT',maxima_sql);self.assertNotIn('WHERE',maxima_sql)
        weights['ot_skdr_l']=-1
        scores=recalculate([layer],default_criteria(),weights)
        self.assertAlmostEqual(scores[layer['id']]['scores'][0],-.3)

    def test_identical_to_original_model_on_real_project(self):
        project=load_project()
        source=next((l for l in project['layers'] if l['id']=='h3_r7'), None)
        if source is None:
            self.skipTest('Brak lokalnego GeoPackage wyników; test integracyjny wymaga pełnych danych.')
        layer=deepcopy(source)
        expected=[f['properties']['ipt'] for f in layer['geojson']['features']]
        criteria=default_criteria();metrics=metric_fields(layer['geojson']['features'],criteria)
        maxima={field:max(f['properties'][field] for f in layer['geojson']['features']) for _,field in metrics}
        for f in layer['geojson']['features']:f['properties'].pop('ipt')
        attach_scores(layer,criteria,{c['id']:c['weight'] for c in criteria},maxima)
        actual=[f['properties']['ipt'] for f in layer['geojson']['features']]
        self.assertLess(max(abs(a-b) for a,b in zip(expected,actual)),1e-12)

    # Testuje zachowanie: non analysis vectors keep regular style; nie jest funkcją normalnego działania aplikacji.
    @patch('mini_qgis.services.postgis_service.query')
    def test_non_analysis_vectors_keep_regular_style(self, request):
        request.return_value=[feature(dict(nazwa='Droga'))]
        self.assertEqual(load_layer(ConnectionSettings(),self.metadata)['kind'],'vector')


# Uruchamia program przy bezpośrednim wywołaniu pliku.
if __name__=='__main__':unittest.main()
