from functools import lru_cache
from pathlib import Path

from pydantic_settings import (
    BaseSettings,
    SettingsConfigDict,
)


BACKEND_DIR = Path(__file__).resolve().parents[2]

ROOT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "PhotoCycle API"

    odpt_api_key: str = ""

    mapbox_access_token: str = ""
    cors_allowed_origins: str = ""

    weather_api_base_url: str = (
        "https://api.open-meteo.com/v1"
    )

    data_dir: Path = ROOT_DIR / "data"
    terrain_relief_sha256: str = ""

    @property
    def resolved_data_dir(self) -> Path:

        if self.data_dir.is_absolute():
            return self.data_dir.resolve()

        return (
            BACKEND_DIR / self.data_dir
        ).resolve()

    # PLATEAU

    @property
    def building_data_dir(self) -> Path:
        return (
            self.resolved_data_dir
            / "processed"
            / "buildings"
        )

    @property
    def building_mesh_path(self) -> Path:
        return (
            self.building_data_dir
            / "yokohama_hybrid_mesh.npz"
        )

    @property
    def building_report_path(self) -> Path:
        return (
            self.building_data_dir
            / "yokohama_hybrid_report.json"
        )

    # Astronomy

    @property
    def astronomy_data_dir(self) -> Path:
        return self.resolved_data_dir / "raw" / "astronomy"

    @property
    def ephemeris_path(self) -> Path:
        return self.astronomy_data_dir / "de440s.bsp"

    @property
    def astronomy_metadata_path(self) -> Path:
        return self.resolved_data_dir / "metadata" / "astronomy.json"

    # Geoid

    @property
    def geoid_data_dir(self) -> Path:
        return self.resolved_data_dir / "raw" / "geoid"

    @property
    def geoid_grid_path(self) -> Path:
        return self.geoid_data_dir / "jp_gsi_gsigeo2011.tif"

    @property
    def geoid_metadata_path(self) -> Path:
        return self.resolved_data_dir / "metadata" / "geoid.json"
    # DEM

    @property
    def terrain_data_dir(self) -> Path:
        return self.resolved_data_dir / "processed" / "terrain"

    @property
    def dem_path(self) -> Path:
        return self.terrain_data_dir / "yokohama_dem.tif"

    @property
    def dem_source_path(self) -> Path:
        return self.terrain_data_dir / "yokohama_dem_source.tif"

    @property
    def dem_metadata_path(self) -> Path:
        return self.resolved_data_dir / "metadata" / "dem.json"


    # Shooting Candidates

    @property
    def candidate_data_dir(self) -> Path:
        return self.resolved_data_dir / "processed" / "candidates"

    @property
    def candidate_path(self) -> Path:
        return self.candidate_data_dir / "shooting_candidates.parquet"

    @property
    def candidate_metadata_path(self) -> Path:
        return self.resolved_data_dir / "metadata" / "candidates.json"

    # Landmarks

    @property
    def landmark_data_dir(self) -> Path:
        return self.resolved_data_dir / "processed" / "landmarks"

    @property
    def landmark_path(self) -> Path:
        return self.landmark_data_dir / "landmarks.json"

    @property
    def landmark_metadata_path(self) -> Path:
        return self.resolved_data_dir / "metadata" / "landmarks.json"

    @property
    def cosmo_clock_mesh_path(self) -> Path:
        return self.landmark_data_dir / "cosmo_clock_21.npz"

    @property
    def cosmo_clock_metadata_path(self) -> Path:
        return self.resolved_data_dir / "metadata" / "cosmo_clock_21.json"
    @property
    def resolved_cors_origins(self) -> list[str]:
        return list(dict.fromkeys(
            origin.strip().rstrip("/")
            for origin in self.cors_allowed_origins.split(",")
            if origin.strip()
        ))

@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
