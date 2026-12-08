"""Local vector import, point export and the project's original passability model."""
from contextlib import closing
import json
import math
import sqlite3
import uuid
from pathlib import Path

from pyproj import CRS, Transformer
from shapely import transform
from shapely.geometry import mapping, shape

from .layer_service import read_layer
from app.python.passability_model import calculate


# Tworzy definicję warstwy z GeoJSON i jej zasięgiem.
def definition(features, title, crs=4326, key=None):
    if not features:
        raise ValueError('Warstwa nie zawiera obiektów.')
    extents = [shape(f['geometry']).bounds for f in features if f.get('geometry') and not shape(f['geometry']).is_empty]
    if not extents:
        raise ValueError('Warstwa nie zawiera geometrii.')
    return dict(id=key or 'user_' + uuid.uuid4().hex, title=title, kind='vector', visible=True,
                count=len(features), source_epsg=crs,
                bounds=[[min(b[1] for b in extents), min(b[0] for b in extents)],
                        [max(b[3] for b in extents), max(b[2] for b in extents)]],
                geojson=dict(type='FeatureCollection', features=features))


# Wczytuje wektory i przelicza je do EPSG:4326.
def import_vector(filename, table=None, source_crs=None, encoding='utf-8'):
    path = Path(filename)
    suffix = path.suffix.lower()
    # Łączy zdarzenia interfejsu z funkcjami obsługi.
    if suffix == '.gpkg':
        with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as conn:
            layer = read_layer(conn, table, table, True, 'vector')
        layer['id'] = 'user_' + uuid.uuid4().hex
        return layer
    if suffix == '.shp':
        import shapefile
        prj = path.with_suffix('.prj')
        crs = CRS.from_user_input(source_crs) if source_crs else CRS.from_wkt(prj.read_text(encoding='utf-8-sig'))
        cpg = path.with_suffix('.cpg')
        if cpg.exists():
            encoding = cpg.read_text().strip()
            if encoding == '65001': encoding = 'utf-8'
            if encoding.isdigit(): encoding = 'cp' + encoding
        with shapefile.Reader(str(path), encoding=encoding) as reader:
            features = [dict(type='Feature', geometry=s.shape.__geo_interface__, properties=s.record.as_dict())
                        for s in reader.iterShapeRecords() if s.shape.shapeType != shapefile.NULL]
    elif suffix in ('.json', '.geojson'):
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        features = data['features'] if data['type'] == 'FeatureCollection' else [data]
        crs = CRS.from_user_input(source_crs or data.get('crs', {}).get('properties', {}).get('name', 4326))
    else:
        raise ValueError('Obsługiwane formaty: SHP, GeoJSON, GeoPackage.')
    converter = Transformer.from_crs(crs, 4326, always_xy=True)
    result = []
    for feature in features:
        if not feature.get('geometry'): continue
        geometry = transform(shape(feature['geometry']), converter.transform, interleaved=False)
        if geometry.is_empty: continue
        if any(not math.isfinite(v) for v in geometry.bounds):
            raise ValueError('Niepoprawne współrzędne. Sprawdź układ źródłowy.')
        props = json.loads(json.dumps(feature.get('properties') or {}, default=str))
        result.append(dict(type='Feature', geometry=mapping(geometry), properties=props))
    # Kończę tę funkcję i zwracam: buduje definicję warstwy z identyfikatorem, atrybutami, GeoJSON i zasięgiem.
    return definition(result, path.stem, crs.to_epsg())


# Przelicza IPT według aktualnych wag.
def recalculate(layers, criteria, weights):
    results = {}
    for layer in layers:
        if layer['kind'] != 'ipt': continue
        if layer.get('can_analyze') is False: continue
        features = layer['geojson']['features']
        fields = list(features[0]['properties'])
        pairs = [(c['id'], next((f for f in fields if f in [c['id']+'_m2', c['id']+'_m', c['id']+'_n']), None)) for c in criteria]
        pairs = [(key, field) for key, field in pairs if field]
        if not pairs: raise ValueError('Brak miar kryteriów w warstwie ' + layer['title'])
        if layer.get('normalization_maxima'):
            from .analysis_style import score_with_maxima
            model = score_with_maxima(features, pairs, weights, layer['normalization_maxima'])
        else:
            model = calculate([[f['properties'].get(field) for _, field in pairs] for f in features],
                              [weights[key] for key, _ in pairs])
        results[layer['id']] = dict(scores=model['scores'], denominator=model['denominator'])
    if not results: raise ValueError('Brak warstw H3 z miarami kryteriów.')
    return results


# Zapisuje punkty do SHP lub GeoJSON.
def save_points(filename, features):
    path = Path(filename)
    if not features: raise ValueError('Najpierw dodaj punkty na mapie.')
    if path.suffix.lower() == '.shp':
        import shapefile
        with shapefile.Writer(str(path), shapeType=shapefile.POINT, encoding='utf-8') as writer:
            writer.field('id', 'N', 10); writer.field('nazwa', 'C', 100)
            for i, feature in enumerate(features, 1):
                writer.point(*feature['geometry']['coordinates'][:2])
                writer.record(i, feature['properties'].get('nazwa', f'P{i}'))
        path.with_suffix('.prj').write_text(CRS.from_epsg(4326).to_wkt(version='WKT1_ESRI'), encoding='utf-8')
        # Zapisuje tekst do pliku.
        path.with_suffix('.cpg').write_text('UTF-8', encoding='ascii')
    else:
        # Zapisuje tekst do pliku.
        path.write_text(json.dumps(dict(type='FeatureCollection', features=features), ensure_ascii=False, indent=2), encoding='utf-8')
    # Kończę tę funkcję i zwracam: wyrażenie path.
    return path
