import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
from pypdf import PdfReader
from shapely.geometry import Point
from mini_qgis.services import layer_service
from mini_qgis.services.export_service import ExportOptions,export_pdf,make_pdf,page_size,scale_geometry


class DataTests(unittest.TestCase):
    # Testuje zachowanie: geopackage header with envelope; nie jest funkcją normalnego działania aplikacji.
    def test_geopackage_header_with_envelope(self):
        geometry=Point(20.2,52.3)
        blob=b'GP'+bytes([0,3])+(4326).to_bytes(4,'little',signed=True)+bytes(32)+geometry.wkb
        self.assertTrue(layer_service.unpack_geometry(blob).equals_exact(geometry,0))
        with self.assertRaises(ValueError):layer_service.unpack_geometry(b'broken')

    def test_no_data_does_not_invent_boundary_or_results(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(layer_service,'REPO',Path(folder)):
            result=layer_service.load_project(Path(folder)/'missing.gpkg')
            self.assertEqual(result['layers'],[])
            self.assertFalse(result['has_boundary'])
            self.assertEqual(result['bounds'],layer_service.DEFAULT_BOUNDS)

    # Testuje zachowanie: existing results and coordinate order; nie jest funkcją normalnego działania aplikacji.
    def test_existing_results_and_coordinate_order(self):
        data=layer_service.load_project()
        if not any(layer['kind']=='ipt' for layer in data['layers']):
            self.skipTest('Brak lokalnego GeoPackage wyników; sprawdzany jest fallback bez danych.')
        self.assertTrue(data['has_boundary'])
        self.assertEqual({l['id']:l['count'] for l in data['layers']},{'h3_r7':199,'h3_r8':1205,'h3_r9':7925,'powiat':1})
        self.assertEqual(len(data['available_bdot']),66)
        south_west,north_east=data['bounds']
        self.assertTrue(52<south_west[0]<north_east[0]<53)
        self.assertTrue(19<south_west[1]<north_east[1]<21)


class ExportTests(unittest.TestCase):
    def setUp(self):
        image=io.BytesIO();Image.new('RGB',(800,400),'#f0f5ef').save(image,format='PNG');self.image=image.getvalue()
        self.state={'ready':True,'width':800,'height':400,'meters_per_css_pixel':2,
                    'visible_layers':[],'bounds':[20,52,20.1,52.1],'zoom':12,'center':[20.05,52.05],
                    'offline':True,'map_crs':'EPSG:3857','basemap_visible':False,'threshold':.0001}

    # Testuje zachowanie: scale changes with physical image width; nie jest funkcją normalnego działania aplikacji.
    def test_scale_changes_with_physical_image_width(self):
        small=scale_geometry(self.state,400);large=scale_geometry(self.state,800)
        self.assertAlmostEqual(small['denominator'],large['denominator']*2)
        self.assertAlmostEqual(small['points']*4,small['meters'])
        self.assertLessEqual(small['points'],400*.22)

    # Testuje zachowanie: real pdf each page format and metadata; nie jest funkcją normalnego działania aplikacji.
    def test_real_pdf_each_page_format_and_metadata(self):
        for name in ['A4 poziomo','A4 pionowo','A3 poziomo']:
            with self.subTest(name=name):
                pdf=make_pdf(self.image,self.state,ExportOptions(page_format=name))
                reader=PdfReader(io.BytesIO(pdf));self.assertEqual(len(reader.pages),1)
                page=reader.pages[0];w,h=page_size(name)
                self.assertAlmostEqual(float(page.mediabox.width),w,places=3)
                self.assertAlmostEqual(float(page.mediabox.height),h,places=3)
                self.assertIn('powiat sochaczewski',page.extract_text())
                self.assertNotIn('LEGENDA',page.extract_text())
                self.assertIn('20.05',reader.metadata.subject)

    # Testuje zachowanie: options remove title legend crs and scale; nie jest funkcją normalnego działania aplikacji.
    def test_options_remove_title_legend_crs_and_scale(self):
        self.state['visible_layers']=[{'id':'powiat','kind':'boundary','title':'Granica'}]
        options=ExportOptions(title='NIEPOKAZYWANY',title_enabled=False,legend=False,scale=False,north=False,crs=False)
        text=PdfReader(io.BytesIO(make_pdf(self.image,self.state,options))).pages[0].extract_text()
        for forbidden in ['NIEPOKAZYWANY','LEGENDA','EPSG:3857','Skala przy']:
            self.assertNotIn(forbidden,text)

    # Testuje zachowanie: no overwrite and no export when not ready; nie jest funkcją normalnego działania aplikacji.
    def test_no_overwrite_and_no_export_when_not_ready(self):
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)/'map.pdf';target.write_bytes(b'poprzedni plik')
            with self.assertRaises(FileExistsError):export_pdf(target,self.image,self.state,ExportOptions())
            self.assertEqual(target.read_bytes(),b'poprzedni plik')
            with self.assertRaises(FileNotFoundError):export_pdf(Path(folder)/'missing/map.pdf',self.image,self.state,ExportOptions())
        with self.assertRaises(ValueError):make_pdf(self.image,{**self.state,'ready':False},ExportOptions())

    def test_permission_error_is_not_reported_as_success(self):
        with patch.object(Path,'open',side_effect=PermissionError('brak uprawnień')):
            with self.assertRaises(PermissionError):export_pdf('map.pdf',self.image,self.state,ExportOptions())


# Uruchamia program przy bezpośrednim wywołaniu pliku.
if __name__=='__main__':
    unittest.main()
