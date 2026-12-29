"""Synthetic mesh helpers for framing verification tests."""

import numpy as np

from src.model.landmark import Landmark


def make_grid_landmark(
    *,
    landmark_id="test_grid_landmark",
    x_coordinates=None,
    z_coordinates=None,
    omitted_cells=(),
    depth=100.0,
):
    """Build a planar triangular mesh without filling omitted cells."""

    if x_coordinates is None:
        x_coordinates = (
            -10.0, -6.0, -2.0,
            2.0, 6.0, 10.0,
        )

    if z_coordinates is None:
        z_coordinates = (
            -10.0, -6.0, -2.0,
            2.0, 6.0, 10.0,
        )

    xs = np.asarray(
        x_coordinates,
        dtype=np.float64,
    )

    zs = np.asarray(
        z_coordinates,
        dtype=np.float64,
    )

    if xs.ndim != 1 or zs.ndim != 1:
        raise ValueError("Expected one-dimensional coordinates")

    if len(xs) < 2 or len(zs) < 2:
        raise ValueError("Insufficient grid coordinates")

    if not np.all(np.isfinite(xs)):
        raise ValueError("Invalid x coordinates")

    if not np.all(np.isfinite(zs)):
        raise ValueError("Invalid z coordinates")

    if not np.all(np.diff(xs) > 0):
        raise ValueError("x coordinates must increase")

    if not np.all(np.diff(zs) > 0):
        raise ValueError("z coordinates must increase")

    if not np.isfinite(depth) or depth <= 0:
        raise ValueError("Invalid mesh depth")

    columns = len(xs) - 1
    rows = len(zs) - 1

    omitted = set(omitted_cells)

    valid_cells = {
        (row, column)
        for row in range(rows)
        for column in range(columns)
    }

    if not omitted.issubset(valid_cells):
        raise ValueError("Invalid omitted cell")

    vertices = []
    faces = []
    vertex_indices = {}

    def vertex_index(row, column):

        key = (row, column)

        if key not in vertex_indices:

            vertex_indices[key] = len(vertices)

            vertices.append((
                xs[column],
                depth,
                zs[row],
            ))

        return vertex_indices[key]

    for row in range(rows):

        for column in range(columns):

            if (row, column) in omitted:
                continue

            a = vertex_index(row, column)
            b = vertex_index(row, column + 1)
            c = vertex_index(row + 1, column + 1)
            d = vertex_index(row + 1, column)

            faces.append((a, b, c))
            faces.append((a, c, d))

    if not faces:
        raise ValueError("Empty synthetic mesh")

    vertices = np.asarray(
        vertices,
        dtype=np.float64,
    )

    faces = np.asarray(
        faces,
        dtype=np.int64,
    )

    minimum = vertices.min(axis=0)
    maximum = vertices.max(axis=0)

    for array in (
        vertices,
        faces,
        minimum,
        maximum,
    ):
        array.setflags(write=False)

    return Landmark(
        landmark_id=landmark_id,
        name=landmark_id,
        osm_element="way",
        osm_id=1,
        geometry_source="synthetic_geometry",
        match_status="synthetic",
        building_id=None,
        lod=None,
        iou=None,
        osm_coverage=None,
        plateau_coverage=None,
        vertices=vertices,
        faces=faces,
        bounds_min=minimum,
        bounds_max=maximum,
    )


def make_test_landmark(kind):

    if kind == "solid":

        return make_grid_landmark(
            landmark_id="test_solid",
        )

    if kind == "single_opening":

        return make_grid_landmark(
            landmark_id="test_single_opening",
            omitted_cells=((2, 2),),
        )

    if kind == "multiple_openings":

        return make_grid_landmark(
            landmark_id="test_multiple_openings",
            omitted_cells=(
                (1, 1),
                (3, 3),
            ),
        )

    if kind == "tiny_opening":

        coordinates = (
            -10.0,
            -2.0,
            -0.001,
            0.001,
            2.0,
            10.0,
        )

        return make_grid_landmark(
            landmark_id="test_tiny_opening",
            x_coordinates=coordinates,
            z_coordinates=coordinates,
            omitted_cells=((2, 2),),
        )

    if kind == "disconnected":

        return make_grid_landmark(
            landmark_id="test_disconnected",
            omitted_cells=tuple(
                (row, 2)
                for row in range(5)
            ),
        )

    if kind == "nested_island":

        return make_grid_landmark(
            landmark_id="test_nested_island",
            omitted_cells=tuple(
                (row, column)
                for row in range(1, 4)
                for column in range(1, 4)
                if (row, column) != (2, 2)
            ),
        )

    raise ValueError(
        f"Unknown synthetic landmark kind: {kind}"
    )
