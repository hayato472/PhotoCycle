"""Regression tests for integrated framed composition evaluation."""

from dataclasses import fields, is_dataclass

import math

import numpy as np
import pytest

from shapely.geometry.base import BaseGeometry

from framing_test_helpers import (
    make_test_landmark,
)

from src.model.framed_composition import (
    FramedCompositionResult,
)

from src.algorithm.composition.framed_composition import (
    evaluate_framed_composition,
)

from src.algorithm.composition.composition_evaluator import (
    evaluate_landmark_composition,
)

from src.algorithm.composition.camera_projection import (
    create_camera_frame,
    unproject_directions,
)

from src.algorithm.composition.angular_geometry import (
    direction_to_angles,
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
    verify_framed_composition,
)

from src.algorithm.scoring.composition_score import (
    calculate_composition_score,
)

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)


SHAPES = (
    ("solid", 50, 1, 0, 0),
    ("single_opening", 48, 1, 1, 1),
    ("multiple_openings", 46, 1, 2, 2),
    ("tiny_opening", 48, 1, 1, 1),
    ("disconnected", 40, 2, 0, 0),
    ("nested_island", 34, 2, 1, 1),
)

PLACEMENTS = (
    ("center", 0.0, 0.0),
    ("top", 0.0, 0.13),
    ("bottom", 0.0, -0.13),
    ("left", -0.13, 0.0),
    ("right", 0.13, 0.0),
    ("upper_right", 0.14, 0.14),
    ("boundary", 0.10, 0.0),
    ("distant", 0.25, -0.20),
)

SETTINGS = (
    ("standard", 4.0 / 3.0, 0.10),
    ("square", 1.0, 0.0),
    ("portrait", 9.0 / 16.0, 0.10),
    ("landscape", 16.0 / 9.0, 0.25),
)

DIAMETERS = (
    0.50,
    0.55,
    0.57,
)


def assert_exact(actual, expected, path="result"):
    """Compare deterministic fields without numerical tolerance."""

    assert type(actual) is type(expected), path

    if isinstance(actual, np.ndarray):

        assert actual.dtype == expected.dtype, path
        assert actual.shape == expected.shape, path

        assert (
            actual.flags.writeable
            == expected.flags.writeable
        ), path

        np.testing.assert_array_equal(
            actual,
            expected,
            err_msg=path,
        )

    elif isinstance(actual, BaseGeometry):

        assert actual.equals_exact(
            expected,
            tolerance=0.0,
        ), path

    elif is_dataclass(actual):

        for field in fields(expected):

            if field.name == "elapsed_ms":
                continue

            assert_exact(
                getattr(actual, field.name),
                getattr(expected, field.name),
                f"{path}.{field.name}",
            )

    elif isinstance(actual, (tuple, list)):

        assert len(actual) == len(expected), path

        for index, (left, right) in enumerate(
            zip(actual, expected)
        ):

            assert_exact(
                left,
                right,
                f"{path}[{index}]",
            )

    else:

        assert actual == expected, path


def make_disk(observer, x, y, diameter):

    frame = create_camera_frame(
        observer,
        0.0,
        0.0,
    )

    direction = unproject_directions(
        frame,
        np.array(
            [[x, y]],
            dtype=np.float64,
        ),
    )[0]

    azimuth, altitude = direction_to_angles(
        direction
    )

    return CelestialDisk(
        azimuth_deg=azimuth,
        altitude_deg=altitude,
        angular_diameter_deg=diameter,
    )


def make_normal_cases():

    for shape in SHAPES:

        kind = shape[0]

        for name, x, y in PLACEMENTS:

            yield pytest.param(
                shape,
                x,
                y,
                0.55,
                4.0 / 3.0,
                0.10,
                id=f"{kind}-placement-{name}",
            )

        for name, aspect, margin in SETTINGS:

            yield pytest.param(
                shape,
                0.14,
                0.14,
                0.55,
                aspect,
                margin,
                id=f"{kind}-framing-{name}",
            )

        for diameter in DIAMETERS:

            yield pytest.param(
                shape,
                0.10,
                0.0,
                diameter,
                4.0 / 3.0,
                0.10,
                id=f"{kind}-diameter-{diameter:.2f}",
            )


def evaluate_and_compare(
    shape,
    x,
    y,
    diameter,
    aspect,
    margin,
):

    (
        kind,
        triangles,
        components,
        holes,
        openings,
    ) = shape

    observer = np.zeros(
        3,
        dtype=np.float64,
    )

    landmark = make_test_landmark(kind)

    disk = make_disk(
        observer,
        x,
        y,
        diameter,
    )

    original_observer = observer.copy()

    original_arrays = {
        name: getattr(landmark, name).copy()
        for name in (
            "vertices",
            "faces",
            "bounds_min",
            "bounds_max",
        )
    }

    reference_ranking = (
        evaluate_landmark_composition(
            observer=observer,
            landmark=landmark,
            disk=disk,
        )
    )

    result = evaluate_framed_composition(
        observer=observer,
        landmark=landmark,
        disk=disk,
        aspect_ratio=aspect,
        margin_ratio=margin,
    )

    assert isinstance(
        result,
        FramedCompositionResult,
    )

    ranking = result.ranking_evaluation
    framed = result.framed_evaluation

    optimization = result.framing_optimization
    frame = optimization.frame
    framing = optimization.framing

    verification = result.verification

    # The original ranking evaluation must remain identical.

    assert_exact(
        ranking,
        reference_ranking,
        "ranking_evaluation",
    )

    # Independently reconstruct the optimized projection.

    reference_silhouette = (
        build_landmark_silhouette(
            frame=frame,
            vertices=landmark.vertices,
            faces=landmark.faces,
        )
    )

    reference_celestial = project_celestial_disk(
        frame=frame,
        disk=disk,
        boundary_count=2048,
    )

    reference_prepared = prepare_landmark_geometry(
        reference_silhouette
    )

    # Reference scoring uses automatic preparation.

    reference_score = calculate_composition_score(
        reference_silhouette,
        reference_celestial,
    )

    assert_exact(
        framed.score,
        reference_score,
        "framed_score",
    )

    assert_exact(
        result.framed_silhouette,
        reference_silhouette,
        "framed_silhouette",
    )

    assert_exact(
        framed.celestial_projection,
        reference_celestial,
        "framed_projection",
    )

    reference_verification = (
        verify_framed_composition(
            observer=observer,
            landmark=landmark,
            disk=disk,
            optimization=optimization,
            silhouette=reference_silhouette,
            celestial_projection=reference_celestial,
            prepared_geometry=reference_prepared,
        )
    )

    assert_exact(
        verification,
        reference_verification,
        "verification",
    )

    # Scene identity and camera orientation.

    assert result.landmark_id == landmark.landmark_id
    assert ranking.landmark_id == landmark.landmark_id
    assert framed.landmark_id == landmark.landmark_id

    assert (
        framed.evaluation_grid_azimuth_deg
        == frame.grid_azimuth_deg
    )

    assert (
        framed.evaluation_altitude_deg
        == frame.altitude_deg
    )

    for evaluation in (ranking, framed):

        assert (
            evaluation.celestial_grid_azimuth_deg
            == disk.azimuth_deg
        )

        assert (
            evaluation.celestial_altitude_deg
            == disk.altitude_deg
        )

        assert (
            evaluation.celestial_angular_diameter_deg
            == diameter
        )

        assert (
            evaluation.celestial_projection.boundary_count
            == 2048
        )

        assert evaluation.approximate

        assert not evaluation.visibility_verified
        assert not evaluation.score.visibility_verified
        assert not evaluation.score.framing_verified
        assert not evaluation.score.aesthetic_calibrated

    # Verification flags.

    assert result.approximate
    assert result.framing_verified

    assert not result.visibility_verified
    assert not result.global_optimum_verified

    assert not ranking.framing_verified
    assert framed.framing_verified

    assert optimization.framing_verified
    assert framing.framing_verified

    assert not optimization.visibility_verified
    assert not optimization.global_optimum_verified

    assert verification.framing_verified
    assert verification.observer_origin_matched

    assert verification.landmark_containment.verified
    assert verification.celestial_containment.verified

    assert not verification.visibility_verified
    assert not verification.global_optimum_verified
    assert not verification.near_plane_clipped

    # Mesh topology and projection completeness.

    assert (
        verification.landmark_input_triangle_count
        == triangles
    )

    assert (
        verification.landmark_clipped_triangle_count
        == triangles
    )

    assert (
        verification.landmark_projected_triangle_count
        == triangles
    )

    assert (
        verification.landmark_degenerate_triangle_count
        == 0
    )

    assert (
        verification.landmark_component_count
        == components
    )

    assert verification.landmark_hole_count == holes

    assert (
        verification.landmark_opening_count
        == openings
    )

    assert (
        verification.landmark_referenced_vertex_count
        == len(np.unique(landmark.faces))
    )

    assert verification.celestial_boundary_count == 2048

    assert reference_prepared.opening_count == openings

    if kind == "tiny_opening":

        assert reference_prepared.opening_count == 1

        assert (
            reference_prepared.opening_areas[0]
            > 0.0
        )

    # Framing parameters and objective.

    assert framing.aspect_ratio == aspect
    assert framing.margin_ratio == margin

    assert math.isfinite(
        optimization.initial_objective
    )

    assert math.isfinite(
        optimization.final_objective
    )

    assert (
        0.0
        < optimization.final_objective
        <= optimization.initial_objective
    )

    assert (
        optimization.final_objective
        == framing.minimum_vertical_half_extent
    )

    # Score properties.

    assert 0.0 <= result.ranking_score <= 1.0
    assert 0.0 <= result.framed_score <= 1.0

    assert result.ranking_score == ranking.score.score
    assert result.framed_score == framed.score.score

    assert result.score_difference == (
        result.framed_score
        - result.ranking_score
    )

    assert result.composition_type_changed == (
        ranking.score.composition_type
        != framed.score.composition_type
    )

    # Preserve the original observer and mesh arrays.

    np.testing.assert_array_equal(
        observer,
        original_observer,
    )

    assert observer.flags.writeable

    for name, original in original_arrays.items():

        actual = getattr(landmark, name)

        np.testing.assert_array_equal(
            actual,
            original,
            err_msg=name,
        )

        assert not actual.flags.writeable

    assert math.isfinite(result.elapsed_ms)
    assert result.elapsed_ms >= 0.0

    return result


@pytest.mark.parametrize(
    "shape,x,y,diameter,aspect,margin",
    tuple(make_normal_cases()),
)
def test_framed_composition_matches_reference(
    shape,
    x,
    y,
    diameter,
    aspect,
    margin,
):

    evaluate_and_compare(
        shape,
        x,
        y,
        diameter,
        aspect,
        margin,
    )


# Representative conditions verified during
# the classification coverage investigation.

ADDITIONAL_CLASSIFICATIONS = (
    pytest.param(
        SHAPES[0],
        -(0.10 + 0.005),
        0.0,
        "left",
        id="left",
    ),
    pytest.param(
        SHAPES[1],
        0.016,
        0.0,
        "partial_opening",
        id="partial-opening",
    ),
    pytest.param(
        SHAPES[0],
        0.10 + 0.005,
        0.0,
        "right",
        id="right",
    ),
    pytest.param(
        SHAPES[0],
        0.0,
        0.10 + 0.005,
        "top",
        id="top",
    ),
)


@pytest.mark.parametrize(
    "shape,x,y,expected_type",
    ADDITIONAL_CLASSIFICATIONS,
)
def test_additional_composition_classification(
    shape,
    x,
    y,
    expected_type,
):

    result = evaluate_and_compare(
        shape,
        x,
        y,
        0.55,
        4.0 / 3.0,
        0.10,
    )

    assert (
        result.ranking_evaluation
        .score.composition_type.value
        == expected_type
    )

    assert (
        result.framed_evaluation
        .score.composition_type.value
        == expected_type
    )

    assert not result.composition_type_changed


def test_occulted_zero_is_valid_result():

    result = evaluate_and_compare(
        SHAPES[0],
        0.0,
        0.0,
        0.55,
        4.0 / 3.0,
        0.10,
    )

    assert result.ranking_score == 0.0
    assert result.framed_score == 0.0

    assert (
        result.ranking_evaluation
        .score.composition_type.value
        == "occulted"
    )

    assert (
        result.framed_evaluation
        .score.composition_type.value
        == "occulted"
    )

    assert result.framing_verified


# ============================================================
# Invalid inputs and internal failure propagation
# ============================================================

from dataclasses import replace
from unittest.mock import patch

from shapely.geometry import Polygon

import src.algorithm.composition.framed_composition as framed_module

from src.algorithm.composition.composition_evaluator import (
    CompositionUnavailableError,
)

from src.algorithm.composition.framing_verification import (
    FramingConsistencyError,
)

from src.algorithm.optimization.framing_optimizer import (
    FramingUnavailableError,
)


def make_abnormal_test_arguments(
    kind="solid",
):

    return {
        "observer": np.zeros(
            3,
            dtype=np.float64,
        ),
        "landmark": make_test_landmark(kind),
        "disk": CelestialDisk(
            azimuth_deg=8.0,
            altitude_deg=7.0,
            angular_diameter_deg=0.55,
        ),
    }


def snapshot_inputs(arguments):

    landmark = arguments["landmark"]

    return {
        "observer": arguments["observer"].copy(),
        "vertices": landmark.vertices.copy(),
        "faces": landmark.faces.copy(),
        "bounds_min": landmark.bounds_min.copy(),
        "bounds_max": landmark.bounds_max.copy(),
    }


def assert_inputs_preserved(arguments, snapshot):

    np.testing.assert_array_equal(
        arguments["observer"],
        snapshot["observer"],
    )

    assert arguments["observer"].flags.writeable

    landmark = arguments["landmark"]

    for name in (
        "vertices",
        "faces",
        "bounds_min",
        "bounds_max",
    ):

        actual = getattr(landmark, name)

        np.testing.assert_array_equal(
            actual,
            snapshot[name],
            err_msg=name,
        )

        assert not actual.flags.writeable


INVALID_INPUT_CASES = (
    pytest.param(
        {"disk": None},
        TypeError,
        "Expected CelestialDisk",
        id="A01-invalid-disk-type",
    ),
    pytest.param(
        {"observer": np.zeros((1, 3))},
        ValueError,
        "one-dimensional",
        id="A02-observer-dimension",
    ),
    pytest.param(
        {"observer": [np.nan, 0.0, 0.0]},
        ValueError,
        "must be finite",
        id="A03-observer-nan",
    ),
    pytest.param(
        {"observer": [np.inf, 0.0, 0.0]},
        ValueError,
        "must be finite",
        id="A04-observer-infinity",
    ),
    pytest.param(
        {"observer": np.empty(0)},
        ValueError,
        "must not be empty",
        id="A05-empty-observer",
    ),
    pytest.param(
        {"observer": ["0", "0", "0"]},
        ValueError,
        "must be a real number",
        id="A06-string-observer",
    ),
    pytest.param(
        {"observer": [False, False, False]},
        ValueError,
        "must be a real number",
        id="A07-boolean-observer",
    ),
    pytest.param(
        {"observer": [0j, 0j, 0j]},
        ValueError,
        "must be a real number",
        id="A08-complex-observer",
    ),
    pytest.param(
        {
            "observer": np.ma.array(
                [0.0, 0.0, 0.0],
                mask=[True, False, False],
            ),
        },
        ValueError,
        "must not be a masked array",
        id="A09-masked-observer",
    ),
)


@pytest.mark.parametrize(
    "changes,expected_exception,expected_message",
    INVALID_INPUT_CASES,
)
def test_invalid_framed_input(
    changes,
    expected_exception,
    expected_message,
):

    arguments = make_abnormal_test_arguments()

    snapshot = snapshot_inputs(arguments)

    with pytest.raises(expected_exception) as info:

        evaluate_framed_composition(
            **{
                **arguments,
                **changes,
            }
        )

    assert type(info.value) is expected_exception

    assert expected_message in str(info.value)

    assert_inputs_preserved(
        arguments,
        snapshot,
    )


UNAVAILABLE_CASES = (
    pytest.param(
        {
            "observer": np.array(
                [0.0, 100.0, 0.0],
                dtype=np.float64,
            ),
        },
        "observer_inside_landmark_horizontal_bounds",
        id="A10-observer-inside-landmark",
    ),
    pytest.param(
        {
            "disk": CelestialDisk(
                azimuth_deg=180.0,
                altitude_deg=0.0,
                angular_diameter_deg=0.55,
            ),
        },
        "celestial_disk_outside_projection_domain",
        id="A11-celestial-behind-camera",
    ),
)


@pytest.mark.parametrize(
    "changes,expected_reason",
    UNAVAILABLE_CASES,
)
def test_framed_composition_unavailable(
    changes,
    expected_reason,
):

    arguments = make_abnormal_test_arguments()

    snapshot = snapshot_inputs(arguments)

    with pytest.raises(
        CompositionUnavailableError
    ) as info:

        evaluate_framed_composition(
            **{
                **arguments,
                **changes,
            }
        )

    assert (
        type(info.value)
        is CompositionUnavailableError
    )

    assert info.value.reason == expected_reason

    assert_inputs_preserved(
        arguments,
        snapshot,
    )


INVALID_PARAMETER_CASES = (
    pytest.param(
        {"aspect_ratio": 0.0},
        "Invalid aspect ratio",
        id="B01-zero-aspect-ratio",
    ),
    pytest.param(
        {"aspect_ratio": -1.0},
        "Invalid aspect ratio",
        id="B02-negative-aspect-ratio",
    ),
    pytest.param(
        {"aspect_ratio": np.nan},
        "aspect_ratio must be finite",
        id="B03-nan-aspect-ratio",
    ),
    pytest.param(
        {"aspect_ratio": np.inf},
        "aspect_ratio must be finite",
        id="B04-infinite-aspect-ratio",
    ),
    pytest.param(
        {"margin_ratio": -0.1},
        "Invalid margin ratio",
        id="B05-negative-margin",
    ),
    pytest.param(
        {"margin_ratio": np.nan},
        "margin_ratio must be finite",
        id="B06-nan-margin",
    ),
    pytest.param(
        {"margin_ratio": np.inf},
        "margin_ratio must be finite",
        id="B07-infinite-margin",
    ),
    pytest.param(
        {"method": "unsupported"},
        "Unsupported optimization method",
        id="B08-unsupported-method",
    ),
    pytest.param(
        {"max_iterations": 0},
        "Invalid max_iterations",
        id="B09-zero-iterations",
    ),
    pytest.param(
        {"angle_tolerance": -1e-7},
        "Optimization tolerances must be positive",
        id="B10-negative-angle-tolerance",
    ),
    pytest.param(
        {"objective_tolerance": -1e-10},
        "Optimization tolerances must be positive",
        id="B11-negative-objective-tolerance",
    ),
)


@pytest.mark.parametrize(
    "changes,expected_message",
    INVALID_PARAMETER_CASES,
)
def test_invalid_framing_parameter(
    changes,
    expected_message,
):

    arguments = make_abnormal_test_arguments()

    snapshot = snapshot_inputs(arguments)

    with pytest.raises(ValueError) as info:

        evaluate_framed_composition(
            **arguments,
            **changes,
        )

    assert type(info.value) is ValueError

    assert expected_message in str(info.value)

    assert_inputs_preserved(
        arguments,
        snapshot,
    )


@pytest.fixture(scope="module")
def abnormal_baseline():

    arguments = make_abnormal_test_arguments(
        "multiple_openings",
    )

    snapshot = snapshot_inputs(arguments)

    result = evaluate_framed_composition(
        **arguments
    )

    assert result.framing_verified

    ranking_scene = (
        framed_module.prepare_composition_scene(
            observer=arguments["observer"],
            landmark=arguments["landmark"],
        )
    )

    return {
        "arguments": arguments,
        "snapshot": snapshot,
        "result": result,
        "ranking_scene": ranking_scene,
    }


def make_internal_failure(
    case,
    baseline,
):

    result = baseline["result"]

    optimization = result.framing_optimization

    silhouette = result.framed_silhouette

    verification = result.verification

    if case == "C01":

        scene = baseline["ranking_scene"]

        invalid = replace(
            scene,
            silhouette=replace(
                scene.silhouette,
                near_plane_clipped=True,
            ),
        )

        return (
            "prepare_composition_scene",
            {"return_value": invalid},
            CompositionUnavailableError,
            "ranking_landmark_near_plane_clipped",
            None,
        )

    if case == "C02":

        error = CompositionUnavailableError(
            "injected_ranking_failure"
        )

        return (
            "evaluate_prepared_composition",
            {"side_effect": error},
            CompositionUnavailableError,
            str(error),
            error,
        )

    if case == "C03":

        error = FramingUnavailableError(
            "injected_optimization_failure"
        )

        return (
            "optimize_camera_framing",
            {"side_effect": error},
            FramingUnavailableError,
            str(error),
            error,
        )

    if case == "C04":

        invalid = replace(
            optimization,
            framing_verified=False,
        )

        return (
            "optimize_camera_framing",
            {"return_value": invalid},
            FramingConsistencyError,
            "Optimizer returned unverified framing",
            None,
        )

    if case == "C05":

        invalid = replace(
            optimization,
            framing=replace(
                optimization.framing,
                framing_verified=False,
            ),
        )

        return (
            "optimize_camera_framing",
            {"return_value": invalid},
            FramingConsistencyError,
            "Optimizer returned unverified framing",
            None,
        )

    if case == "C06":

        invalid = replace(
            silhouette,
            geometry=Polygon(),
        )

        return (
            "build_landmark_silhouette",
            {"return_value": invalid},
            FramingConsistencyError,
            "Empty optimized landmark silhouette",
            None,
        )

    if case == "C07":

        invalid = replace(
            silhouette,
            near_plane_clipped=True,
        )

        return (
            "build_landmark_silhouette",
            {"return_value": invalid},
            FramingConsistencyError,
            "Optimized landmark was clipped",
            None,
        )

    if case == "C08":

        error = RuntimeError(
            "injected_preparation_failure"
        )

        return (
            "prepare_landmark_geometry",
            {"side_effect": error},
            RuntimeError,
            str(error),
            error,
        )

    if case == "C09":

        error = RuntimeError(
            "injected_framed_evaluation_failure"
        )

        return (
            "evaluate_prepared_composition",
            {
                "side_effect": [
                    result.ranking_evaluation,
                    error,
                ],
            },
            RuntimeError,
            str(error),
            error,
        )

    if case == "C10":

        error = FramingConsistencyError(
            "injected_verification_failure"
        )

        return (
            "verify_framed_composition",
            {"side_effect": error},
            FramingConsistencyError,
            str(error),
            error,
        )

    if case == "C11":

        invalid = replace(
            verification,
            framing_verified=False,
        )

    elif case == "C12":

        invalid = replace(
            verification,
            landmark_containment=replace(
                verification.landmark_containment,
                verified=False,
            ),
        )

    elif case == "C13":

        invalid = replace(
            verification,
            celestial_containment=replace(
                verification.celestial_containment,
                verified=False,
            ),
        )

    else:

        raise AssertionError(
            f"Unknown failure case: {case}"
        )

    return (
        "verify_framed_composition",
        {"return_value": invalid},
        FramingConsistencyError,
        "Optimized composition verification failed",
        None,
    )


INTERNAL_FAILURE_CASES = tuple(
    pytest.param(
        f"C{index:02d}",
        id=f"C{index:02d}",
    )
    for index in range(1, 14)
)


@pytest.mark.parametrize(
    "case",
    INTERNAL_FAILURE_CASES,
)
def test_internal_framing_failure(
    case,
    abnormal_baseline,
):

    baseline = abnormal_baseline

    arguments = baseline["arguments"]

    original = baseline["result"]

    (
        function_name,
        patch_options,
        expected_exception,
        expected_message,
        expected_instance,
    ) = make_internal_failure(
        case,
        baseline,
    )

    # Reuse a verified optimization only during
    # fault injection to avoid redundant searches.

    with patch.object(
        framed_module,
        "optimize_camera_framing",
        return_value=original.framing_optimization,
    ):

        with patch.object(
            framed_module,
            function_name,
            **patch_options,
        ) as injected:

            with pytest.raises(
                expected_exception
            ) as info:

                framed_module.evaluate_framed_composition(
                    **arguments
                )

            assert injected.called

            assert (
                type(info.value)
                is expected_exception
            )

            assert (
                expected_message
                in str(info.value)
            )

            if expected_instance is not None:

                assert (
                    info.value
                    is expected_instance
                )

            if case == "C01":

                assert (
                    info.value.reason
                    == expected_message
                )

            if case == "C09":

                assert injected.call_count == 2

            else:

                assert injected.call_count == 1

        # All injected failures have been removed.
        # Verify recovery using the same camera result.

        recovered = (
            framed_module.evaluate_framed_composition(
                **arguments
            )
        )

        assert recovered.framing_verified

        assert_exact(
            recovered,
            original,
            "recovered_result",
        )

    assert_inputs_preserved(
        arguments,
        baseline["snapshot"],
    )


# ============================================================
# Execution order, parameter forwarding and reproducibility
# ============================================================

from contextlib import ExitStack


EXPECTED_EXECUTION_ORDER = (
    "ranking_preparation",
    "ranking_evaluation",
    "optimization",
    "framed_silhouette",
    "framed_preparation",
    "framed_evaluation",
    "verification",
)


def execute_with_stage_tracking(
    baseline,
    failure_stage=None,
):

    arguments = baseline["arguments"]

    original = baseline["result"]

    calls = []

    injected_error = RuntimeError(
        f"injected_failure:{failure_stage}"
    )

    evaluation_count = 0

    functions = {
        name: getattr(framed_module, name)
        for name in (
            "prepare_composition_scene",
            "evaluate_prepared_composition",
            "optimize_camera_framing",
            "build_landmark_silhouette",
            "prepare_landmark_geometry",
            "verify_framed_composition",
        )
    }

    def invoke(
        stage,
        function,
        *args,
        **kwargs,
    ):

        calls.append(stage)

        if stage == failure_stage:

            raise injected_error

        return function(
            *args,
            **kwargs,
        )

    def make_wrapper(
        function_name,
        stage,
    ):

        def wrapped(*args, **kwargs):

            return invoke(
                stage,
                functions[function_name],
                *args,
                **kwargs,
            )

        return wrapped

    def evaluate(*args, **kwargs):

        nonlocal evaluation_count

        evaluation_count += 1

        stage = (
            "ranking_evaluation"
            if evaluation_count == 1
            else "framed_evaluation"
        )

        return invoke(
            stage,
            functions[
                "evaluate_prepared_composition"
            ],
            *args,
            **kwargs,
        )

    def optimize(*args, **kwargs):

        return invoke(
            "optimization",
            lambda *a, **k: (
                original.framing_optimization
            ),
            *args,
            **kwargs,
        )

    with ExitStack() as stack:

        for name, stage in (
            (
                "prepare_composition_scene",
                "ranking_preparation",
            ),
            (
                "build_landmark_silhouette",
                "framed_silhouette",
            ),
            (
                "prepare_landmark_geometry",
                "framed_preparation",
            ),
            (
                "verify_framed_composition",
                "verification",
            ),
        ):

            stack.enter_context(
                patch.object(
                    framed_module,
                    name,
                    side_effect=make_wrapper(
                        name,
                        stage,
                    ),
                )
            )

        stack.enter_context(
            patch.object(
                framed_module,
                "evaluate_prepared_composition",
                side_effect=evaluate,
            )
        )

        stack.enter_context(
            patch.object(
                framed_module,
                "optimize_camera_framing",
                side_effect=optimize,
            )
        )

        if failure_stage is None:

            result = (
                framed_module.evaluate_framed_composition(
                    **arguments
                )
            )

            assert result.framing_verified

            assert_exact(
                result,
                original,
                "tracked_result",
            )

            assert (
                tuple(calls)
                == EXPECTED_EXECUTION_ORDER
            )

        else:

            with pytest.raises(RuntimeError) as info:

                framed_module.evaluate_framed_composition(
                    **arguments
                )

            assert info.value is injected_error

            expected = EXPECTED_EXECUTION_ORDER[
                :EXPECTED_EXECUTION_ORDER.index(
                    failure_stage
                ) + 1
            ]

            assert tuple(calls) == expected

    assert_inputs_preserved(
        arguments,
        baseline["snapshot"],
    )

    return tuple(calls)


def test_framed_execution_order(
    abnormal_baseline,
):

    calls = execute_with_stage_tracking(
        abnormal_baseline
    )

    assert calls == EXPECTED_EXECUTION_ORDER


@pytest.mark.parametrize(
    "failure_stage",
    EXPECTED_EXECUTION_ORDER,
)
def test_framed_execution_short_circuit(
    failure_stage,
    abnormal_baseline,
):

    execute_with_stage_tracking(
        abnormal_baseline,
        failure_stage=failure_stage,
    )

    # Confirm recovery after all patches are removed.

    recovered_calls = execute_with_stage_tracking(
        abnormal_baseline
    )

    assert (
        recovered_calls
        == EXPECTED_EXECUTION_ORDER
    )


OPTIMIZER_FORWARDING_SETTINGS = (
    pytest.param(
        {
            "aspect_ratio": 1.0,
            "margin_ratio": 0.0,
            "method": "Nelder-Mead",
            "max_iterations": 300,
            "angle_tolerance": 1e-8,
            "objective_tolerance": 1e-11,
        },
        id="nelder-mead-square",
    ),
    pytest.param(
        {
            "aspect_ratio": 9.0 / 16.0,
            "margin_ratio": 0.25,
            "method": "Powell",
            "max_iterations": 400,
            "angle_tolerance": 1e-6,
            "objective_tolerance": 1e-9,
        },
        id="powell-portrait",
    ),
)


@pytest.mark.parametrize(
    "settings",
    OPTIMIZER_FORWARDING_SETTINGS,
)
def test_framed_optimizer_parameter_forwarding(
    settings,
):

    arguments = make_abnormal_test_arguments(
        "single_opening"
    )

    arguments["disk"] = CelestialDisk(
        azimuth_deg=8.0,
        altitude_deg=7.0,
        angular_diameter_deg=0.57,
    )

    snapshot = snapshot_inputs(arguments)

    with patch.object(
        framed_module,
        "optimize_camera_framing",
        wraps=framed_module.optimize_camera_framing,
    ) as optimizer:

        result = (
            framed_module.evaluate_framed_composition(
                **arguments,
                **settings,
            )
        )

        optimizer.assert_called_once()

        received = optimizer.call_args.kwargs

        for name, expected in settings.items():

            assert_exact(
                received[name],
                expected,
                f"optimizer.{name}",
            )

        np.testing.assert_array_equal(
            received["observer"],
            arguments["observer"],
        )

        assert not received[
            "observer"
        ].flags.writeable

        assert not np.shares_memory(
            received["observer"],
            arguments["observer"],
        )

        assert (
            received["vertices"]
            is arguments["landmark"].vertices
        )

        assert (
            received["faces"]
            is arguments["landmark"].faces
        )

        assert (
            received["disk"]
            is arguments["disk"]
        )

    optimization = result.framing_optimization

    assert result.framing_verified

    assert optimization.method == settings["method"]

    assert (
        optimization.framing.aspect_ratio
        == settings["aspect_ratio"]
    )

    assert (
        optimization.framing.margin_ratio
        == settings["margin_ratio"]
    )

    assert (
        0.0
        < optimization.final_objective
        <= optimization.initial_objective
    )

    assert_inputs_preserved(
        arguments,
        snapshot,
    )


@pytest.mark.parametrize(
    "kind",
    tuple(shape[0] for shape in SHAPES),
)
def test_framed_full_reproducibility(kind):

    arguments = make_abnormal_test_arguments(
        kind
    )

    snapshot = snapshot_inputs(arguments)

    first = evaluate_framed_composition(
        **arguments
    )

    assert first.framing_verified

    assert_inputs_preserved(
        arguments,
        snapshot,
    )

    # No mock, cached optimizer result, or prepared
    # scene is reused between the two evaluations.

    second = evaluate_framed_composition(
        **arguments
    )

    assert second.framing_verified

    assert (
        first.framing_optimization
        is not second.framing_optimization
    )

    assert (
        first.framing_optimization.frame
        is not second.framing_optimization.frame
    )

    assert (
        first.framed_silhouette
        is not second.framed_silhouette
    )

    assert_exact(
        second,
        first,
        "full_reproducibility",
    )

    assert_inputs_preserved(
        arguments,
        snapshot,
    )


def test_framed_score_decrease_is_valid():

    arguments = make_abnormal_test_arguments(
        "solid"
    )

    snapshot = snapshot_inputs(arguments)

    reference_ranking = (
        evaluate_landmark_composition(
            **arguments
        )
    )

    result = evaluate_framed_composition(
        **arguments
    )

    assert result.framing_verified

    assert_exact(
        result.ranking_evaluation,
        reference_ranking,
        "ranking_evaluation",
    )

    optimization = result.framing_optimization

    assert (
        0.0
        < optimization.final_objective
        < optimization.initial_objective
    )

    # Framing optimization does not maximize
    # the composition score.

    assert (
        0.0
        < result.framed_score
        < result.ranking_score
        <= 1.0
    )

    assert result.score_difference < 0.0

    assert result.score_difference == (
        result.framed_score
        - result.ranking_score
    )

    frame = optimization.frame

    reference_silhouette = (
        build_landmark_silhouette(
            frame=frame,
            vertices=arguments["landmark"].vertices,
            faces=arguments["landmark"].faces,
        )
    )

    reference_celestial = project_celestial_disk(
        frame=frame,
        disk=arguments["disk"],
        boundary_count=2048,
    )

    reference_score = calculate_composition_score(
        reference_silhouette,
        reference_celestial,
    )

    assert_exact(
        result.framed_evaluation.score,
        reference_score,
        "decreased_framed_score",
    )

    assert (
        result.ranking_evaluation
        .score.composition_type.value
        == "scenic"
    )

    assert (
        result.framed_evaluation
        .score.composition_type.value
        == "scenic"
    )

    assert not result.composition_type_changed

    assert_inputs_preserved(
        arguments,
        snapshot,
    )
