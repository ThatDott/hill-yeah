"""Project-wide settings. Change values here, not inside modules."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_RAW = ROOT / "data" / "raw"
DATA_PROCESSED = ROOT / "data" / "processed"
TOY_GRAPH = ROOT / "data" / "toy" / "toy_mintal.json"
LANDMARKS_FILE = DATA_PROCESSED / "landmarks.json"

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
    "mintal": {
        "center": (7.0900, 125.5010),
        "dist": 1500,
        "bbox": (125.487423, 7.076526, 125.514577, 7.103474),
    },
    # "catalunan_grande": {"center": (..., ...), "dist": 1500},
    # "coastal_road": {"center": (..., ...), "dist": 1500},
}

# One OSM network per activity: runners can use footpaths and either direction
# of one-way streets; cyclists should respect one-way restrictions.
NETWORK_TYPE = {"running": "walk", "cycling": "bike"}

RUNNING_CUSTOM_FILTER = (
    '["highway"~"^(footway|path|pedestrian|steps|residential|living_street|'
    'unclassified|service|road|track|cycleway|tertiary|tertiary_link|'
    'secondary|secondary_link|primary|primary_link)$"]'
)
CUSTOM_FILTERS = {"running": RUNNING_CUSTOM_FILTER, "cycling": None}

# Elevation raster (GeoTIFF) covering Davao City. Tile N07E125 covers all three areas.
# Put the file in data/raw/ (it is git-ignored) and write down its source in the README.
DEM_PATH = DATA_RAW / "dem_N07E125.tif"

# Grades beyond this magnitude are treated as DEM noise and clipped (TODO: justify value).
GRADE_CLIP = 0.30
