"""Project-wide settings. Change values here, not inside modules."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_RAW = ROOT / "data" / "raw"
DATA_PROCESSED = ROOT / "data" / "processed"
TOY_GRAPH = ROOT / "data" / "toy" / "toy_mintal.json"
LANDMARKS_FILE = DATA_PROCESSED / "landmarks.json"
RESULTS_DIR = ROOT / "results"

PROCESSED_CACHE_SCHEMA = 1

RANDOM_SEED = 170  # use everywhere randomness appears (test-case sampling, etc.)

LANDMARK_SNAP_MAX_M = 250
FLAT_GRADE_LIMIT = 0.02

RAW_CACHE_SCHEMA = 1
RAW_GRAPH_SUFFIX = "_raw.graphml"
RAW_METADATA_SUFFIX = "_raw.json"

# Study areas. Start with Mintal only; add the others once routing works end to end.
# center = (lat, lon); dist = radius in metres around the centre.
# TODO(both): confirm the centre points on a map before downloading.
STUDY_AREAS = {
    # Covers the UP Mindanao campus and central Mintal: the team's 24 Google Earth points
    # (data/processed/landmarks.json) plus about 500 m of margin.
    "mintal": {
        "center": (7.0866, 125.4908),
        "dist": 2650,
        "bbox": (125.466812, 7.062795, 125.514788, 7.110405),
    },
    # "catalunan_grande": {"center": (..., ...), "dist": 1500},
    # "coastal_road": {"center": (..., ...), "dist": 1500},
}

# One OSM network per activity. Only running is supported: runners can use footpaths
# and either direction of one-way streets.
NETWORK_TYPE = {"running": "walk"}

RUNNING_CUSTOM_FILTER = (
    '["highway"~"^(footway|path|pedestrian|steps|residential|living_street|'
    'unclassified|service|road|track|cycleway|tertiary|tertiary_link|'
    'secondary|secondary_link|primary|primary_link)$"]'
)
CUSTOM_FILTERS = {"running": RUNNING_CUSTOM_FILTER}

DEM_TILE = "N07E125"
DEM_SOURCE_URL = (
    "https://elevation-tiles-prod.s3.amazonaws.com/skadi/N07/N07E125.hgt.gz"
)
DEM_PATH = DATA_RAW / f"dem_{DEM_TILE}.tif"
DEM_METADATA_PATH = DATA_RAW / f"dem_{DEM_TILE}.json"
DEM_SAMPLE_CPUS = 1

GRADE_CLIP = 0.30
GRADE_ANOMALY_LIMIT = 0.45
MIN_RELIABLE_EDGE_M = 30.0

# Fixed hill-penalty settings: w in C = length * (1 + w * p). See src/cost_function.py.
HILL_WEIGHTS = {"distance_only": 0.0, "low": 1.0, "high": 5.0}

# Route feature definitions (src/route_analyzer.py). Rationale: docs/KNOWLEDGE_BASE.md.
SUSTAIN_WINDOW_M = 200.0  # window for "max sustained grade"; spans several 30 m DEM cells
STEEP_GRADE = 0.08        # an edge at or above this grade counts as steep

# Interactive route maps (src/map_visualizer.py). Generated files are git-ignored.
MAPS_DIR = ROOT / "outputs" / "maps"

# OpenStreetMap Standard tiles, used under https://operations.osmfoundation.org/policies/tiles/
#   * exactly this HTTPS URL (no a/b/c subdomains)
#   * a valid Referer: browsers send none for file:// pages, so maps are viewed through a
#     local HTTP server (python -m src.map_visualizer serve) and the page loads no tiles
#     when opened as a file
#   * visible attribution, bottom right, never covered by other controls
#   * tiles fetched only by the viewer's browser while browsing: no prefetch, bulk
#     download, offline copies or headless rendering
OSM_TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
OSM_TILE_MAX_ZOOM = 19
OSM_ATTRIBUTION = (
    '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
    ' | <a href="https://www.openstreetmap.org/fixthemap">Report a map issue</a>'
)
MAP_COLORS = {
    "elevation_aware": "#2563eb",   # blue, solid
    "shortest_distance": "#6b7280", # grey, dashed
    "steep": "#dc2626",             # red overlay on edges with grade >= STEEP_GRADE
}
