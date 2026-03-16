from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT_DIR / 'data' / 'raw'
PROCESSED_DIR = ROOT_DIR / 'data' / 'processed'

TARGET_CITY = 'Kanto Bureau Tone River Unit'
TARGET_SUBREGION = 'Tone River local study window'
SHELTER_SCOPE_BUFFER_M = 2500
SHELTER_SCOPE_RULE = f"inside_study_area_or_within_{SHELTER_SCOPE_BUFFER_M}m_buffer"

RAW_PATHS = {
    'shelters': RAW_DIR / 'shelters' / 'shelters_seed.geojson',
    'study_area': RAW_DIR / 'study_area' / 'study_area_seed.geojson',
    'network': RAW_DIR / 'network' / 'network_seed.geojson',
    'flood_polygons': RAW_DIR / 'flood_polygons' / 'flood_seed.geojson',
}

PROCESSED_PATHS = {
    'shelters': PROCESSED_DIR / 'shelters.geojson',
    'study_area': PROCESSED_DIR / 'study_area.geojson',
    'network_edges': PROCESSED_DIR / 'network_edges.geojson',
    'flood_polygons': PROCESSED_DIR / 'flood_polygons.geojson',
    'network_edges_constrained': PROCESSED_DIR / 'network_edges_constrained.geojson',
}

FLOOD_INPUT_CONTRACT = {
    'format': 'GeoJSON FeatureCollection',
    'allowed_geometry_types': ['Polygon', 'MultiPolygon'],
    'required_crs': 'urn:ogc:def:crs:EPSG::4326',
    'required_properties': ['flood_id', 'scenario'],
}
