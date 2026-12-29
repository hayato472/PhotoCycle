
from dataclasses import dataclass
import math
from time import perf_counter

import numpy as np

from shapely.geometry import Polygon, MultiPolygon
from shapely.geometry.base import BaseGeometry
from shapely.strtree import STRtree

from src.algorithm.composition.silhouette_relationship import (
    extract_openings,
)


@dataclass(frozen=True, slots=True)
class PreparedLandmarkGeometry:

    geometry: BaseGeometry
    boundary: BaseGeometry

    area: float
    bounds: tuple[float, float, float, float]

    width: float
    height: float
    equivalent_diameter: float
    fill_ratio: float

    openings: BaseGeometry
    opening_components: tuple[Polygon, ...]
    opening_boundaries: tuple[BaseGeometry, ...]
    opening_areas: np.ndarray

    filled_geometry: BaseGeometry

    segment_starts: np.ndarray
    segment_vectors: np.ndarray
    segment_squared_lengths: np.ndarray

    opening_tree: STRtree

    elapsed_ms: float

    @property
    def opening_count(self) -> int:

        return len(self.opening_components)

    @property
    def segment_count(self) -> int:

        return len(self.segment_starts)

    def query_opening_indices(
        self,
        geometry: BaseGeometry,
    ) -> np.ndarray:

        indices = self.opening_tree.query(
            geometry,
            predicate="intersects",
        )

        # Preserve the original component order.
        indices = np.sort(
            np.asarray(indices, dtype=np.int64)
        )

        indices.setflags(write=False)

        return indices


def _polygon_components(geometry):

    if geometry.is_empty:
        return ()

    if isinstance(geometry, Polygon):
        return (geometry,)

    if isinstance(geometry, MultiPolygon):
        return tuple(geometry.geoms)

    raise ValueError(
        "Invalid polygon geometry type"
    )


def _readonly_array(values):

    result = np.array(
        values,
        dtype=np.float64,
        copy=True,
        order="C",
    )

    if not np.isfinite(result).all():

        raise ValueError(
            "Non-finite prepared geometry array"
        )

    result.setflags(write=False)

    return result


def _prepare_segments(geometry):

    starts = []
    ends = []

    for polygon in _polygon_components(
        geometry
    ):

        rings = (
            polygon.exterior,
            *polygon.interiors,
        )

        for ring in rings:

            coordinates = np.asarray(
                ring.coords,
                dtype=np.float64,
            )[:, :2]

            starts.append(
                coordinates[:-1]
            )

            ends.append(
                coordinates[1:]
            )

    if not starts:

        raise ValueError(
            "No boundary segments"
        )

    starts = np.concatenate(
        starts,
        axis=0,
    )

    ends = np.concatenate(
        ends,
        axis=0,
    )

    vectors = ends - starts

    squared_lengths = np.einsum(
        "ij,ij->i",
        vectors,
        vectors,
    )

    if not (
        np.isfinite(starts).all()
        and np.isfinite(vectors).all()
        and np.isfinite(squared_lengths).all()
    ):

        raise ValueError(
            "Non-finite boundary segments"
        )

    valid = squared_lengths > 0.0

    if not np.any(valid):

        raise ValueError(
            "No non-degenerate segments"
        )

    return (
        _readonly_array(starts[valid]),
        _readonly_array(vectors[valid]),
        _readonly_array(squared_lengths[valid]),
    )


def prepare_landmark_geometry(
    landmark,
) -> PreparedLandmarkGeometry:

    start = perf_counter()

    geometry = landmark.geometry

    if not isinstance(
        geometry,
        (Polygon, MultiPolygon),
    ):

        raise ValueError(
            "Invalid landmark geometry type"
        )

    if (
        geometry.is_empty
        or not geometry.is_valid
    ):

        raise ValueError(
            "Invalid landmark geometry"
        )

    area = float(geometry.area)

    if (
        not math.isfinite(area)
        or area <= 0.0
    ):

        raise ValueError(
            "Invalid landmark area"
        )

    bounds = tuple(
        float(value)
        for value in geometry.bounds
    )

    if not np.isfinite(bounds).all():

        raise ValueError(
            "Invalid landmark bounds"
        )

    xmin, ymin, xmax, ymax = bounds

    width = xmax - xmin
    height = ymax - ymin

    if (
        not math.isfinite(width)
        or not math.isfinite(height)
        or width <= 0.0
        or height <= 0.0
    ):

        raise ValueError(
            "Invalid landmark dimensions"
        )

    equivalent_diameter = (
        2.0 * math.sqrt(area / math.pi)
    )

    fill_ratio = area / (width * height)

    if not (
        0.0 < fill_ratio <= 1.0 + 1e-9
    ):

        raise ValueError(
            "Invalid landmark fill ratio"
        )

    fill_ratio = min(
        1.0,
        fill_ratio,
    )

    boundary = geometry.boundary

    # Preserve all openings.
    openings = extract_openings(
        geometry
    )

    opening_components = (
        _polygon_components(openings)
    )

    opening_boundaries = tuple(
        component.boundary
        for component in opening_components
    )

    opening_areas = _readonly_array([
        component.area
        for component in opening_components
    ])

    if np.any(opening_areas <= 0.0):

        raise ValueError(
            "Invalid opening area"
        )

    # Use the same geometric operation
    # as the original relationship calculation.
    filled_geometry = geometry.union(
        openings
    )

    if (
        filled_geometry.is_empty
        or not filled_geometry.is_valid
    ):

        raise ValueError(
            "Invalid filled geometry"
        )

    (
        segment_starts,
        segment_vectors,
        segment_squared_lengths,
    ) = _prepare_segments(
        geometry
    )

    opening_tree = STRtree(
        opening_components
    )

    return PreparedLandmarkGeometry(
        geometry=geometry,
        boundary=boundary,

        area=area,
        bounds=bounds,

        width=width,
        height=height,
        equivalent_diameter=equivalent_diameter,
        fill_ratio=fill_ratio,

        openings=openings,
        opening_components=opening_components,
        opening_boundaries=opening_boundaries,
        opening_areas=opening_areas,

        filled_geometry=filled_geometry,

        segment_starts=segment_starts,
        segment_vectors=segment_vectors,
        segment_squared_lengths=(
            segment_squared_lengths
        ),

        opening_tree=opening_tree,

        elapsed_ms=(
            perf_counter() - start
        ) * 1000.0,
    )
