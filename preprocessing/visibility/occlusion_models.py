
"""Synthetic occlusion models for celestial disk sampling experiments."""

from __future__ import annotations

from abc import ABC, abstractmethod
from enum import Enum

import numpy as np
from numpy.typing import NDArray

from .sampling_candidates import (
    SamplingResult,
    validate_disk_coordinates,
    validate_weights,
)


FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]


class OcclusionType(str, Enum):
    """Supported synthetic occlusion model types."""

    FULL_CLEAR = "full_clear"
    FULL_BLOCKED = "full_blocked"
    STRAIGHT_EDGE = "straight_edge"
    BUILDING_CORNER = "building_corner"
    NARROW_GAP = "narrow_gap"
    CIRCULAR_OBSTACLE = "circular_obstacle"
    MULTIPLE_BUILDINGS = "multiple_buildings"
    THIN_OBSTACLE = "thin_obstacle"
    EDGE_OCCLUSION = "edge_occlusion"
    IRREGULAR_OCCLUSION = "irregular_occlusion"


def validate_occlusion_mask(
    mask: object,
    expected_count: int,
) -> BoolArray:
    """Validate a one-dimensional boolean occlusion mask."""

    if np.ma.isMaskedArray(mask):
        raise ValueError("Occlusion mask must not be a masked array.")

    if isinstance(mask, (list, tuple)):
        if not all(
            isinstance(value, (bool, np.bool_))
            for value in mask
        ):
            raise ValueError("Occlusion mask must contain boolean values.")

    array = np.asarray(mask)

    if array.ndim != 1:
        raise ValueError("Occlusion mask must be one-dimensional.")

    if array.shape[0] != expected_count:
        raise ValueError(
            "Occlusion mask length must match the sample count."
        )

    if array.dtype != np.dtype(np.bool_):
        raise ValueError("Occlusion mask must have boolean dtype.")

    return array


class OcclusionModel(ABC):
    """Base interface for synthetic occlusion models.

    Coordinates are expressed in the normalized source unit disk.

    True represents a blocked sample.
    False represents an unblocked sample.
    """

    __slots__ = ()

    @property
    @abstractmethod
    def model_type(self) -> OcclusionType:
        """Return the occlusion model type."""
        raise NotImplementedError

    @abstractmethod
    def _blocked_mask(
        self,
        coordinates: FloatArray,
    ) -> BoolArray:
        """Evaluate validated disk coordinates."""
        raise NotImplementedError

    def blocked_mask(
        self,
        coordinates: object,
    ) -> BoolArray:
        """Return the validated occlusion mask."""

        points = validate_disk_coordinates(coordinates)

        mask = self._blocked_mask(points)

        return validate_occlusion_mask(
            mask,
            expected_count=points.shape[0],
        )

    def visible_mask(
        self,
        coordinates: object,
    ) -> BoolArray:
        """Return the complement of the occlusion mask."""

        return np.logical_not(
            self.blocked_mask(coordinates)
        )


def estimate_visible_fraction(
    blocked_mask: object,
    weights: object,
) -> float:
    """Estimate visible fraction from a mask and sample weights."""

    if np.ma.isMaskedArray(blocked_mask):
        raise ValueError("Occlusion mask must not be a masked array.")

    mask_array = np.asarray(blocked_mask)

    if mask_array.ndim != 1:
        raise ValueError("Occlusion mask must be one-dimensional.")

    count = mask_array.shape[0]

    if count == 0:
        raise ValueError("Occlusion mask must not be empty.")

    mask = validate_occlusion_mask(
        blocked_mask,
        expected_count=count,
    )

    validated_weights = validate_weights(
        weights,
        count,
    )

    if np.all(mask):
        return 0.0

    if not np.any(mask):
        return 1.0

    fraction = float(
        np.sum(
            validated_weights[~mask],
            dtype=np.float64,
        )
    )

    return float(np.clip(fraction, 0.0, 1.0))


def estimate_blocked_fraction(
    blocked_mask: object,
    weights: object,
) -> float:
    """Estimate blocked fraction from a mask and sample weights."""

    return 1.0 - estimate_visible_fraction(
        blocked_mask,
        weights,
    )


def evaluate_sampling(
    model: OcclusionModel,
    sampling: SamplingResult,
) -> float:
    """Evaluate a sampling result against an occlusion model."""

    if not isinstance(model, OcclusionModel):
        raise TypeError("model must be an OcclusionModel.")

    if not isinstance(sampling, SamplingResult):
        raise TypeError("sampling must be a SamplingResult.")

    mask = model.blocked_mask(sampling.coordinates)

    return estimate_visible_fraction(
        mask,
        sampling.weights,
    )


class FullClearModel(OcclusionModel):
    """Synthetic model with no occlusion."""

    __slots__ = ()

    @property
    def model_type(self) -> OcclusionType:
        return OcclusionType.FULL_CLEAR

    def _blocked_mask(
        self,
        coordinates: FloatArray,
    ) -> BoolArray:

        return np.zeros(
            coordinates.shape[0],
            dtype=np.bool_,
        )


class FullBlockedModel(OcclusionModel):
    """Synthetic model with complete occlusion."""

    __slots__ = ()

    @property
    def model_type(self) -> OcclusionType:
        return OcclusionType.FULL_BLOCKED

    def _blocked_mask(
        self,
        coordinates: FloatArray,
    ) -> BoolArray:

        return np.ones(
            coordinates.shape[0],
            dtype=np.bool_,
        )

from dataclasses import dataclass
from numbers import Real


def _validate_real(value: object, name: str) -> float:
    """Validate a finite real-valued model parameter."""

    if isinstance(value, (bool, np.bool_)):
        raise ValueError(f"{name} must not be a boolean.")

    if not isinstance(value, Real):
        raise ValueError(f"{name} must be a real number.")

    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(
            f"{name} must be representable as a float."
        ) from exc

    if not np.isfinite(result):
        raise ValueError(f"{name} must be finite.")

    return result


def _validate_range(
    value: object,
    name: str,
    minimum: float,
    maximum: float,
) -> float:
    """Validate a real number within an inclusive range."""

    result = _validate_real(value, name)

    if not minimum <= result <= maximum:
        raise ValueError(
            f"{name} must be between "
            f"{minimum} and {maximum}."
        )

    return result


def _normalize_angle(angle_deg: object) -> float:
    """Normalize a finite angle to [0, 360)."""

    angle = _validate_real(angle_deg, "angle_deg")

    normalized = angle % 360.0

    if normalized >= 360.0:
        return 0.0

    return normalized


def _normal_components(
    angle_deg: float,
) -> tuple[float, float]:
    """Return the unit normal components."""

    cardinal_normals = {
        0.0: (1.0, 0.0),
        90.0: (0.0, 1.0),
        180.0: (-1.0, 0.0),
        270.0: (0.0, -1.0),
    }

    if angle_deg in cardinal_normals:
        return cardinal_normals[angle_deg]

    radians = np.deg2rad(angle_deg)

    return (
        float(np.cos(radians)),
        float(np.sin(radians)),
    )


def _project_coordinates(
    coordinates: FloatArray,
    angle_deg: float,
) -> FloatArray:
    """Project disk coordinates onto a unit normal."""

    normal_x, normal_y = _normal_components(angle_deg)

    return (
        coordinates[:, 0] * normal_x
        + coordinates[:, 1] * normal_y
    )

@dataclass(frozen=True, slots=True)
class StraightEdgeModel(OcclusionModel):
    """Occlusion defined by a single closed half-plane."""

    angle_deg: float = 0.0
    offset: float = 0.0

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "angle_deg",
            _normalize_angle(self.angle_deg),
        )

        object.__setattr__(
            self,
            "offset",
            _validate_range(
                self.offset, "offset", -1.0, 1.0
            ),
        )

    @property
    def model_type(self) -> OcclusionType:
        return OcclusionType.STRAIGHT_EDGE

    def _blocked_mask(
        self,
        coordinates: FloatArray,
    ) -> BoolArray:

        projection = _project_coordinates(
            coordinates,
            self.angle_deg,
        )

        return projection >= self.offset


@dataclass(frozen=True, slots=True)
class BuildingCornerModel(OcclusionModel):
    """Occlusion defined by two intersecting half-planes."""

    angle1_deg: float = 0.0
    offset1: float = 0.0
    angle2_deg: float = 90.0
    offset2: float = 0.0

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "angle1_deg",
            _normalize_angle(self.angle1_deg),
        )

        object.__setattr__(
            self,
            "angle2_deg",
            _normalize_angle(self.angle2_deg),
        )

        object.__setattr__(
            self,
            "offset1",
            _validate_range(
                self.offset1, "offset1", -1.0, 1.0
            ),
        )

        object.__setattr__(
            self,
            "offset2",
            _validate_range(
                self.offset2, "offset2", -1.0, 1.0
            ),
        )

    @property
    def model_type(self) -> OcclusionType:
        return OcclusionType.BUILDING_CORNER

    def _blocked_mask(
        self,
        coordinates: FloatArray,
    ) -> BoolArray:

        projection1 = _project_coordinates(
            coordinates,
            self.angle1_deg,
        )

        projection2 = _project_coordinates(
            coordinates,
            self.angle2_deg,
        )

        return (
            (projection1 >= self.offset1)
            & (projection2 >= self.offset2)
        )


@dataclass(frozen=True, slots=True)
class NarrowGapModel(OcclusionModel):
    """Occlusion outside an open parallel-sided gap."""

    angle_deg: float = 0.0
    center: float = 0.0
    width: float = 0.2

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "angle_deg",
            _normalize_angle(self.angle_deg),
        )

        object.__setattr__(
            self,
            "center",
            _validate_range(
                self.center, "center", -2.0, 2.0
            ),
        )

        object.__setattr__(
            self,
            "width",
            _validate_range(
                self.width, "width", 0.0, 4.0
            ),
        )

    @property
    def model_type(self) -> OcclusionType:
        return OcclusionType.NARROW_GAP

    def _blocked_mask(
        self,
        coordinates: FloatArray,
    ) -> BoolArray:

        projection = _project_coordinates(
            coordinates,
            self.angle_deg,
        )

        return (
            np.abs(projection - self.center)
            >= self.width / 2.0
        )


@dataclass(frozen=True, slots=True)
class CircularObstacleModel(OcclusionModel):
    """Occlusion inside a closed circular obstacle."""

    center_x: float = 0.0
    center_y: float = 0.0
    radius: float = 0.2

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "center_x",
            _validate_range(
                self.center_x, "center_x", -4.0, 4.0
            ),
        )

        object.__setattr__(
            self,
            "center_y",
            _validate_range(
                self.center_y, "center_y", -4.0, 4.0
            ),
        )

        object.__setattr__(
            self,
            "radius",
            _validate_range(
                self.radius, "radius", 0.0, 4.0
            ),
        )

    @property
    def model_type(self) -> OcclusionType:
        return OcclusionType.CIRCULAR_OBSTACLE

    def _blocked_mask(
        self,
        coordinates: FloatArray,
    ) -> BoolArray:

        distance = np.hypot(
            coordinates[:, 0] - self.center_x,
            coordinates[:, 1] - self.center_y,
        )

        return distance <= self.radius


@dataclass(frozen=True, slots=True)
class ThinObstacleModel(OcclusionModel):
    """Occlusion inside a closed parallel-sided strip."""

    angle_deg: float = 0.0
    center: float = 0.0
    width: float = 0.1

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "angle_deg",
            _normalize_angle(self.angle_deg),
        )

        object.__setattr__(
            self,
            "center",
            _validate_range(
                self.center, "center", -2.0, 2.0
            ),
        )

        object.__setattr__(
            self,
            "width",
            _validate_range(
                self.width, "width", 0.0, 4.0
            ),
        )

    @property
    def model_type(self) -> OcclusionType:
        return OcclusionType.THIN_OBSTACLE

    def _blocked_mask(
        self,
        coordinates: FloatArray,
    ) -> BoolArray:

        projection = _project_coordinates(
            coordinates,
            self.angle_deg,
        )

        return (
            np.abs(projection - self.center)
            <= self.width / 2.0
        )


@dataclass(frozen=True, slots=True)
class EdgeOcclusionModel(OcclusionModel):
    """Occlusion near the outer edge of the unit disk."""

    angle_deg: float = 0.0
    offset: float = 0.9

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "angle_deg",
            _normalize_angle(self.angle_deg),
        )

        object.__setattr__(
            self,
            "offset",
            _validate_range(
                self.offset, "offset", 0.0, 1.0
            ),
        )

    @property
    def model_type(self) -> OcclusionType:
        return OcclusionType.EDGE_OCCLUSION

    def _blocked_mask(
        self,
        coordinates: FloatArray,
    ) -> BoolArray:

        projection = _project_coordinates(
            coordinates,
            self.angle_deg,
        )

        return projection >= self.offset

from dataclasses import field

import shapely
from shapely.geometry import Polygon
from shapely.validation import explain_validity


MAX_COMPOSITE_MODELS = 128
MAX_POLYGON_VERTICES = 1024
MAX_POLYGON_COORDINATE = 4.0


@dataclass(frozen=True, slots=True)
class MultipleBuildingsModel(OcclusionModel):
    """Union of multiple synthetic occlusion regions."""

    models: tuple[OcclusionModel, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.models, (list, tuple)):
            raise ValueError(
                "models must be a list or tuple."
            )

        models = tuple(self.models)

        if not 1 <= len(models) <= MAX_COMPOSITE_MODELS:
            raise ValueError(
                f"Expected between 1 and "
                f"{MAX_COMPOSITE_MODELS} models."
            )

        for model in models:
            if not isinstance(model, OcclusionModel):
                raise ValueError(
                    "Every child must be an OcclusionModel."
                )

            if isinstance(model, MultipleBuildingsModel):
                raise ValueError(
                    "Nested composite models are not supported."
                )

        object.__setattr__(self, "models", models)

    @property
    def model_type(self) -> OcclusionType:
        return OcclusionType.MULTIPLE_BUILDINGS

    def _blocked_mask(
        self,
        coordinates: FloatArray,
    ) -> BoolArray:

        count = coordinates.shape[0]

        blocked = np.zeros(
            count,
            dtype=np.bool_,
        )

        for model in self.models:
            # Coordinates have already been validated
            # by the outer model.
            child_mask = model._blocked_mask(coordinates)

            child_mask = validate_occlusion_mask(
                child_mask,
                expected_count=count,
            )

            np.logical_or(
                blocked,
                child_mask,
                out=blocked,
            )

            # No further evaluation is necessary when
            # every sample is already blocked.
            if np.all(blocked):
                break

        return blocked


def _validate_polygon_vertices(
    vertices: object,
) -> tuple[tuple[float, float], ...]:
    """Validate and normalize polygon vertices."""

    if np.ma.isMaskedArray(vertices):
        raise ValueError(
            "Polygon vertices must not be masked."
        )

    if not isinstance(
        vertices,
        (list, tuple, np.ndarray),
    ):
        raise ValueError(
            "vertices must be a list, tuple, or ndarray."
        )

    if isinstance(vertices, np.ndarray):
        if vertices.ndim != 2 or vertices.shape[1] != 2:
            raise ValueError(
                "Polygon vertices must have shape (N, 2)."
            )

    if not 3 <= len(vertices) <= MAX_POLYGON_VERTICES + 1:
        raise ValueError(
            "Invalid polygon vertex count."
        )

    normalized = []

    for index, vertex in enumerate(vertices):
        if np.ma.isMaskedArray(vertex):
            raise ValueError(
                "Polygon vertices must not be masked."
            )

        if not isinstance(
            vertex,
            (list, tuple, np.ndarray),
        ):
            raise ValueError(
                f"Vertex {index} must contain two coordinates."
            )

        if isinstance(vertex, np.ndarray):
            if vertex.ndim != 1:
                raise ValueError(
                    f"Vertex {index} must be one-dimensional."
                )

        if len(vertex) != 2:
            raise ValueError(
                f"Vertex {index} must contain two coordinates."
            )

        x = _validate_range(
            vertex[0],
            f"vertices[{index}].x",
            -MAX_POLYGON_COORDINATE,
            MAX_POLYGON_COORDINATE,
        )

        y = _validate_range(
            vertex[1],
            f"vertices[{index}].y",
            -MAX_POLYGON_COORDINATE,
            MAX_POLYGON_COORDINATE,
        )

        normalized.append((x, y))

    # Accept explicitly closed rings and normalize
    # them to an open vertex sequence.
    if normalized[0] == normalized[-1]:
        normalized.pop()

    if not 3 <= len(normalized) <= MAX_POLYGON_VERTICES:
        raise ValueError(
            "Invalid normalized polygon vertex count."
        )

    if len(set(normalized)) != len(normalized):
        raise ValueError(
            "Duplicate polygon vertices are not allowed."
        )

    return tuple(normalized)


@dataclass(frozen=True, slots=True)
class IrregularOcclusionModel(OcclusionModel):
    """Occlusion defined by a valid simple polygon."""

    vertices: tuple[tuple[float, float], ...]

    _polygon: Polygon = field(
        init=False,
        repr=False,
        compare=False,
    )

    def __post_init__(self) -> None:
        vertices = _validate_polygon_vertices(
            self.vertices
        )

        polygon = Polygon(vertices)

        if polygon.is_empty:
            raise ValueError(
                "Polygon must not be empty."
            )

        if not polygon.is_valid:
            raise ValueError(
                "Invalid polygon: "
                + explain_validity(polygon)
            )

        if not np.isfinite(polygon.area):
            raise ValueError(
                "Polygon area must be finite."
            )

        if polygon.area <= 0.0:
            raise ValueError(
                "Polygon must have positive area."
            )

        # Build the prepared geometry once, before
        # repeated point-in-polygon evaluations.
        shapely.prepare(polygon)

        object.__setattr__(
            self,
            "vertices",
            vertices,
        )

        object.__setattr__(
            self,
            "_polygon",
            polygon,
        )

    @property
    def model_type(self) -> OcclusionType:
        return OcclusionType.IRREGULAR_OCCLUSION

    @property
    def polygon_area(self) -> float:
        """Return the polygon area before disk clipping."""

        return float(self._polygon.area)

    def _blocked_mask(
        self,
        coordinates: FloatArray,
    ) -> BoolArray:

        return shapely.intersects_xy(
            self._polygon,
            coordinates[:, 0],
            coordinates[:, 1],
        )
