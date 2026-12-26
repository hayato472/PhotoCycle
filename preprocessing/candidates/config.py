from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[2]

RAW_OSM_DIR = ROOT_DIR / "data/raw/osm"
BUILDING_DIR = ROOT_DIR / "data/processed/buildings"
OUTPUT_DIR = ROOT_DIR / "data/processed/candidates"
METADATA_DIR = ROOT_DIR / "data/metadata"
VISUALIZATION_DIR = ROOT_DIR / "data/visualization/candidates"

FOOTPRINT_PATH = OUTPUT_DIR / "building_footprints.parquet"
CANDIDATE_PATH = OUTPUT_DIR / "shooting_candidates.parquet"
METADATA_PATH = METADATA_DIR / "candidates.json"

GEOGRAPHIC_CRS = "EPSG:4326"
PROJECTED_CRS = "EPSG:6677"

SOUTH = 35.440
NORTH = 35.470
WEST = 139.620
EAST = 139.660

PATH_SPACING_M = 20.0
AREA_SPACING_M = 25.0
MIN_CANDIDATE_DISTANCE_M = 10.0

BUILDING_BUFFER_M = 1.0
WATER_BUFFER_M = 1.0

EYE_HEIGHT_M = 1.5

DENIED_ACCESS_VALUES = {
    "no",
    "private",
    "customers",
    "permit",
    "delivery",
    "agricultural",
    "forestry",
    "military",
}
