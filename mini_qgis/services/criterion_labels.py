"""Czytelne i jednoznaczne etykiety klas BDOT10K."""
GEOMETRIES = {'a': 'powierzchnie', 'l': 'linie', 'p': 'punkty'}


# Buduje nazwę kryterium z pełnym kodem i rozróżnieniem geometrii BDOT.
def criterion_label(criterion):
    code = criterion['id']
    geometry = GEOMETRIES.get(code.rsplit('_', 1)[-1].lower(), 'warstwa')
    return f"{criterion['name']} — {geometry} · {code.upper()}"
