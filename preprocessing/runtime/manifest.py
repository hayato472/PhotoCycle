from pathlib import Path


SCHEMA_VERSION = 1

PACKAGE_NAME = "photocycle-runtime-yokohama-v1"

ROOT_DIR = Path(__file__).resolve().parents[2]

RUNTIME_FILES = (
    "data/processed/buildings/yokohama_hybrid_mesh.npz",
    "data/processed/buildings/yokohama_hybrid_report.json",
    "data/raw/astronomy/de440s.bsp",
    "data/raw/geoid/jp_gsi_gsigeo2011.tif",
    "data/processed/terrain/yokohama_dem.tif",
    "data/processed/terrain/yokohama_dem_source.tif",
    "data/processed/candidates/shooting_candidates.parquet",
    "data/processed/landmarks/landmarks.json",
    "data/processed/landmarks/cosmo_clock_21.npz",
    "data/metadata/astronomy.json",
    "data/metadata/geoid.json",
    "data/metadata/dem.json",
    "data/metadata/candidates.json",
    "data/metadata/landmarks.json",
    "data/metadata/cosmo_clock_21.json",
)
