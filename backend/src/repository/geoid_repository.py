"""Repository for the verified GSIGEO2011 geoid grid."""

import hashlib
import json

from pathlib import Path

import numpy as np
import rasterio

from src.model.vertical_datum import GeoidInfo

from src.utils.numeric_validation import (
    validate_real_scalar,
    validate_real_array,
)
class GeoidCoverageError(ValueError):
    """Raised when geoid interpolation is unavailable."""


class GeoidRepository:
    """Load and interpolate a local GSIGEO2011 grid."""

    EXPECTED_SIZE_BYTES = 428043
    # Floating-point tolerance in grid-index units.
    GRID_BOUNDARY_TOLERANCE = 1e-11
    GRID_INTEGER_SNAP_TOLERANCE = 1e-11

    EXPECTED_SHA256 = (
        "1b17b754224e1a7ffc8e281591bb33840"
        "832b2a04876c51ce50959181b4102e5"
    )

    def __init__(
        self,
        grid_path: Path,
        metadata_path: Path,
    ) -> None:

        self.grid_path = Path(grid_path)
        self.metadata_path = Path(metadata_path)

        self._values = None
        self._valid_mask = None
        self._inverse_transform = None
        self._info = None

    @property
    def is_loaded(self) -> bool:
        return self._info is not None

    @property
    def info(self) -> GeoidInfo:

        if self._info is None:
            raise RuntimeError(
                "Geoid grid is not loaded."
            )

        return self._info

    @property
    def array_memory_bytes(self) -> int:

        self._require_loaded()

        return int(
            self._values.nbytes
            + self._valid_mask.nbytes
        )

    def _require_loaded(self) -> None:

        if not self.is_loaded:
            raise RuntimeError(
                "Geoid grid is not loaded."
            )

    @staticmethod
    def _calculate_sha256(path: Path) -> str:

        digest = hashlib.sha256()

        with path.open("rb") as file:

            for chunk in iter(
                lambda: file.read(1024 * 1024),
                b"",
            ):
                digest.update(chunk)

        return digest.hexdigest()

    def _load_metadata(self) -> dict:

        with self.metadata_path.open(
            "r",
            encoding="utf-8",
        ) as file:

            metadata = json.load(file)

        if metadata["schema_version"] != 1:
            raise ValueError(
                "Unsupported geoid metadata schema."
            )

        if metadata["dataset"]["name"] != "GSIGEO2011":
            raise ValueError(
                "Unexpected geoid dataset."
            )

        if metadata["dataset"]["version"] != "2.1":
            raise ValueError(
                "Unexpected geoid version."
            )

        if metadata["validation"]["passed"] is not True:
            raise ValueError(
                "Geoid metadata is not validated."
            )

        expected_crs = {
            "ellipsoid": "GRS80",
            "geographic_3d": "EPSG:6667",
            "geographic_2d": "EPSG:6668",
            "vertical": "EPSG:6695",
            "compound": "EPSG:6697",
        }

        if (
            metadata["coordinate_reference_systems"]
            != expected_crs
        ):
            raise ValueError(
                "Unexpected geoid coordinate systems."
            )

        return metadata

    def _verify_integrity(
        self,
        metadata: dict,
    ) -> None:

        file_info = metadata["file"]

        if file_info["filename"] != self.grid_path.name:
            raise ValueError(
                "Geoid filename mismatch."
            )

        actual_size = self.grid_path.stat().st_size

        if (
            actual_size != self.EXPECTED_SIZE_BYTES
            or actual_size != file_info["size_bytes"]
        ):
            raise ValueError(
                "Geoid file size mismatch."
            )

        actual_sha256 = self._calculate_sha256(
            self.grid_path
        )

        if (
            actual_sha256 != self.EXPECTED_SHA256
            or actual_sha256 != file_info["sha256"]
        ):
            raise ValueError(
                "Geoid SHA-256 mismatch."
            )

    def load(self) -> None:
        """Load and verify the grid once."""

        if self.is_loaded:
            return

        metadata = self._load_metadata()

        self._verify_integrity(metadata)

        grid_metadata = metadata["grid"]

        with rasterio.open(self.grid_path) as dataset:

            if dataset.driver != "GTiff":
                raise ValueError(
                    "Expected GeoTIFF."
                )

            if dataset.crs is None:
                raise ValueError(
                    "Missing grid CRS."
                )

            if dataset.crs.to_epsg() != 6667:
                raise ValueError(
                    "Unexpected grid CRS."
                )

            if dataset.count != 1:
                raise ValueError(
                    "Expected a single grid band."
                )

            if (
                dataset.width != 1201
                or dataset.height != 1800
                or dataset.width != grid_metadata["width"]
                or dataset.height != grid_metadata["height"]
            ):
                raise ValueError(
                    "Unexpected grid dimensions."
                )

            if dataset.dtypes[0] != "float32":
                raise ValueError(
                    "Unexpected grid dtype."
                )

            if dataset.nodata != -32768.0:
                raise ValueError(
                    "Unexpected grid NoData value."
                )

            tags = dataset.tags()

            if tags.get("AREA_OR_POINT") != "Point":
                raise ValueError(
                    "Expected point-registered grid."
                )

            if tags.get("target_crs_epsg_code") != "6695":
                raise ValueError(
                    "Unexpected target vertical CRS."
                )

            if dataset.descriptions[0] != "geoid_undulation":
                raise ValueError(
                    "Unexpected grid band description."
                )

            if dataset.units[0] != "metre":
                raise ValueError(
                    "Unexpected grid unit."
                )

            transform = dataset.transform

            if (
                transform.b != 0
                or transform.d != 0
                or transform.a <= 0
                or transform.e >= 0
            ):
                raise ValueError(
                    "Unsupported grid orientation."
                )

            longitude_resolution = abs(transform.a)
            latitude_resolution = abs(transform.e)

            if not np.isclose(
                longitude_resolution,
                0.025,
                rtol=0,
                atol=1e-12,
            ):
                raise ValueError(
                    "Unexpected longitude resolution."
                )

            if not np.isclose(
                latitude_resolution,
                0.0166666666667,
                rtol=0,
                atol=1e-12,
            ):
                raise ValueError(
                    "Unexpected latitude resolution."
                )

            masked_values = dataset.read(
                1,
                masked=True,
            )

            values = np.ascontiguousarray(
                masked_values.data,
                dtype=np.float32,
            )

            valid_mask = np.ascontiguousarray(
                ~np.ma.getmaskarray(masked_values)
                & np.isfinite(values)
                & (values != dataset.nodata),
                dtype=np.bool_,
            )

            valid_cells = int(
                np.count_nonzero(valid_mask)
            )

            if (
                valid_cells != 162782
                or valid_cells
                != grid_metadata["statistics"]["valid_cells"]
            ):
                raise ValueError(
                    "Unexpected valid grid cell count."
                )

            bounds = dataset.bounds

            info = GeoidInfo(
                dataset=metadata["dataset"]["name"],
                version=metadata["dataset"]["version"],
                provider=metadata["dataset"]["provider"],
                filename=self.grid_path.name,
                size_bytes=metadata["file"]["size_bytes"],
                sha256=metadata["file"]["sha256"],
                geographic_crs="EPSG:6667",
                vertical_crs="EPSG:6695",
                compound_crs="EPSG:6697",
                width=dataset.width,
                height=dataset.height,
                longitude_resolution_deg=longitude_resolution,
                latitude_resolution_deg=latitude_resolution,
                west=bounds.left,
                south=bounds.bottom,
                east=bounds.right,
                north=bounds.top,
                nodata=float(dataset.nodata),
                valid_cells=valid_cells,
                reported_standard_deviation_m=metadata[
                    "model_accuracy"
                ]["reported_standard_deviation_m"],
            )

        values.setflags(write=False)
        valid_mask.setflags(write=False)

        self._values = values
        self._valid_mask = valid_mask
        self._inverse_transform = ~transform
        self._info = info

    def get_geoid_height(
        self,
        latitude: float,
        longitude: float,
    ) -> float:
        """Return geoid height at a single location."""

        latitude = validate_real_scalar(
            latitude,
            "latitude",
        )

        longitude = validate_real_scalar(
            longitude,
            "longitude",
        )

        result = self.get_geoid_heights(
            np.array([latitude], dtype=np.float64),
            np.array([longitude], dtype=np.float64),
        )

        return float(result[0])



    def get_geoid_heights(
        self,
        latitudes,
        longitudes,
    ) -> np.ndarray:
        """Interpolate geoid heights for multiple locations."""

        self._require_loaded()

        latitudes = validate_real_array(
            latitudes,
            "latitudes",
        )

        longitudes = validate_real_array(
            longitudes,
            "longitudes",
        )

        if latitudes.shape != longitudes.shape:
            raise ValueError(
                "Coordinate array shapes must match."
            )

        if latitudes.size == 0:
            raise ValueError(
                "Coordinate arrays must not be empty."
            )

        if (
            not np.isfinite(latitudes).all()
            or not np.isfinite(longitudes).all()
        ):
            raise ValueError(
                "Coordinates must be finite."
            )

        if (
            np.any(latitudes < -90)
            or np.any(latitudes > 90)
            or np.any(longitudes < -180)
            or np.any(longitudes > 180)
        ):
            raise ValueError(
                "Geographic coordinates out of range."
            )

        inverse = self._inverse_transform

        columns = (
            inverse.a * longitudes
            + inverse.b * latitudes
            + inverse.c
            - 0.5
        )

        rows = (
            inverse.d * longitudes
            + inverse.e * latitudes
            + inverse.f
            - 0.5
        )

        tolerance = self.GRID_BOUNDARY_TOLERANCE

        outside = (
            (columns < -tolerance)
            | (columns > self.info.width - 1 + tolerance)
            | (rows < -tolerance)
            | (rows > self.info.height - 1 + tolerance)
        )

        if outside.any():

            index = int(np.flatnonzero(outside)[0])

            raise GeoidCoverageError(
                f"Coordinate outside geoid grid "
                f"at index {index}."
            )

        # Clamp only coordinates that passed the
        # tolerance-aware coverage check.
        columns = np.clip(
            columns,
            0.0,
            self.info.width - 1,
        )

        rows = np.clip(
            rows,
            0.0,
            self.info.height - 1,
        )

        # Snap coordinates that are numerically close
        # to integer grid indices.
        snap_tolerance = self.GRID_INTEGER_SNAP_TOLERANCE

        nearest_columns = np.rint(columns)
        nearest_rows = np.rint(rows)

        columns = np.where(
            np.abs(columns - nearest_columns)
            <= snap_tolerance,
            nearest_columns,
            columns,
        )

        rows = np.where(
            np.abs(rows - nearest_rows)
            <= snap_tolerance,
            nearest_rows,
            rows,
        )

        # Internal boundaries select the east/south cell.
        # The outermost grid indices use the last cell.
        column0 = np.minimum(
            np.floor(columns).astype(np.int64),
            self.info.width - 2,
        )

        row0 = np.minimum(
            np.floor(rows).astype(np.int64),
            self.info.height - 2,
        )

        column1 = column0 + 1
        row1 = row0 + 1

        valid = (
            self._valid_mask[row0, column0]
            & self._valid_mask[row0, column1]
            & self._valid_mask[row1, column0]
            & self._valid_mask[row1, column1]
        )

        if not valid.all():

            index = int(np.flatnonzero(~valid)[0])

            raise GeoidCoverageError(
                f"Missing neighboring grid values "
                f"at index {index}."
            )

        u = columns - column0
        v = rows - row0

        n00 = self._values[
            row0, column0
        ].astype(np.float64)

        n10 = self._values[
            row0, column1
        ].astype(np.float64)

        n01 = self._values[
            row1, column0
        ].astype(np.float64)

        n11 = self._values[
            row1, column1
        ].astype(np.float64)

        results = (
            (1 - u) * (1 - v) * n00
            + u * (1 - v) * n10
            + (1 - u) * v * n01
            + u * v * n11
        )

        if not np.isfinite(results).all():
            raise ValueError(
                "Non-finite interpolation result."
            )

        return results