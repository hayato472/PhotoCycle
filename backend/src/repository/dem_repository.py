import hashlib
from io import BytesIO
import json

from pathlib import Path

import numpy as np
import rasterio

from pyproj import Transformer

from src.model.elevation import (
    DEMSource,
    ElevationResult,
    ElevationStatus,
    InterpolationMethod,
)


SOURCE_CODES = {
    1: DEMSource.DEM5A,
    2: DEMSource.DEM5B,
    3: DEMSource.DEM5C,
    4: DEMSource.DEM10B,
}

MAX_BATCH_SIZE = 100_000


class DEMRepository:

    def __init__(
        self,
        dem_path: Path,
        source_path: Path,
        metadata_path: Path,
    ):

        self.dem_path = Path(dem_path)
        self.source_path = Path(source_path)
        self.metadata_path = Path(metadata_path)

        self._loaded = False
        self._relief = None

        self._transformer = Transformer.from_crs(
            "EPSG:4326",
            "EPSG:3857",
            always_xy=True,
        )

    @property
    def is_loaded(self):

        return self._loaded

    @staticmethod
    def _verify_file(path, record):

        if not path.is_file():
            raise FileNotFoundError(path)

        if path.stat().st_size != record["size_bytes"]:
            raise ValueError(f"File size mismatch: {path}")

        actual = hashlib.sha256(
            path.read_bytes()
        ).hexdigest()

        if actual != record["sha256"]:
            raise ValueError(f"Checksum mismatch: {path}")

    def load(self):

        if self._loaded:
            return

        metadata = json.loads(
            self.metadata_path.read_text(
                encoding="utf-8"
            )
        )

        self._verify_file(
            self.dem_path,
            metadata["files"]["dem"],
        )

        self._verify_file(
            self.source_path,
            metadata["files"]["source"],
        )

        with rasterio.open(
            self.dem_path
        ) as dem, rasterio.open(
            self.source_path
        ) as sources:

            if dem.crs.to_epsg() != 3857:
                raise ValueError("Invalid DEM CRS")

            if dem.crs != sources.crs:
                raise ValueError("CRS mismatch")

            if dem.transform != sources.transform:
                raise ValueError("Transform mismatch")

            if dem.shape != sources.shape:
                raise ValueError("Shape mismatch")

            if dem.count != 1 or sources.count != 1:
                raise ValueError("Invalid raster band count")

            if dem.dtypes[0] != "float32":
                raise ValueError("Invalid DEM dtype")

            if sources.dtypes[0] != "uint8":
                raise ValueError("Invalid source dtype")

            if dem.nodata != -9999.0:
                raise ValueError("Invalid DEM NoData")

            if sources.nodata != 0:
                raise ValueError("Invalid source NoData")

            heights = dem.read(1)

            codes = sources.read(1)

            transform = dem.transform

        if not np.all(np.isfinite(heights)):
            raise ValueError("Non-finite elevation")

        if not np.all(np.isin(codes, [0, 1, 2, 3, 4])):
            raise ValueError("Invalid source code")

        if not np.array_equal(
            heights == -9999.0,
            codes == 0,
        ):
            raise ValueError("NoData mask mismatch")

        if not np.any(codes != 0):
            raise ValueError("No valid elevation")

        if (
            transform.b != 0
            or transform.d != 0
            or transform.a <= 0
            or transform.e >= 0
        ):
            raise ValueError("Unsupported raster transform")

        if heights.shape != (
            metadata["height"],
            metadata["width"],
        ):
            raise ValueError("Metadata shape mismatch")

        if list(transform)[:6] != metadata["transform"]:
            raise ValueError("Metadata transform mismatch")

        heights.setflags(write=False)

        codes.setflags(write=False)

        self._heights = heights
        self._codes = codes
        self._transform = transform
        self._height, self._width = heights.shape
        self._metadata = metadata

        self._loaded = True

    @staticmethod
    def _validate_coordinates(latitudes, longitudes):

        for values in (latitudes, longitudes):

            if np.ma.isMaskedArray(values):
                raise ValueError("Masked coordinates")

            array = np.asarray(values)

            if array.dtype.kind not in "iuf":
                raise ValueError("Invalid coordinate type")

        lat = np.asarray(
            latitudes,
            dtype=np.float64,
        )

        lon = np.asarray(
            longitudes,
            dtype=np.float64,
        )

        if lat.ndim != 1 or lon.ndim != 1:
            raise ValueError("Coordinates must be 1D")

        if lat.shape != lon.shape:
            raise ValueError("Coordinate shape mismatch")

        if not 1 <= lat.size <= MAX_BATCH_SIZE:
            raise ValueError("Invalid batch size")

        if not (
            np.all(np.isfinite(lat))
            and np.all(np.isfinite(lon))
        ):
            raise ValueError("Non-finite coordinates")

        if np.any(np.abs(lat) > 85.05112878):
            raise ValueError("Latitude outside Web Mercator")

        if np.any(np.abs(lon) > 180):
            raise ValueError("Invalid longitude")

        return lat, lon

    def load_relief(self, digest):
        """Optional relief bounds, never visible to the elevation API."""
        path = self.source_path.with_name('yokohama_relief_bounds.npz')
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError('Relief checksum mismatch')
        with np.load(BytesIO(raw), allow_pickle=False) as data:
            if data['source'].item() != hashlib.sha256(self.source_path.read_bytes()).hexdigest():
                raise ValueError('Relief source mismatch')
            r, c, lo, hi = (data[k] for k in ('row', 'col', 'low', 'high'))
        if (r.ndim != 1 or not r.size or not r.shape == c.shape == lo.shape == hi.shape
                or r.dtype != np.int64 or c.dtype != np.int64
                or lo.dtype != np.float64 or hi.dtype != np.float64
                or r.min() < 0 or c.min() < 0 or r.max() >= self._height or c.max() >= self._width
                or not np.isfinite([lo, hi]).all() or (lo > hi).any()
                or np.any(self._codes[r, c]) or np.unique(r * self._width + c).size != r.size):
            raise ValueError('Invalid relief bounds')
        layers = np.full((2, self._height, self._width), np.nan)
        layers[:, r, c] = lo, hi
        layers.setflags(write=False)
        self._relief = layers

    def terrain_bounds(self, latitudes, longitudes):
        """Orthometric lower/upper envelopes. Missing support stays NaN."""
        return self._sample(latitudes, longitudes, InterpolationMethod.BILINEAR, bounds=True)

    def _sample(self, latitudes, longitudes, interpolation, *, bounds=False):
        if not self._loaded:
            raise RuntimeError("DEM not loaded")

        interpolation = InterpolationMethod(
            interpolation
        )

        lat, lon = self._validate_coordinates(
            latitudes,
            longitudes,
        )

        x, y = self._transformer.transform(
            lon,
            lat,
        )

        # Pixel coordinates relative to raster edges.
        cols = (
            (x - self._transform.c)
            / self._transform.a
        )

        rows = (
            (y - self._transform.f)
            / self._transform.e
        )

        inside = (
            (cols >= 0)
            & (cols < self._width)
            & (rows >= 0)
            & (rows < self._height)
        )

        values = np.full(
            lat.size,
            np.nan,
            dtype=np.float64,
        )

        codes = np.zeros(
            lat.size,
            dtype=np.uint8,
        )

        # 0: outside, 1: no data,
        # 2: available, 3: mixed source.
        states = np.zeros(
            lat.size,
            dtype=np.uint8,
        )

        if bounds:
            upper = values.copy()
        indices = np.flatnonzero(inside)

        states[indices] = 1

        if interpolation == InterpolationMethod.NEAREST:

            r = np.floor(
                rows[indices]
            ).astype(np.int64)

            c = np.floor(
                cols[indices]
            ).astype(np.int64)

            source = self._codes[r, c]

            valid = source != 0

            accepted = indices[valid]

            values[accepted] = self._heights[
                r[valid],
                c[valid],
            ]

            codes[accepted] = source[valid]

            states[accepted] = 2

        else:

            # Raster values are located at pixel centers.
            rr = rows[indices] - 0.5

            cc = cols[indices] - 0.5

            r0 = np.floor(rr).astype(np.int64)

            c0 = np.floor(cc).astype(np.int64)

            r1 = r0 + 1

            c1 = c0 + 1

            valid_bounds = (
                (r0 >= 0)
                & (c0 >= 0)
                & (r1 < self._height)
                & (c1 < self._width)
            )

            states[indices[~valid_bounds]] = 0

            indices = indices[valid_bounds]

            rr = rr[valid_bounds]
            cc = cc[valid_bounds]

            r0 = r0[valid_bounds]
            r1 = r1[valid_bounds]

            c0 = c0[valid_bounds]
            c1 = c1[valid_bounds]

            source = np.stack([
                self._codes[r0, c0],
                self._codes[r0, c1],
                self._codes[r1, c0],
                self._codes[r1, c1],
            ], axis=1)

            no_data = np.any(
                source == 0,
                axis=1,
            )

            same_source = np.all(
                source == source[:, :1],
                axis=1,
            )

            mixed = ~no_data & ~same_source

            states[indices[mixed]] = 3
            if bounds and np.any(mixed):
                corners = np.stack([
                    self._heights[r0[mixed], c0[mixed]],
                    self._heights[r0[mixed], c1[mixed]],
                    self._heights[r1[mixed], c0[mixed]],
                    self._heights[r1[mixed], c1[mixed]],
                ])
                values[indices[mixed]] = corners.min(axis=0)
                upper[indices[mixed]] = corners.max(axis=0)

            if bounds and self._relief is not None and no_data.any():
                # Keep measured corners, require support at every missing corner.
                rr_gap = np.stack((r0, r0, r1, r1), axis=1)[no_data]
                cc_gap = np.stack((c0, c1, c0, c1), axis=1)[no_data]
                heights = self._heights[rr_gap, cc_gap]
                limits = np.where(source[no_data] == 0,
                                  self._relief[:, rr_gap, cc_gap], heights)
                values[indices[no_data]] = limits[0].min(axis=1)
                upper[indices[no_data]] = limits[1].max(axis=1)

            valid = ~no_data & same_source

            accepted = indices[valid]

            u = cc[valid] - c0[valid]

            v = rr[valid] - r0[valid]

            r0 = r0[valid]
            r1 = r1[valid]

            c0 = c0[valid]
            c1 = c1[valid]

            h00 = self._heights[r0, c0]
            h10 = self._heights[r0, c1]
            h01 = self._heights[r1, c0]
            h11 = self._heights[r1, c1]

            values[accepted] = (
                (1 - u) * (1 - v) * h00
                + u * (1 - v) * h10
                + (1 - u) * v * h01
                + u * v * h11
            )

            codes[accepted] = source[valid, 0]

            states[accepted] = 2

        if bounds:
            upper[accepted] = values[accepted]
            return values, upper
        return lat, lon, interpolation, states, codes, values

    def get_elevations(
        self,
        latitudes,
        longitudes,
        interpolation=InterpolationMethod.BILINEAR,
    ):

        lat, lon, interpolation, states, codes, values = self._sample(
            latitudes, longitudes, interpolation
        )
        status_map = {
            0: ElevationStatus.OUTSIDE_COVERAGE,
            1: ElevationStatus.NO_DATA,
            2: ElevationStatus.AVAILABLE,
            3: ElevationStatus.MIXED_SOURCE,
        }

        return [
            ElevationResult(
                latitude=float(lat[i]),
                longitude=float(lon[i]),
                status=status_map[int(states[i])],
                ground_elevation_m=(
                    float(values[i])
                    if states[i] == 2
                    else None
                ),
                source=SOURCE_CODES.get(int(codes[i])),
                interpolation=interpolation,
            )
            for i in range(lat.size)
        ]

    def get_elevation(
        self,
        latitude,
        longitude,
        interpolation=InterpolationMethod.BILINEAR,
    ):

        return self.get_elevations(
            [latitude],
            [longitude],
            interpolation,
        )[0]
