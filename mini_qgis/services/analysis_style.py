"""Recognize result layers separately from the availability of input criteria."""
import json
import math
from pathlib import Path


# Wczytuje domyślne kryteria i wagi z JSON.
def default_criteria():
    config = json.loads((Path(__file__).resolve().parents[2] / 'app/config/przejezdnosc_wagi.json').read_text(encoding='utf-8'))
    return [{'id': key, **value} for key, value in config['criteria'].items()]


# Dopasowuje kryteria do pól miar obiektów.
def metric_fields(features, criteria):
    fields = {key for feature in features for key in feature['properties']}
    return [(criterion['id'], field) for criterion in criteria
            for field in [next((criterion['id'] + suffix for suffix in ['_m2','_m','_n']
                                if criterion['id'] + suffix in fields), None)] if field]


# Rozpoznaje warstwę IPT i włącza styl wyników.
def apply_result_style(layer):
    features = layer['geojson']['features']
    # A result can contain just geometry + IPT. Raw BDOT columns are not required for its style.
    values = [feature['properties'].get('ipt') for feature in features]
    if any(isinstance(value, (float, int)) and not isinstance(value, bool) and math.isfinite(value) for value in values):
        layer['kind'] = 'ipt'
        layer['can_analyze'] = bool(metric_fields(features, default_criteria()))
        return True
    return False


# Liczy IPT z maksimami całej tabeli, także dla fragmentu danych.
def score_with_maxima(features, metrics, weights, maxima):
    included = [(key, field) for key, field in metrics if maxima.get(field) is not None and maxima[field] > 0]
    if not included:
        raise ValueError('Nie można obliczyć IPT: wszystkie miary kryteriów mają maksimum 0.')
    scores = []
    for feature in features:
        contributions = []
        for key, field in included:
            value = feature['properties'].get(field)
            if not isinstance(value, (float,int)) or not math.isfinite(value) or value < 0:
                raise ValueError(f'Brak poprawnej miary kryterium {field}.')
            contributions.append(value / maxima[field] * weights[key])
        scores.append(math.fsum(contributions) / len(included))
    # Kończę tę funkcję i zwracam: tworzy słownik.
    return dict(scores=scores, denominator=len(included))


# Dopisuje IPT, normalizację i wkłady wagowe do atrybutów.
def attach_scores(layer, criteria, weights, maxima):
    features = layer['geojson']['features']; metrics = metric_fields(features, criteria)
    model = score_with_maxima(features, metrics, weights, maxima)
    for feature, score in zip(features, model['scores']):
        props = feature['properties']; props['ipt'] = score
        for key, field in metrics:
            normalized = props[field] / maxima[field] if maxima.get(field) else 0.0
            props['n_' + field] = normalized; props['wk_' + field] = normalized * weights[key]
        props['liczba_kryteriow'] = model['denominator']
    layer['normalization_maxima'] = maxima
    layer['kind'] = 'ipt'; layer['can_analyze'] = True
    layer['analysis_note'] = 'IPT obliczony przy wczytaniu; normalizacja maksimum całej tabeli w bazie.'
