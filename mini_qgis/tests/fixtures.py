"""Small, disposable GIS data; no downloaded county analysis is required."""
from contextlib import closing
import sqlite3
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import MultiPolygon, Polygon


def create_analysis_fixture(folder):
    path = Path(folder) / 'analysis.gpkg'
    converter = Transformer.from_crs(4326, 3857, always_xy=True)
    x, y = converter.transform(20.25, 52.25)
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute('CREATE TABLE gpkg_geometry_columns (table_name TEXT, column_name TEXT, srs_id INTEGER)')
        for table in ('h3_r7', 'h3_r8', 'h3_r9'):
            connection.execute('INSERT INTO gpkg_geometry_columns VALUES (?, ?, ?)', (table, 'geom', 3857))
            connection.execute(f'CREATE TABLE {table} (geom BLOB, h3_id TEXT, ot_skdr_l_m REAL, ot_ptwp_a_m2 REAL, ipt REAL)')
            # Weights 1 and -1, maxima 10 and 20: IPT is 0.5 and -0.25.
            for index, (road, water, score) in enumerate([(10, 0, .5), (5, 20, -.25)]):
                left = x + index * 200
                geometry = MultiPolygon([Polygon([(left,y), (left+100,y), (left+100,y+100), (left,y+100), (left,y)])])
                blob = b'GP' + bytes([0, 1]) + (3857).to_bytes(4, 'little', signed=True) + geometry.wkb
                connection.execute(f'INSERT INTO {table} VALUES (?, ?, ?, ?, ?)', (blob, str(index), road, water, score))
    return path
