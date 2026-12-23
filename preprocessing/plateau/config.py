from pathlib import Path


# Project directories

ROOT_DIR = Path(__file__).resolve().parents[2]

RAW_DIR = ROOT_DIR / "data/raw/plateau"

EXTRACTED_DIR = RAW_DIR / "extracted/bldg"

PROCESSED_DIR = ROOT_DIR / "data/processed/buildings"

VISUALIZATION_DIR = ROOT_DIR / "data/visualization/plateau"

METADATA_DIR = ROOT_DIR / "data/metadata"


# Dataset information

DATASET_ID = "plateau-14100-yokohama-shi-2024"

DATASET_YEAR = 2024

ARCHIVE_PATH = (
    RAW_DIR
    / "14100_yokohama-shi_city_2024_citygml_2_op.zip"
)
DATASET_SOURCE_URL = (
    "https://www.geospatial.jp/ckan/dataset/"
    "plateau-14100-yokohama-shi-2024"
)

DATASET_SPECIFICATION_VERSION = 4

ARCHIVE_DOWNLOAD_URL = (
    "https://assets.cms.plateau.reearth.io/assets/"
    "04/96d45a-a30b-4c9f-88c0-c1323b5a0f86/"
    "14100_yokohama-shi_city_2024_citygml_2_op.zip"
)

ARCHIVE_MD5 = "2c99b5e91db110c36a65160a9b12735a"

ARCHIVE_SIZE_BYTES = 2777093929

EXPECTED_MISSING_MESH_CODES = (
    "53391552",
)

# Coordinate reference systems

SOURCE_CRS = "EPSG:6697"

SOURCE_HORIZONTAL_CRS = "EPSG:6668"

TARGET_HORIZONTAL_CRS = "EPSG:6677"


# Common local coordinate origin

ORIGIN_LATITUDE = 35.455

ORIGIN_LONGITUDE = 139.635

ORIGIN_HEIGHT = 0.0


# Geometry settings

PLANAR_TOLERANCE = 0.05

PREFERRED_LOD = 2

FALLBACK_LOD = 1


# Default test mesh

DEFAULT_MESH_CODE = "53391540"


# Target mesh codes

TARGET_MESH_CODES = (
    "53391429",
    "53391439",
    "53391449",
    "53391459",
    "53391469",
    "53391520",
    "53391521",
    "53391522",
    "53391530",
    "53391531",
    "53391532",
    "53391540",
    "53391541",
    "53391542",
    "53391550",
    "53391551",
    "53391552",
    "53391560",
    "53391561",
    "53391562"
)


def get_citygml_path(mesh_code):

    return (
        EXTRACTED_DIR
        / f"{mesh_code}_bldg_6697_op.gml"
    )


def get_available_mesh_codes():

    return [
        mesh_code
        for mesh_code in TARGET_MESH_CODES
        if get_citygml_path(mesh_code).is_file()
    ]


def get_missing_mesh_codes():

    return [
        mesh_code
        for mesh_code in TARGET_MESH_CODES
        if not get_citygml_path(mesh_code).is_file()
    ]


def get_output_path(mesh_code, suffix):

    return PROCESSED_DIR / f"{mesh_code}_{suffix}"


def create_output_directories():

    for directory in (
        PROCESSED_DIR,
        VISUALIZATION_DIR,
        METADATA_DIR
    ):

        directory.mkdir(
            parents=True,
            exist_ok=True
        )


def main():

    available = get_available_mesh_codes()

    missing = get_missing_mesh_codes()

    print("=== PLATEAU configuration ===")

    print("Dataset:", DATASET_ID)
    print("Year:", DATASET_YEAR)

    print("\n=== Coordinate system ===")

    print("Source CRS:", SOURCE_CRS)
    print("Target CRS:", TARGET_HORIZONTAL_CRS)

    print(
        "Origin:",
        ORIGIN_LATITUDE,
        ORIGIN_LONGITUDE,
        ORIGIN_HEIGHT
    )

    print("\n=== Mesh inventory ===")

    print("Target meshes:", len(TARGET_MESH_CODES))
    print("Available meshes:", len(available))
    print("Missing meshes:", len(missing))

    print("\nAvailable:")

    for mesh_code in available:
        print(mesh_code)

    print("\nMissing:")

    for mesh_code in missing:
        print(mesh_code)


if __name__ == "__main__":
    main()