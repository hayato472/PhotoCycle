"""Regression tests for numerical framing verification."""

import math
from dataclasses import replace

import numpy as np
import pytest

from src.algorithm.composition.camera_framing import (
    calculate_framing,
)

from src.algorithm.composition.framing_verification import (
    ABSOLUTE_TOLERANCE,
    RELATIVE_TOLERANCE,
    FramingConsistencyError,
    verify_projection_containment,
)


LANDMARK_BOUNDS = (
    -0.1,
    -0.08,
    0.1,
    0.12,
)

CELESTIAL_BOUNDS = (
    0.11,
    0.13,
    0.12,
    0.14,
)


def bounds_points(bounds):

    min_x, min_y, max_x, max_y = bounds

    return np.array(
        [
            [min_x, min_y],
            [min_x, max_y],
            [max_x, min_y],
            [max_x, max_y],
        ],
        dtype=np.float64,
    )


def make_framing(
    aspect_ratio=4.0 / 3.0,
    margin_ratio=0.10,
):

    return calculate_framing(
        LANDMARK_BOUNDS,
        CELESTIAL_BOUNDS,
        aspect_ratio=aspect_ratio,
        margin_ratio=margin_ratio,
    )


def make_containment_arguments():

    return {
        "projected_points": bounds_points(
            LANDMARK_BOUNDS
        ),
        "projected_bounds": LANDMARK_BOUNDS,
        "analytical_bounds": LANDMARK_BOUNDS,
        "framing": make_framing(),
    }


def assert_verified(result):

    assert result.verified is True

    for field_name in (
        "analytical_bounds_max_excess",
        "minimum_extent_max_excess",
        "recommended_extent_max_excess",
        "minimum_fov_roundtrip_max_excess",
        "recommended_fov_roundtrip_max_excess",
    ):

        value = getattr(
            result,
            field_name,
        )

        assert math.isfinite(value)
        assert value >= 0.0


@pytest.mark.parametrize(
    "aspect_ratio",
    (
        1.0,
        4.0 / 3.0,
        3.0 / 4.0,
        16.0 / 9.0,
        9.0 / 16.0,
    ),
)
@pytest.mark.parametrize(
    "margin_ratio",
    (
        0.0,
        0.10,
        0.25,
    ),
)
@pytest.mark.parametrize(
    "bounds",
    (
        LANDMARK_BOUNDS,
        CELESTIAL_BOUNDS,
    ),
)
def test_valid_projection_containment(
    aspect_ratio,
    margin_ratio,
    bounds,
):

    framing = make_framing(
        aspect_ratio,
        margin_ratio,
    )

    result = verify_projection_containment(
        projected_points=bounds_points(
            bounds
        ),
        projected_bounds=bounds,
        analytical_bounds=bounds,
        framing=framing,
    )

    assert_verified(result)

    assert result.analytical_bounds == bounds
    assert result.projected_bounds == bounds

    assert (
        result.analytical_bounds_max_excess
        == 0.0
    )

    assert (
        result.minimum_extent_max_excess
        == 0.0
    )

    assert (
        result.recommended_extent_max_excess
        == 0.0
    )


def test_points_exactly_on_frame_boundary():

    framing = calculate_framing(
        (-0.2, -0.2, 0.2, 0.2),
        (-0.01, -0.01, 0.01, 0.01),
        aspect_ratio=1.0,
        margin_ratio=0.0,
    )

    bounds = (
        -0.2, -0.2, 0.2, 0.2
    )

    result = verify_projection_containment(
        projected_points=bounds_points(
            bounds
        ),
        projected_bounds=bounds,
        analytical_bounds=bounds,
        framing=framing,
    )

    assert_verified(result)

    assert (
        result.minimum_extent_max_excess
        == 0.0
    )

    assert (
        result.recommended_extent_max_excess
        == 0.0
    )


def test_nextafter_rounding_excess_is_recorded():

    framing = calculate_framing(
        (-0.25, -0.25, 0.25, 0.25),
        (-0.01, -0.01, 0.01, 0.01),
        aspect_ratio=1.0,
        margin_ratio=0.0,
    )

    bounds = (
        -0.25, -0.25, 0.25, 0.25
    )

    points = bounds_points(
        bounds
    )

    outside = np.nextafter(
        0.25,
        np.inf,
    )

    points[2, 0] = outside

    result = verify_projection_containment(
        projected_points=points,
        projected_bounds=bounds,
        analytical_bounds=bounds,
        framing=framing,
    )

    assert_verified(result)

    expected_excess = (
        outside - 0.25
    )

    assert expected_excess > 0.0

    assert (
        result.analytical_bounds_max_excess
        == expected_excess
    )

    assert (
        result.minimum_extent_max_excess
        == expected_excess
    )

    assert (
        result.recommended_extent_max_excess
        == expected_excess
    )


@pytest.mark.parametrize(
    "axis,sign",
    (
        (0, -1),
        (0, 1),
        (1, -1),
        (1, 1),
    ),
)
def test_point_outside_analytical_bounds(
    axis,
    sign,
):

    arguments = make_containment_arguments()

    points = arguments[
        "projected_points"
    ].copy()

    bounds = arguments[
        "analytical_bounds"
    ]

    boundary = (
        bounds[axis]
        if sign < 0
        else bounds[axis + 2]
    )

    points[0, axis] = (
        boundary + sign * 0.001
    )

    arguments[
        "projected_points"
    ] = points

    with pytest.raises(
        FramingConsistencyError
    ):

        verify_projection_containment(
            **arguments
        )


@pytest.mark.parametrize(
    "index,delta",
    (
        (0, -0.001),
        (1, -0.001),
        (2, 0.001),
        (3, 0.001),
    ),
)
def test_geometry_outside_analytical_bounds(
    index,
    delta,
):

    arguments = make_containment_arguments()

    bounds = list(
        arguments["projected_bounds"]
    )

    bounds[index] += delta

    arguments[
        "projected_bounds"
    ] = tuple(bounds)

    with pytest.raises(
        FramingConsistencyError
    ):

        verify_projection_containment(
            **arguments
        )


@pytest.mark.parametrize(
    "extent_type",
    (
        "minimum",
        "recommended",
    ),
)
@pytest.mark.parametrize(
    "axis",
    (
        "horizontal",
        "vertical",
    ),
)
def test_insufficient_frame_extent(
    extent_type,
    axis,
):

    arguments = make_containment_arguments()

    framing = arguments["framing"]

    field_name = (
        f"{extent_type}_{axis}_half_extent"
    )

    arguments["framing"] = replace(
        framing,
        **{field_name: 0.001},
    )

    with pytest.raises(
        FramingConsistencyError
    ):

        verify_projection_containment(
            **arguments
        )


@pytest.mark.parametrize(
    "field_name",
    (
        "minimum_horizontal_fov_deg",
        "minimum_vertical_fov_deg",
        "recommended_horizontal_fov_deg",
        "recommended_vertical_fov_deg",
    ),
)
def test_inconsistent_fov(
    field_name,
):

    arguments = make_containment_arguments()

    framing = arguments["framing"]

    original = getattr(
        framing,
        field_name,
    )

    arguments["framing"] = replace(
        framing,
        **{
            field_name: original + 1.0,
        },
    )

    with pytest.raises(
        FramingConsistencyError
    ):

        verify_projection_containment(
            **arguments
        )


@pytest.mark.parametrize(
    "points",
    (
        np.empty((0, 2)),
        np.zeros((3,)),
        np.zeros((3, 1)),
        np.zeros((3, 3)),
        np.array([[np.nan, 0.0]]),
        np.array([[np.inf, 0.0]]),
        np.array([[-np.inf, 0.0]]),
        np.array([[True, False]]),
        np.array([[1.0 + 2.0j, 0.0]]),
        np.array([["0.0", "0.0"]]),
        np.ma.array(
            [[0.0, 0.0]],
            mask=[[True, False]],
        ),
    ),
)
def test_invalid_projected_points(
    points,
):

    arguments = make_containment_arguments()

    arguments[
        "projected_points"
    ] = points

    with pytest.raises(
        (ValueError, FramingConsistencyError)
    ):

        verify_projection_containment(
            **arguments
        )


@pytest.mark.parametrize(
    "field_name",
    (
        "projected_bounds",
        "analytical_bounds",
    ),
)
@pytest.mark.parametrize(
    "bounds",
    (
        (0.0, 0.0, 1.0),
        (0.0, 0.0, 1.0, 1.0, 2.0),
        (1.0, 0.0, -1.0, 1.0),
        (0.0, 1.0, 1.0, -1.0),
        (np.nan, 0.0, 1.0, 1.0),
        (0.0, 0.0, np.inf, 1.0),
        (-np.inf, 0.0, 1.0, 1.0),
    ),
)
def test_invalid_bounds(
    field_name,
    bounds,
):

    arguments = make_containment_arguments()

    arguments[field_name] = bounds

    with pytest.raises(
        (ValueError, FramingConsistencyError)
    ):

        verify_projection_containment(
            **arguments
        )


def test_unverified_framing_is_rejected():

    arguments = make_containment_arguments()

    arguments["framing"] = replace(
        arguments["framing"],
        framing_verified=False,
    )

    with pytest.raises(
        FramingConsistencyError
    ):

        verify_projection_containment(
            **arguments
        )


def test_verification_tolerances_are_preserved():

    assert RELATIVE_TOLERANCE == 1e-12
    assert ABSOLUTE_TOLERANCE == 1e-14


def test_projection_containment_is_non_mutating():

    arguments = make_containment_arguments()

    points = arguments[
        "projected_points"
    ]

    snapshot = points.copy()

    original_dtype = points.dtype
    original_shape = points.shape
    original_writeability = (
        points.flags.writeable
    )

    first = verify_projection_containment(
        **arguments
    )

    second = verify_projection_containment(
        **arguments
    )

    assert first == second

    assert np.array_equal(
        points,
        snapshot,
    )

    assert points.dtype == original_dtype
    assert points.shape == original_shape

    assert (
        points.flags.writeable
        == original_writeability
    )


# ============================================================
# Integrated framing verification
# ============================================================

from dataclasses import replace as _integrated_replace
from types import SimpleNamespace as _IntegratedNamespace

import numpy as _integrated_np
import pytest as _integrated_pytest

from shapely.affinity import translate as _integrated_translate

from framing_test_helpers import make_test_landmark

from src.algorithm.optimization.framing_optimizer import (
    optimize_camera_framing,
)

from src.algorithm.composition.landmark_silhouette import (
    build_landmark_silhouette,
)

from src.algorithm.composition.prepared_landmark_geometry import (
    prepare_landmark_geometry,
)

from src.algorithm.composition.celestial_projection import (
    project_celestial_disk,
)

from src.algorithm.composition.framing_verification import (
    FramingConsistencyError,
    verify_framed_composition,
)

from src.algorithm.visibility.celestial_disk import CelestialDisk


_INTEGRATED_SHAPES = (
    ("solid", 50, 1, 0, 0),
    ("single_opening", 48, 1, 1, 1),
    ("multiple_openings", 46, 1, 2, 2),
    ("tiny_opening", 48, 1, 1, 1),
    ("disconnected", 40, 2, 0, 0),
    ("nested_island", 34, 2, 1, 1),
)

_INTEGRATED_SETTINGS = (
    (4.0 / 3.0, 0.10),
    (1.0, 0.0),
    (9.0 / 16.0, 0.10),
    (16.0 / 9.0, 0.25),
)


def _build_integrated_scene(
    kind,
    aspect_ratio=4.0 / 3.0,
    margin_ratio=0.10,
):

    observer = _integrated_np.zeros(
        3,
        dtype=_integrated_np.float64,
    )

    landmark = make_test_landmark(kind)

    original_vertices = landmark.vertices.copy()
    original_faces = landmark.faces.copy()

    disk = CelestialDisk(
        azimuth_deg=8.0,
        altitude_deg=7.0,
        angular_diameter_deg=0.55,
    )

    optimization = optimize_camera_framing(
        observer,
        landmark.vertices,
        landmark.faces,
        disk,
        aspect_ratio=aspect_ratio,
        margin_ratio=margin_ratio,
    )

    silhouette = build_landmark_silhouette(
        optimization.frame,
        landmark.vertices,
        landmark.faces,
    )

    prepared = prepare_landmark_geometry(
        silhouette
    )

    celestial = project_celestial_disk(
        optimization.frame,
        disk,
    )

    return _IntegratedNamespace(
        observer=observer,
        landmark=landmark,
        disk=disk,
        optimization=optimization,
        silhouette=silhouette,
        prepared_geometry=prepared,
        celestial_projection=celestial,
        original_vertices=original_vertices,
        original_faces=original_faces,
    )


def _verify_integrated_scene(scene, **changes):

    arguments = {
        "observer": scene.observer,
        "landmark": scene.landmark,
        "disk": scene.disk,
        "optimization": scene.optimization,
        "silhouette": scene.silhouette,
        "celestial_projection": scene.celestial_projection,
        "prepared_geometry": scene.prepared_geometry,
    }

    arguments.update(changes)

    return verify_framed_composition(
        **arguments
    )


def _assert_integrated_input_preserved(scene):

    _integrated_np.testing.assert_array_equal(
        scene.landmark.vertices,
        scene.original_vertices,
    )

    _integrated_np.testing.assert_array_equal(
        scene.landmark.faces,
        scene.original_faces,
    )

    _integrated_np.testing.assert_array_equal(
        scene.observer,
        _integrated_np.zeros(3),
    )


@_integrated_pytest.mark.parametrize(
    "kind,triangles,components,holes,openings",
    _INTEGRATED_SHAPES,
)
@_integrated_pytest.mark.parametrize(
    "aspect_ratio,margin_ratio",
    _INTEGRATED_SETTINGS,
    ids=("standard", "square", "portrait", "landscape"),
)
def test_integrated_framing_valid_scene(
    kind,
    triangles,
    components,
    holes,
    openings,
    aspect_ratio,
    margin_ratio,
):

    scene = _build_integrated_scene(
        kind,
        aspect_ratio,
        margin_ratio,
    )

    result = _verify_integrated_scene(scene)

    assert scene.optimization.framing_verified
    assert result.framing_verified
    assert result.observer_origin_matched

    assert result.landmark_containment.verified
    assert result.celestial_containment.verified

    assert not result.visibility_verified
    assert not result.global_optimum_verified
    assert not result.near_plane_clipped

    assert result.landmark_input_triangle_count == triangles
    assert result.landmark_clipped_triangle_count == triangles
    assert result.landmark_projected_triangle_count == triangles
    assert result.landmark_degenerate_triangle_count == 0

    assert result.landmark_component_count == components
    assert result.landmark_hole_count == holes
    assert result.landmark_opening_count == openings

    assert result.landmark_referenced_vertex_count == len(
        _integrated_np.unique(scene.landmark.faces)
    )

    assert result.celestial_boundary_count == 2048

    framing = scene.optimization.framing

    assert framing.aspect_ratio == aspect_ratio
    assert framing.margin_ratio == margin_ratio

    assert _integrated_np.isfinite(
        scene.optimization.initial_objective
    )

    assert _integrated_np.isfinite(
        scene.optimization.final_objective
    )

    assert (
        0.0
        < scene.optimization.final_objective
        <= scene.optimization.initial_objective
    )

    assert (
        scene.optimization.final_objective
        == framing.minimum_vertical_half_extent
    )

    assert result.relative_tolerance == 1e-12
    assert result.absolute_tolerance == 1e-14

    if kind == "tiny_opening":

        assert len(
            scene.prepared_geometry.opening_areas
        ) == 1

        assert (
            scene.prepared_geometry.opening_areas[0]
            > 0.0
        )

    _assert_integrated_input_preserved(scene)


@_integrated_pytest.fixture(
    scope="module",
    params=("solid", "multiple_openings"),
)
def integrated_baseline(request):

    scene = _build_integrated_scene(
        request.param
    )

    scene.verification = _verify_integrated_scene(
        scene
    )

    return scene


def _integrated_modified_array(array):

    modified = array.copy()

    modified.flat[0] += 0.001

    modified.setflags(write=False)

    return modified


def _integrated_invalid_arguments(scene, case):

    replace = _integrated_replace

    optimization = scene.optimization
    framing = optimization.framing
    silhouette = scene.silhouette
    celestial = scene.celestial_projection

    if case == "I01":

        return {
            "observer": scene.observer
            + _integrated_np.array([1.0, 0.0, 0.0])
        }

    if case == "I02":

        frame = replace(
            optimization.frame,
            right=_integrated_modified_array(
                optimization.frame.right
            ),
        )

        return {
            "optimization": replace(
                optimization,
                frame=frame,
            )
        }

    if case == "I03":

        return {
            "optimization": replace(
                optimization,
                framing_verified=False,
            )
        }

    if case == "I04":

        return {
            "optimization": replace(
                optimization,
                framing=replace(
                    framing,
                    framing_verified=False,
                ),
            )
        }

    if case == "I05":

        return {
            "optimization": replace(
                optimization,
                framing=replace(
                    framing,
                    recommended_horizontal_fov_deg=(
                        framing.recommended_horizontal_fov_deg
                        + 1.0
                    ),
                ),
            )
        }

    if case == "I06":

        return {
            "optimization": replace(
                optimization,
                final_objective=(
                    optimization.final_objective + 0.01
                ),
            )
        }

    if case == "I07":

        return {
            "optimization": replace(
                optimization,
                initial_objective=(
                    optimization.final_objective * 0.5
                ),
            )
        }

    if case == "I08":

        return {
            "silhouette": replace(
                silhouette,
                input_triangle_count=(
                    silhouette.input_triangle_count - 1
                ),
            )
        }

    if case == "I09":

        return {
            "silhouette": replace(
                silhouette,
                clipped_triangle_count=(
                    silhouette.clipped_triangle_count - 1
                ),
            )
        }

    if case == "I10":

        return {
            "silhouette": replace(
                silhouette,
                projected_triangle_count=(
                    silhouette.projected_triangle_count - 1
                ),
            )
        }

    if case == "I11":

        return {
            "silhouette": replace(
                silhouette,
                near_plane_clipped=True,
            )
        }

    if case == "I12":

        return {
            "silhouette": replace(
                silhouette,
                area=-1.0,
            )
        }

    if case == "I13":

        return {
            "silhouette": replace(
                silhouette,
                component_count=0,
            )
        }

    if case == "I14":

        return {
            "silhouette": replace(
                silhouette,
                hole_count=-1,
            )
        }

    if case == "I15":

        translated = _integrated_translate(
            silhouette.geometry,
            xoff=0.001,
        )

        other_silhouette = replace(
            silhouette,
            geometry=translated,
            bounds=translated.bounds,
            area=translated.area,
        )

        return {
            "prepared_geometry": (
                prepare_landmark_geometry(
                    other_silhouette
                )
            )
        }

    if case == "I16":

        return {
            "celestial_projection": replace(
                celestial,
                boundary_count=1024,
            )
        }

    if case == "I17":

        return {
            "celestial_projection": replace(
                celestial,
                center=_integrated_modified_array(
                    celestial.center
                ),
            )
        }

    if case == "I18":

        return {
            "celestial_projection": replace(
                celestial,
                boundary=_integrated_modified_array(
                    celestial.boundary
                ),
            )
        }

    if case == "I19":

        translated = _integrated_translate(
            celestial.geometry,
            xoff=0.001,
        )

        return {
            "celestial_projection": replace(
                celestial,
                geometry=translated,
                area=translated.area,
                bounds=translated.bounds,
            )
        }

    if case == "I20":

        return {
            "celestial_projection": replace(
                celestial,
                angular_diameter_deg=0.60,
            )
        }

    raise AssertionError(
        f"Unknown integrated rejection case: {case}"
    )


@_integrated_pytest.mark.parametrize(
    "case",
    tuple(
        f"I{index:02d}"
        for index in range(1, 21)
    ),
)
def test_integrated_framing_rejects_invalid_data(
    integrated_baseline,
    case,
):

    scene = integrated_baseline

    changes = _integrated_invalid_arguments(
        scene,
        case,
    )

    with _integrated_pytest.raises(
        FramingConsistencyError
    ):

        _verify_integrated_scene(
            scene,
            **changes,
        )

    assert (
        _verify_integrated_scene(scene)
        == scene.verification
    )

    _assert_integrated_input_preserved(scene)


def test_integrated_baseline_remains_valid(
    integrated_baseline,
):

    scene = integrated_baseline

    first = _verify_integrated_scene(scene)
    second = _verify_integrated_scene(scene)

    assert first == second
    assert first == scene.verification

    assert first.framing_verified
    assert not first.visibility_verified
    assert not first.global_optimum_verified

    _assert_integrated_input_preserved(scene)
