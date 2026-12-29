"""Exact reconstruction checks for projected composition data.

These checks compare deterministic reconstruction results
within the same execution environment.

They do not establish physical visibility, source model
accuracy, or mathematical global optimality.
"""

from dataclasses import fields, is_dataclass

import numpy as np

from shapely.geometry.base import BaseGeometry
from shapely.strtree import STRtree

from src.algorithm.composition.landmark_silhouette import (
    build_landmark_silhouette,
)

from src.algorithm.composition.prepared_landmark_geometry import (
    prepare_landmark_geometry,
)


class ProjectionIntegrityError(RuntimeError):
    """Projected data differs from its reconstructed reference."""


def _require(condition, message):

    if not condition:

        raise ProjectionIntegrityError(message)


def _compare_spatial_index(
    actual,
    expected,
    path,
):
    """Compare indexed geometries and deterministic query results."""

    _compare_exact(
        actual.geometries,
        expected.geometries,
        f"{path}.geometries",
    )

    for index, geometry in enumerate(
        expected.geometries
    ):

        for predicate in (
            None,
            "intersects",
        ):

            actual_indices = np.sort(
                actual.query(
                    geometry,
                    predicate=predicate,
                )
            )

            expected_indices = np.sort(
                expected.query(
                    geometry,
                    predicate=predicate,
                )
            )

            _compare_exact(
                actual_indices,
                expected_indices,
                f"{path}.query[{index},{predicate}]",
            )


def _compare_exact(
    actual,
    expected,
    path,
):
    """Compare supported values without numerical tolerance."""

    _require(
        type(actual) is type(expected),
        f"{path}: type mismatch",
    )

    if isinstance(expected, BaseGeometry):

        _require(
            actual.equals_exact(
                expected,
                tolerance=0.0,
            ),
            f"{path}: geometry mismatch",
        )

        return

    if isinstance(expected, np.ndarray):

        _require(
            not np.ma.isMaskedArray(actual)
            and not np.ma.isMaskedArray(expected),
            f"{path}: masked array",
        )

        _require(
            actual.dtype == expected.dtype,
            f"{path}: array dtype mismatch",
        )

        _require(
            actual.shape == expected.shape,
            f"{path}: array shape mismatch",
        )

        _require(
            actual.flags.writeable
            == expected.flags.writeable,
            f"{path}: array writeability mismatch",
        )

        if expected.dtype.kind == "O":

            for index in np.ndindex(
                expected.shape
            ):

                _compare_exact(
                    actual[index],
                    expected[index],
                    f"{path}[{index}]",
                )

        else:

            _require(
                np.array_equal(
                    actual,
                    expected,
                ),
                f"{path}: array values mismatch",
            )

        return

    if isinstance(expected, STRtree):

        _compare_spatial_index(
            actual,
            expected,
            path,
        )

        return

    if isinstance(expected, (tuple, list)):

        _require(
            len(actual) == len(expected),
            f"{path}: sequence length mismatch",
        )

        for index, (left, right) in enumerate(
            zip(actual, expected)
        ):

            _compare_exact(
                left,
                right,
                f"{path}[{index}]",
            )

        return

    if expected is None:

        _require(
            actual is None,
            f"{path}: expected None",
        )

        return

    if isinstance(
        expected,
        (str, bool, int, float, np.generic),
    ):

        _require(
            bool(actual == expected),
            f"{path}: value mismatch",
        )

        return

    raise ProjectionIntegrityError(
        f"{path}: unsupported comparison type "
        f"{type(expected).__name__}"
    )


def _compare_dataclass(
    actual,
    expected,
    path,
):
    """Compare every dataclass field except execution time."""

    _require(
        type(actual) is type(expected),
        f"{path}: dataclass type mismatch",
    )

    _require(
        is_dataclass(actual)
        and is_dataclass(expected),
        f"{path}: expected dataclass instances",
    )

    for field in fields(expected):

        if field.name == "elapsed_ms":

            continue

        _compare_exact(
            getattr(actual, field.name),
            getattr(expected, field.name),
            f"{path}.{field.name}",
        )


def verify_landmark_projection_integrity(
    *,
    frame,
    landmark,
    silhouette,
    prepared_geometry,
):
    """Reconstruct the full mesh projection and prepared data."""

    _require(
        prepared_geometry.geometry
        is silhouette.geometry,
        "Prepared geometry does not belong to silhouette",
    )

    reconstructed_silhouette = (
        build_landmark_silhouette(
            frame,
            landmark.vertices,
            landmark.faces,
        )
    )

    _compare_dataclass(
        silhouette,
        reconstructed_silhouette,
        "LandmarkSilhouette",
    )

    reconstructed_prepared = (
        prepare_landmark_geometry(
            reconstructed_silhouette
        )
    )

    _require(
        reconstructed_prepared.geometry
        is reconstructed_silhouette.geometry,
        "Reconstructed prepared geometry identity mismatch",
    )

    _compare_dataclass(
        prepared_geometry,
        reconstructed_prepared,
        "PreparedLandmarkGeometry",
    )

    _require(
        prepared_geometry.opening_count
        == reconstructed_prepared.opening_count,
        "Prepared opening count mismatch",
    )

    _require(
        prepared_geometry.segment_count
        == reconstructed_prepared.segment_count,
        "Prepared segment count mismatch",
    )


def verify_celestial_projection_integrity(
    *,
    celestial_projection,
    reconstructed_celestial,
):
    """Compare all fields against a reconstructed celestial disk."""

    _compare_dataclass(
        celestial_projection,
        reconstructed_celestial,
        "CelestialProjection",
    )
