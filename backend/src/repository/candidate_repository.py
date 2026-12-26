import hashlib
import json
import math

from numbers import Real
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

from pyproj import Transformer
from scipy.spatial import cKDTree

from src.model.shooting_candidate import (
    CandidateCategory,
    ShootingCandidate,
    NearbyCandidate,
)


class CandidateRepository:

    MAX_RADIUS_M = 10000.0
    MAX_LIMIT = 10000

    def __init__(
        self,
        candidate_path: Path,
        metadata_path: Path,
    ):
        self.candidate_path = Path(candidate_path)
        self.metadata_path = Path(metadata_path)

        self._candidates = ()
        self._by_id = {}
        self._coordinates = None
        self._tree = None

        self._transformer = Transformer.from_crs(
            "EPSG:4326",
            "EPSG:6677",
            always_xy=True,
        )

    @property
    def is_loaded(self) -> bool:
        return self._tree is not None

    @property
    def count(self) -> int:
        return len(self._candidates)

    def load(self):

        if self.is_loaded:
            return

        metadata = json.loads(
            self.metadata_path.read_text(
                encoding="utf-8"
            )
        )

        if (
            self.candidate_path.stat().st_size
            != metadata["size_bytes"]
        ):
            raise ValueError(
                "Candidate file size mismatch"
            )

        digest = hashlib.sha256(
            self.candidate_path.read_bytes()
        ).hexdigest()

        if digest != metadata["sha256"]:
            raise ValueError(
                "Candidate checksum mismatch"
            )

        gdf = gpd.read_parquet(
            self.candidate_path
        )

        if gdf.empty:
            raise ValueError(
                "Empty candidate dataset"
            )

        if len(gdf) != metadata["candidate_count"]:
            raise ValueError(
                "Candidate count mismatch"
            )

        if (
            gdf.crs is None
            or gdf.crs.to_epsg() != 6677
        ):
            raise ValueError(
                "Unexpected candidate CRS"
            )

        if not gdf["candidate_id"].is_unique:
            raise ValueError(
                "Duplicate candidate IDs"
            )

        if gdf["candidate_id"].isna().any():
            raise ValueError(
                "Missing candidate ID"
            )

        if (
            gdf.geometry.isna().any()
            or gdf.geometry.is_empty.any()
            or not gdf.geometry.is_valid.all()
            or not (gdf.geometry.geom_type == "Point").all()
        ):
            raise ValueError(
                "Invalid candidate geometry"
            )

        numeric_columns = [
            "latitude",
            "longitude",
            "ground_elevation_m",
            "eye_height_m",
            "orthometric_height_m",
            "ellipsoid_height_m",
            "geoid_height_m",
        ]

        for column in numeric_columns:
            values = gdf[column].to_numpy(
                dtype=np.float64
            )

            if not np.isfinite(values).all():
                raise ValueError(
                    f"Invalid candidate values: {column}"
                )

        if not gdf["latitude"].between(-90, 90).all():
            raise ValueError("Invalid latitude")

        if not gdf["longitude"].between(-180, 180).all():
            raise ValueError("Invalid longitude")

        if not gdf["eye_height_m"].between(0, 10).all():
            raise ValueError("Invalid eye height")

        if not np.allclose(
            gdf["ground_elevation_m"]
            + gdf["eye_height_m"],
            gdf["orthometric_height_m"],
            atol=1e-8,
            rtol=0,
        ):
            raise ValueError(
                "Orthometric height mismatch"
            )

        if not np.allclose(
            gdf["orthometric_height_m"]
            + gdf["geoid_height_m"],
            gdf["ellipsoid_height_m"],
            atol=1e-8,
            rtol=0,
        ):
            raise ValueError(
                "Ellipsoid height mismatch"
            )

        coordinates = np.column_stack([
            gdf.geometry.x.to_numpy(),
            gdf.geometry.y.to_numpy(),
        ])

        if not np.isfinite(coordinates).all():
            raise ValueError(
                "Invalid projected coordinates"
            )

        east, north = self._transformer.transform(
            gdf["longitude"].to_numpy(),
            gdf["latitude"].to_numpy(),
        )

        expected = np.column_stack([
            east,
            north,
        ])

        if not np.allclose(
            coordinates,
            expected,
            atol=0.05,
            rtol=0,
        ):
            raise ValueError(
                "Candidate coordinate mismatch"
            )

        candidates = []

        for row in gdf.itertuples(index=False):

            candidate = ShootingCandidate(
                candidate_id=str(row.candidate_id),
                osm_id=str(row.osm_id),
                category=CandidateCategory(
                    row.category
                ),
                name=(
                    None
                    if pd.isna(row.name)
                    else str(row.name)
                ),
                priority=int(row.priority),
                latitude=float(row.latitude),
                longitude=float(row.longitude),
                projected_east_m=float(row.geometry.x),
                projected_north_m=float(row.geometry.y),
                ground_elevation_m=float(
                    row.ground_elevation_m
                ),
                eye_height_m=float(row.eye_height_m),
                orthometric_height_m=float(
                    row.orthometric_height_m
                ),
                ellipsoid_height_m=float(
                    row.ellipsoid_height_m
                ),
                geoid_height_m=float(
                    row.geoid_height_m
                ),
                dem_source=str(row.dem_source),
                access_verified=False,
                elevation_verified=False,
            )

            candidates.append(candidate)

        tree = cKDTree(
            coordinates,
            copy_data=True,
        )

        coordinates.setflags(write=False)

        self._coordinates = coordinates
        self._candidates = tuple(candidates)

        self._by_id = {
            candidate.candidate_id: candidate
            for candidate in candidates
        }

        self._tree = tree

    def _require_loaded(self):
        if not self.is_loaded:
            raise RuntimeError(
                "Candidate repository is not loaded"
            )

    @staticmethod
    def _validate_number(value, name):

        if (
            isinstance(value, bool)
            or not isinstance(value, Real)
            or not math.isfinite(value)
        ):
            raise ValueError(
                f"Invalid {name}"
            )

        return float(value)

    def get_by_id(
        self,
        candidate_id: str,
    ) -> ShootingCandidate | None:

        self._require_loaded()

        return self._by_id.get(candidate_id)

    def search_nearby(
        self,
        latitude: float,
        longitude: float,
        radius_m: float = 1000.0,
        limit: int = 100,
        categories: set[CandidateCategory] | None = None,
    ) -> list[NearbyCandidate]:

        self._require_loaded()

        latitude = self._validate_number(
            latitude, "latitude"
        )
        longitude = self._validate_number(
            longitude, "longitude"
        )
        radius_m = self._validate_number(
            radius_m, "radius"
        )

        if not -90 <= latitude <= 90:
            raise ValueError("Invalid latitude")

        if not -180 <= longitude <= 180:
            raise ValueError("Invalid longitude")

        if not 0 < radius_m <= self.MAX_RADIUS_M:
            raise ValueError("Invalid radius")

        if (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or not 1 <= limit <= self.MAX_LIMIT
        ):
            raise ValueError("Invalid limit")

        if categories is not None:
            categories = {
                CandidateCategory(category)
                for category in categories
            }

        east, north = self._transformer.transform(
            longitude,
            latitude,
        )

        if not (
            math.isfinite(east)
            and math.isfinite(north)
        ):
            raise ValueError(
                "Coordinate transformation failed"
            )

        origin = np.array([east, north])

        indices = self._tree.query_ball_point(
            origin,
            radius_m,
        )

        results = []

        for index in indices:

            candidate = self._candidates[index]

            if (
                categories is not None
                and candidate.category not in categories
            ):
                continue

            distance = float(
                np.linalg.norm(
                    self._coordinates[index] - origin
                )
            )

            if distance > radius_m:
                continue

            results.append(
                NearbyCandidate(
                    candidate=candidate,
                    distance_m=distance,
                )
            )

        results.sort(
            key=lambda result: (
                result.distance_m,
                result.candidate.candidate_id,
            )
        )

        return results[:limit]
