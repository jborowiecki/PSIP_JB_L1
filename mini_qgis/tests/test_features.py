import json
import math
import tempfile
import unittest
from pathlib import Path

from mini_qgis.services.layer_service import load_project
from mini_qgis.services.editing_service import import_vector, recalculate, save_points
from mini_qgis.tests.fixtures import create_analysis_fixture

class FeatureTests(unittest.TestCase):
    # Wyznaczam cls.project: wywołuje funkcję lub metodę load_project.
    @classmethod
    def setUpClass(cls):
        cls.folder=tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.project=load_project(create_analysis_fixture(cls.folder.name))

    # Testuje zachowanie: original model is preserved; nie jest funkcją normalnego działania aplikacji.
    def test_original_model_is_preserved(self):
        p=self.project
        results=recalculate(p['layers'],p['criteria'],{c['id']:c['weight'] for c in p['criteria']})
        for layer in p['layers']:
            if layer['kind']=='ipt':
                self.assertGreater(results[layer['id']]['denominator'],0)
                self.assertLess(max(abs(f['properties']['ipt']-s) for f,s in zip(layer['geojson']['features'],results[layer['id']]['scores'])),1e-12)

    # Testuje zachowanie: zero and changed weights; nie jest funkcją normalnego działania aplikacji.
    def test_zero_and_changed_weights(self):
        p=self.project; weights={c['id']:0 for c in p['criteria']}
        zero=recalculate(p['layers'],p['criteria'],weights)
        self.assertTrue(all(s==0 for r in zero.values() for s in r['scores']))
        weights['ot_skdr_l']=1
        positive=recalculate(p['layers'],p['criteria'],weights)
        self.assertTrue(all(s>=0 for r in positive.values() for s in r['scores']))
        self.assertTrue(any(s>0 for r in positive.values() for s in r['scores']))

    # Testuje zachowanie: point shp and geojson roundtrip; nie jest funkcją normalnego działania aplikacji.
    def test_point_shp_and_geojson_roundtrip(self):
        features=[dict(type='Feature',geometry=dict(type='Point',coordinates=[20.25,52.25]),properties=dict(nazwa='Punkt testowy'))]
        with tempfile.TemporaryDirectory() as folder:
            for suffix in ['shp','geojson']:
                path=Path(folder)/('points.'+suffix);save_points(path,features)
                layer=import_vector(path)
                self.assertEqual(layer['count'],1)
                self.assertEqual(layer['geojson']['features'][0]['properties']['nazwa'],'Punkt testowy')
                self.assertAlmostEqual(layer['geojson']['features'][0]['geometry']['coordinates'][0],20.25,places=8)

    # Testuje zachowanie: import projected gpkg and attributes; nie jest funkcją normalnego działania aplikacji.
    def test_import_projected_gpkg_and_attributes(self):
        p=self.project
        layer=import_vector(p['source'],'h3_r7')
        self.assertEqual(layer['source_epsg'],3857)
        props=layer['geojson']['features'][0]['properties']
        self.assertIn('ot_skdr_l_m',props)
        x,y=layer['geojson']['features'][0]['geometry']['coordinates'][0][0][0]
        self.assertTrue(19<x<22 and 51<y<54)

# Uruchamia program przy bezpośrednim wywołaniu pliku.
if __name__=='__main__':unittest.main()
