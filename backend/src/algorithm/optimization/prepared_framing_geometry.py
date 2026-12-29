"""Reusable geometry for camera framing optimization."""

from dataclasses import dataclass
import math

import numpy as np
from numpy.typing import NDArray

from src.algorithm.composition.camera_projection import (
    CameraFrame,
    project_camera_coordinates,
)

from src.algorithm.composition.landmark_projection_bounds import (
    LandmarkProjectionBounds,
)

from src.algorithm.composition.triangle_clipping import (
    DEFAULT_NEAR_PLANE,
)

from src.utils.numeric_validation import (
    validate_real_scalar,
)


@dataclass(frozen=True, slots=True, eq=False)
class PreparedFramingGeometry:
    """Observer-relative coordinates of all referenced vertices."""

    origin: NDArray[np.float64]

    referenced_indices: NDArray[np.int64]

    referenced_vertices: NDArray[np.float64]

    relative_vertices: NDArray[np.float64]

    triangle_count: int

    @property
    def referenced_vertex_count(self) -> int:

        return len(self.referenced_indices)


def _readonly(array):

    result = np.array(
        array,
        copy=True,
        order="C",
    )

    result.setflags(write=False)

    return result


def prepare_framing_geometry(
    observer,
    vertices,
    faces,
) -> PreparedFramingGeometry:

    if np.ma.isMaskedArray(observer):

        raise ValueError(
            "Masked observer arrays are not supported"
        )

    origin = np.asarray(observer)

    if (
        origin.shape != (3,)
        or origin.dtype.kind not in "iuf"
    ):

        raise ValueError("Invalid observer")

    origin = origin.astype(
        np.float64,
        copy=True,
    )

    if not np.isfinite(origin).all():

        raise ValueError("Invalid observer")

    if (
        np.ma.isMaskedArray(vertices)
        or np.ma.isMaskedArray(faces)
    ):

        raise ValueError(
            "Masked mesh arrays are not supported"
        )

    vertices = np.asarray(vertices)
    faces = np.asarray(faces)

    if (
        vertices.ndim != 2
        or vertices.shape[1] != 3
        or len(vertices) == 0
        or vertices.dtype.kind not in "iuf"
    ):

        raise ValueError("Invalid mesh vertices")

    vertices = vertices.astype(
        np.float64,
        copy=False,
    )

    if not np.isfinite(vertices).all():

        raise ValueError("Non-finite mesh vertices")

    if (
        faces.ndim != 2
        or faces.shape[1] != 3
        or len(faces) == 0
        or faces.dtype.kind not in "iu"
    ):

        raise ValueError("Invalid mesh faces")

    if (
        np.any(faces < 0)
        or np.any(faces >= len(vertices))
    ):

        raise ValueError("Mesh face index out of range")

    referenced_indices = np.unique(
        faces.reshape(-1)
    ).astype(
        np.int64,
        copy=False,
    )

    referenced_vertices = vertices[
        referenced_indices
    ]

    relative_vertices = (
        referenced_vertices - origin
    )

    if not np.isfinite(relative_vertices).all():

        raise ValueError(
            "Non-finite relative vertices"
        )

    return PreparedFramingGeometry(
        origin=_readonly(origin),

        referenced_indices=_readonly(
            referenced_indices
        ),

        referenced_vertices=_readonly(
            referenced_vertices
        ),

        relative_vertices=_readonly(
            relative_vertices
        ),

        triangle_count=int(len(faces)),
    )


def calculate_prepared_landmark_projection_bounds(
    frame: CameraFrame,
    prepared: PreparedFramingGeometry,
    near_plane: float = DEFAULT_NEAR_PLANE,
) -> LandmarkProjectionBounds:

    if not isinstance(
        prepared,
        PreparedFramingGeometry,
    ):

        raise TypeError(
            "Expected PreparedFramingGeometry"
        )

    if not np.array_equal(
        frame.origin,
        prepared.origin,
    ):

        raise ValueError(
            "Camera origin does not match prepared geometry"
        )

    near_plane = validate_real_scalar(
        near_plane,
        "near_plane",
    )

    if near_plane <= 0.0:

        raise ValueError(
            "near_plane must be positive"
        )

    # Preserve the original matrix multiplication.
    basis = np.column_stack((
        frame.right,
        frame.up,
        frame.forward,
    ))

    camera_coordinates = (
        prepared.relative_vertices @ basis
    )

    if not np.isfinite(camera_coordinates).all():

        raise ValueError(
            "Non-finite camera coordinates"
        )

    minimum_depth = float(
        camera_coordinates[:, 2].min()
    )

    if minimum_depth <= near_plane:

        raise ValueError(
            "Complete landmark is outside "
            "the forward projection domain"
        )

    projected = project_camera_coordinates(
        camera_coordinates,
        near_plane=near_plane,
    )

    if not np.isfinite(projected).all():

        raise ValueError(
            "Non-finite landmark projection"
        )

    # Reduce the two strided columns separately. This avoids the slow
    # two-element reduction loop without dropping any projected vertices.
    x = projected[:, 0]
    y = projected[:, 1]
    min_x = float(x.min())
    min_y = float(y.min())
    max_x = float(x.max())
    max_y = float(y.max())

    # Different reduction orders may choose a different sign for tied zeros.
    if min_x == 0.0 or min_y == 0.0:
        min_x, min_y = map(float, projected.min(axis=0))
    if max_x == 0.0 or max_y == 0.0:
        max_x, max_y = map(float, projected.max(axis=0))

    width = max_x - min_x
    height = max_y - min_y

    if (
        not math.isfinite(width)
        or not math.isfinite(height)
        or width <= 0.0
        or height <= 0.0
    ):

        raise ValueError(
            "Degenerate landmark projection bounds"
        )

    return LandmarkProjectionBounds(
        min_x=min_x,
        min_y=min_y,
        max_x=max_x,
        max_y=max_y,

        minimum_forward_depth=minimum_depth,

        referenced_vertex_count=(
            prepared.referenced_vertex_count
        ),

        triangle_count=prepared.triangle_count,
    )
