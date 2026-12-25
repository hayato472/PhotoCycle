"""Configuration for the GSIGEO2011 geoid dataset."""

from pathlib import Path


# Project paths
ROOT_DIR = Path(__file__).resolve().parents[2]

DATA_DIR = ROOT_DIR / "data"

RAW_GEOID_DIR = DATA_DIR / "raw" / "geoid"
METADATA_DIR = DATA_DIR / "metadata"


# Dataset information
DATASET_NAME = "GSIGEO2011"
DATASET_VERSION = "2.1"

SOURCE_FILENAME = "gsigeo2011_ver2_1.asc"
GRID_FILENAME = "jp_gsi_gsigeo2011.tif"

PROVIDER = "Geospatial Information Authority of Japan"
DISTRIBUTOR = "OSGeo PROJ-data"

DOWNLOAD_URL = (
    "https://cdn.proj.org/"
    "jp_gsi_gsigeo2011.tif"
)

SOURCE_URL = "https://fgd.gsi.go.jp/download/geoid.php"

README_URL = (
    "https://raw.githubusercontent.com/"
    "OSGeo/PROJ-data/master/"
    "jp_gsi/jp_gsi_README.txt"
)

LICENSE = "CC-BY-4.0"
LICENSE_URL = (
    "https://creativecommons.org/licenses/by/4.0/"
)

GSI_APPROVAL_NUMBER = "R 2JHs 501"


# File integrity
EXPECTED_SIZE_BYTES = 428043

EXPECTED_SHA256 = (
    "1b17b754224e1a7ffc8e281591bb33840"
    "832b2a04876c51ce50959181b4102e5"
)


# Output paths
GRID_PATH = RAW_GEOID_DIR / GRID_FILENAME

METADATA_PATH = METADATA_DIR / "geoid.json"


# Coordinate reference systems
SOURCE_CRS = "EPSG:6667"
HORIZONTAL_CRS = "EPSG:6668"
VERTICAL_CRS = "EPSG:6695"
COMPOUND_CRS = "EPSG:6697"

ELLIPSOID = "GRS80"


# Grid properties
LATITUDE_RESOLUTION_DEG = 0.0166666666667
LONGITUDE_RESOLUTION_DEG = 0.025

SOURCE_NODATA_VALUE = 999.0

MODEL_STANDARD_DEVIATION_M = 0.018


# PhotoCycle target area
TARGET_SOUTH = 35.440
TARGET_NORTH = 35.470

TARGET_WEST = 139.620
TARGET_EAST = 139.660


# Reference points from PROJ-data validation.
# Each tuple contains:
# (latitude, longitude, reference_geoid_height_m)

REFERENCE_POINTS = (
    (34.290, 135.630, 39.8601),
    (36.103, 140.087, 40.1817),
    (43.217, 143.129, 30.6389),
    (38.675, 139.886, 40.1281),
    (36.344, 137.654, 42.8956),
    (33.179, 130.063, 32.3036),
    (39.801, 141.322, 41.8862),
)


# Numerical validation tolerances
REFERENCE_TOLERANCE_M = 0.001
ROUNDTRIP_TOLERANCE_M = 0.000001


# Download settings
DOWNLOAD_TIMEOUT_SECONDS = 60
DOWNLOAD_CHUNK_SIZE = 1024 * 1024