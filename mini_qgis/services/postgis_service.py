"""Read-only PostgreSQL/PostGIS access using the installed psql client or Docker."""
from dataclasses import dataclass, field
import json
import math
import os
from pathlib import Path
import shutil
import subprocess

from .editing_service import definition
from .analysis_style import apply_result_style, attach_scores, default_criteria, metric_fields


@dataclass(frozen=True)
class ConnectionSettings:
    host: str = 'localhost'
    port: int = 5444
    database: str = 'psip'
    user: str = 'psip'
    password: str = field(default='', repr=False)
    transport: str = 'postgres'
    # Deklaruję container z adnotacją typu str i wartością: wartość ''.
    container: str = ''
    client: str = ''


# Bezpiecznie cytuje nazwę obiektu SQL.
def quote_identifier(value):
    if not isinstance(value, str) or not value or '\0' in value:
        raise ValueError('Niepoprawna nazwa obiektu bazy.')
    return '"' + value.replace('"', '""') + '"'


# Wyszukuje zainstalowanego klienta PostgreSQL.
def find_psql():
    found = shutil.which('psql')
    if found: return found
    roots = [Path(os.environ.get('ProgramFiles', 'C:/Program Files')) / 'PostgreSQL']
    for root in roots:
        if root.exists():
            for directory in sorted(root.iterdir(), reverse=True):
                path = directory / 'bin/psql.exe'
                if path.is_file(): return str(path)
    raise ValueError('Nie znaleziono klienta psql. Wskaż psql.exe lub wybierz połączenie przez kontener Docker.')


# Wykonuje zapytanie przez klienta psql w transakcji READ ONLY i odczytuje wynik JSON.
def query(settings, sql):
    common = ['-X', '-q', '-A', '-t', '-w', '-v', 'ON_ERROR_STOP=1', '-P', 'pager=off',
              '-U', settings.user, '-d', settings.database]
    env = os.environ.copy(); env['PGCONNECT_TIMEOUT'] = '5'; env['PGCLIENTENCODING'] = 'UTF8'
    # Only the child process receives the password; it is absent from command-line arguments and logs.
    env['PGPASSWORD'] = settings.password
    if settings.transport == 'docker':
        if not settings.container.strip() or settings.container.startswith('-'):
            raise ValueError('Podaj nazwę kontenera PostgreSQL.')
        docker = shutil.which('docker')
        if not docker: raise ValueError('Nie znaleziono Docker CLI. Uruchom Docker Desktop lub użyj połączenia host/port.')
        command = [docker, 'exec', '-i', '-e', 'PGPASSWORD', '-e', 'PGCLIENTENCODING', '-e', 'PGCONNECT_TIMEOUT',
                   settings.container, 'psql'] + common
    else:
        client = settings.client or find_psql()
        command = [client, '-h', settings.host, '-p', str(settings.port)] + common
    # SQL: odczyt.
    statement = "BEGIN READ ONLY;\nSET LOCAL statement_timeout = '30s';\n" + sql + '\nCOMMIT;\n'
    try:
        result = subprocess.run(command, input=statement, capture_output=True, text=True,
                                encoding='utf-8', errors='replace', env=env, timeout=45,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except subprocess.TimeoutExpired as error:
        raise ValueError('Baza nie odpowiedziała w ciągu 45 s. Sprawdź połączenie lub ogranicz liczbę obiektów.') from error
    except OSError as error:
        raise ValueError('Nie można uruchomić klienta bazy. Sprawdź ścieżkę psql / instalację Docker.') from error
    if result.returncode:
        detail = result.stderr.strip()
        if settings.password: detail = detail.replace(settings.password, '•••')
        raise ValueError('Nie udało się odczytać bazy. Sprawdź, czy Docker i kontener działają oraz host, port i dane logowania.\n' + detail[:1800])
    try:
        return json.loads(result.stdout.strip())
    except (ValueError, TypeError) as error:
        raise ValueError('Baza zwróciła niepoprawną odpowiedź JSON.') from error


# Pobiera dostępne warstwy przestrzenne z PostGIS.
def list_layers(settings):
    return query(settings, """SELECT COALESCE(jsonb_agg(layer ORDER BY layer.schema_name,layer.table_name,layer.geometry_column), '[]'::jsonb)
        FROM (SELECT f_table_schema AS schema_name, f_table_name AS table_name,
                     f_geometry_column AS geometry_column, srid, type AS geometry_type
              FROM public.geometry_columns
              WHERE f_table_schema NOT IN ('pg_catalog','information_schema')
                AND has_table_privilege(format('%I.%I',f_table_schema,f_table_name),'SELECT')) layer;""")


# Wczytuje warstwę PostGIS z wybranym limitem i zasięgiem.
def load_layer(settings, metadata, limit=50000, bounds=None, weights=None):
    if not isinstance(limit, int) or not 0 <= limit <= 500000:
        raise ValueError('Limit obiektów musi należeć do zakresu 0–500000.')
    schema = metadata['schema_name']; table = metadata['table_name']; column = metadata['geometry_column']
    qualified = quote_identifier(schema) + '.' + quote_identifier(table)
    geometry = 't.' + quote_identifier(column)
    clauses = [f'{geometry} IS NOT NULL', f'NOT ST_IsEmpty({geometry})']
    if bounds is not None:
        if len(bounds) != 4 or not all(isinstance(v, (float, int)) and math.isfinite(v) for v in bounds):
            raise ValueError('Niepoprawny zasięg mapy.')
        west, south, east, north = bounds
        if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
            raise ValueError('Zasięg mapy musi być podany w EPSG:4326.')
        clauses.append(f'ST_Intersects(ST_Transform({geometry},4326), ST_MakeEnvelope({west},{south},{east},{north},4326))')
    where = ' AND '.join(clauses)
    geometry_key = "'" + column.replace("'", "''") + "'"
    # SQL: odczyt.
    sql = f"""SELECT COALESCE(jsonb_agg(feature), '[]'::jsonb) FROM (
        SELECT jsonb_build_object('type','Feature',
            'geometry',ST_AsGeoJSON(ST_Transform(ST_Force2D({geometry}),4326),9,0)::jsonb,
            'properties',to_jsonb(t) - {geometry_key}) AS feature
        FROM {qualified} t WHERE {where}
        {f'LIMIT {limit + 1}' if limit else ''}) result;"""
    features = query(settings, sql)
    truncated = bool(limit and len(features) > limit)
    if truncated: features = features[:limit]
    if not features:
        raise ValueError('Warstwa nie zawiera geometrii w wybranym zasięgu. Wyłącz ograniczenie do widoku mapy lub wybierz inną warstwę.')
    title = f'{schema}.{table}'
    if truncated: title += f' [limit: {limit}]'
    layer = definition(features, title, metadata['srid'])
    criteria = default_criteria()
    has_result = apply_result_style(layer)
    metrics = metric_fields(features, criteria)
    fields = {key for feature in features for key in feature['properties']}
    if metrics and 'h3_id' in fields:
        # One table scan; row-to-JSON also supports models with more than 50 criteria.
        items = ','.join('MAX(' + quote_identifier(field) + ') AS ' + quote_identifier(field) for _, field in metrics)
        maxima = query(settings, f'SELECT to_jsonb(maxima) FROM (SELECT {items} FROM {qualified}) maxima;')
        layer['normalization_maxima'] = maxima
        if not has_result:
            effective_weights = {c['id']: (weights or {}).get(c['id'], c['weight']) for c in criteria}
            attach_scores(layer, criteria, effective_weights, maxima)
    layer['group'] = 'PostGIS · ' + settings.database
    layer['source'] = f'PostGIS: {settings.database}/{schema}.{table}'
    layer['truncated'] = truncated
    layer['database_metadata'] = dict(metadata)
    layer['database_limit'] = limit
    layer['database_bounds'] = bounds
    # Kończę tę funkcję i zwracam: wyrażenie layer.
    return layer
