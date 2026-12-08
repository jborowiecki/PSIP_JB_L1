"""Odczyt istniejącego GeoPackage lub granicy SHP, bez importu i zapisu GIS."""
from contextlib import closing
import json
import math
import os
from pathlib import Path
import sqlite3

from pyproj import CRS, Transformer
from shapely import from_wkb, transform as transform_geometry
from shapely.errors import ShapelyError
from shapely.geometry import mapping, shape

REPO = Path(__file__).resolve().parents[2]
DEFAULT_BOUNDS = [[52.06, 20.00], [52.47, 20.66]]


# Odczytuje geometrię WKB po pominięciu nagłówka GeoPackage.
def unpack_geometry(blob):
    if blob is None:
        raise ValueError('Brak geometrii.')
    data = bytes(blob)
    if data[:2] != b'GP' or len(data) < 8:
        raise ValueError('Niepoprawny nagłówek GeoPackage.')
    envelope = (data[3] >> 1) & 7
    if envelope > 4:
        raise ValueError('Nieobsługiwany nagłówek geometrii.')
    offset = 8 + [0, 32, 48, 48, 64][envelope]
    geometry = from_wkb(data[offset:])
    if geometry.is_empty:
        raise ValueError('Pusta geometria.')
    return geometry


# Wczytuje warstwę GeoPackage i przygotowuje GeoJSON.
def read_layer(connection, table, title, visible, kind):
    # SQL: odczyt.
    metadata = connection.execute('SELECT column_name,srs_id FROM gpkg_geometry_columns WHERE table_name=?', (table,)).fetchone()
    if metadata is None:
        raise ValueError(f'Brak warstwy {table}.')
    geometry_column, srid = metadata
    quoted = lambda text: '"' + text.replace('"', '""') + '"'
    columns = [row[1] for row in connection.execute(f'PRAGMA table_info({quoted(table)})')]
    fields = [geometry_column] + [c for c in columns if c != geometry_column]
    converter = Transformer.from_crs(CRS.from_epsg(srid), CRS.from_epsg(4326), always_xy=True)
    features = []
    extent = [math.inf, math.inf, -math.inf, -math.inf]
    for row in connection.execute(f'SELECT {",".join(map(quoted, fields))} FROM {quoted(table)}'):
        geometry = transform_geometry(unpack_geometry(row[0]), converter.transform, interleaved=False)
        props = {key: (value if not isinstance(value, bytes) else value.hex())
                 for key, value in zip(fields[1:], row[1:])}
        props = {k: (None if isinstance(v, float) and not math.isfinite(v) else v) for k, v in props.items()}
        features.append({'type': 'Feature', 'geometry': mapping(geometry), 'properties': props})
        west, south, east, north = geometry.bounds
        extent = [min(extent[0], west), min(extent[1], south), max(extent[2], east), max(extent[3], north)]
    if not features:
        raise ValueError(f'Warstwa {table} jest pusta.')
    return {'id': table, 'title': title, 'visible': visible, 'kind': kind,
            'count': len(features), 'source_epsg': srid,
            'bounds': [[extent[1], extent[0]], [extent[3], extent[2]]],
            'geojson': {'type': 'FeatureCollection', 'features': features}}


# Wczytuje lokalne wyniki, granicę powiatu i konfigurację.
def load_project(data_path=None):
    """Wyniki są odczytywane wyłącznie do odczytu; brak wywołań silnika analiz."""
    project = {'layers': [], 'bounds': DEFAULT_BOUNDS, 'warnings': [], 'source': '',
               'source_label': 'Widok orientacyjny okolic Sochaczewa', 'threshold': .0001,
               'criteria': [], 'available_bdot': [], 'has_boundary': False}
    weights = REPO / 'app/config/przejezdnosc_wagi.json'
    if weights.exists():
        config = json.loads(weights.read_text(encoding='utf-8'))
        project['criteria'] = [{'id': key, **value} for key, value in config['criteria'].items()]
    candidate = data_path or os.getenv('MINI_QGIS_DATA') or REPO / 'qgis/przejezdnosc/przejezdnosc_3857.gpkg'
    candidate = Path(candidate).expanduser().resolve()
    if candidate.exists():
        try:
            with closing(sqlite3.connect(candidate.as_uri() + '?mode=ro', uri=True)) as connection:
                definitions = [('h3_r9', 'Przejezdność · H3 r9', False, 'ipt'),
                               ('h3_r8', 'Przejezdność · H3 r8', True, 'ipt'),
                               ('h3_r7', 'Przejezdność · H3 r7', False, 'ipt'),
                               ('powiat', 'Granica powiatu sochaczewskiego', True, 'boundary')]
                for table, title, visible, kind in definitions:
                    try:
                        project['layers'].append(read_layer(connection, table, title, visible, kind))
                    except (ValueError, sqlite3.Error, ShapelyError) as error:
                        project['warnings'].append(str(error))
                result_layer = next((layer for layer in project['layers'] if layer['kind']=='ipt'), None)
                if result_layer:
                    actual_columns = [row[1] for row in connection.execute('PRAGMA table_info("'+result_layer['id']+'")')]
                    project['available_bdot'] = [criterion['id'] for criterion in project['criteria']
                        if any(column.startswith(criterion['id']+'_') for column in actual_columns)]
            project['source'] = str(candidate)
            project['source_label'] = 'Zapisane wyniki GeoPackage · odczyt lokalny'
            styling = candidate.parent / 'styl_mapy.json'
            if styling.exists():
                threshold = float(json.loads(styling.read_text(encoding='utf-8')).get('threshold', .0001))
                if math.isfinite(threshold) and threshold > 0:
                    project['threshold'] = threshold
            manifest = candidate.parent / 'polaczenie_postgis.json'
            if manifest.exists():
                project['available_bdot'] = [table['name'] for table in json.loads(manifest.read_text(encoding='utf-8'))['tables'] if table['schema'] == 'bdot']
        # Obsługuje błąd operacji i przekazuje komunikat.
        except (OSError, ValueError, sqlite3.Error, ShapelyError) as error:
            # Dodaje jeden element na końcu listy.
            project['warnings'].append(f'Nie udało się odczytać wyników: {error}')
    else:
        # Dodaje jeden element na końcu listy.
        project['warnings'].append('Brak lokalnego pliku wyników. Możesz wskazać go opcją --data.')
    if not any(layer['kind'] == 'boundary' for layer in project['layers']):
        boundary = REPO / 'data/powiat.shp'
        if boundary.exists() and boundary.with_suffix('.prj').exists():
            try:
                import shapefile
                reader = shapefile.Reader(str(boundary))
                crs = CRS.from_wkt(boundary.with_suffix('.prj').read_text(encoding='utf-8-sig'))
                converter = Transformer.from_crs(crs, 4326, always_xy=True)
                features = [{'type': 'Feature', 'geometry': mapping(transform_geometry(shape(s.__geo_interface__), converter.transform, interleaved=False)), 'properties': {}} for s in reader.shapes()]
                reader.close()
                geometries = [shape(f['geometry']) for f in features]
                bbox = [min(g.bounds[0] for g in geometries), min(g.bounds[1] for g in geometries),
                        max(g.bounds[2] for g in geometries), max(g.bounds[3] for g in geometries)]
                project['layers'].append({'id': 'powiat', 'title': 'Granica powiatu sochaczewskiego', 'kind': 'boundary',
                    'visible': True, 'count': len(features), 'source_epsg': crs.to_epsg(), 'bounds': [[bbox[1], bbox[0]], [bbox[3], bbox[2]]],
                    'geojson': {'type': 'FeatureCollection', 'features': features}})
                project['source_label'] = 'Rzeczywista granica powiatu · plik SHP projektu'
            # Obsługuje błąd operacji i przekazuje komunikat.
            except Exception as error:
                # Dodaje jeden element na końcu listy.
                project['warnings'].append(f'Granica SHP niedostępna: {error}')
    boundary = next((layer for layer in project['layers'] if layer['kind'] == 'boundary'), None)
    if boundary:
        project['bounds'] = boundary['bounds']
        project['has_boundary'] = True
    elif project['layers']:
        project['bounds'] = project['layers'][0]['bounds']
    else:
        project['source_label'] = 'Widok orientacyjny okolic Sochaczewa'
    # Kończę tę funkcję i zwracam: wyrażenie project.
    return project
