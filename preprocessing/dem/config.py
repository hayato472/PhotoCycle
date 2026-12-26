from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[2]

RAW_DIR = ROOT_DIR / "data" / "raw" / "gsi" / "dem"

PROCESSED_DIR = ROOT_DIR / "data" / "processed" / "terrain"

METADATA_DIR = ROOT_DIR / "data" / "metadata"

DEM_PATH = PROCESSED_DIR / "yokohama_dem.tif"

SOURCE_PATH = PROCESSED_DIR / "yokohama_dem_source.tif"

METADATA_PATH = METADATA_DIR / "dem.json"

BASE_URL = "https://cyberjapandata.gsi.go.jp/xyz"

SOUTH = 35.440
NORTH = 35.470
WEST = 139.620
EAST = 139.660

# Additional geographic margin.
MARGIN_DEG = 0.002

TARGET_ZOOM = 15

TILE_SIZE = 256

EARTH_RADIUS_M = 6378137.0

WEB_MERCATOR_LIMIT = 20037508.342789244

CRS = "EPSG:3857"

NODATA = -9999.0

SOURCES = (
    ("dem5a", 15, 1),
    ("dem5b", 15, 2),
    ("dem5c", 15, 3),
    ("dem", 14, 4),
)

REQUEST_TIMEOUT = 30.0

REQUEST_INTERVAL = 0.2

MAX_RETRIES = 3