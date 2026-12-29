"""Tests for integrated composition evaluation."""

from dataclasses import asdict, replace

import numpy as np
import pytest

from src.model.landmark import Landmark

from src.algorithm.composition.angular_geometry import (
    direction_to_angles,
)

from src.algorithm.composition.camera_projection import (
    create_camera_frame,
)

from src.algorithm.composition.landmark_silhouette import (
    build_landmark_silhouette,
)

from src.algorithm.composition.celestial_projection import (
    project_celestial_disk,
)

from src.algorithm.composition.composition_evaluator import (
    CompositionUnavailableError,
    prepare_composition_scene,
    evaluate_prepared_composition,
    evaluate_landmark_composition,
)

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)

from src.algorithm.scoring.composition_score import (
    calculate_composition_score,
)


@pytest.fixture
def landmark():

    vertices = np.array([
        [-5.0, 0.0, 0.0],
        [5.0, 0.0, 0.0],
        [5.0, 0.0, 20.0],
        [-5.0, 0.0, 20.0],
    ], dtype=np.float64)

    faces = np.array([
        [0, 1, 2],
        [0, 2, 3],
    ], dtype=np.int64)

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
        landmark_id="test_landmark",
        name="Test Landmark",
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


@pytest.fixture
def observer():

    return np.array([
        0.0,
        -100.0,
        1.5,
    ], dtype=np.float64)


@pytest.fixture
def scene(observer, landmark):

    return prepare_composition_scene(
        observer=observer,
        landmark=landmark,
    )


def test_scene_matches_direct_projection(
    observer,
    landmark,
    scene,
):

    azimuth, altitude = direction_to_angles(
        landmark.center - observer
    )

    frame = create_camera_frame(
        origin=observer,
        grid_azimuth_deg=azimuth,
        altitude_deg=altitude,
    )

    reference = build_landmark_silhouette(
        frame=frame,
        vertices=landmark.vertices,
        faces=landmark.faces,
    )

    assert scene.evaluation_grid_azimuth_deg == azimuth
    assert scene.evaluation_altitude_deg == altitude

    assert scene.silhouette.geometry.equals_exact(
        reference.geometry,
        tolerance=0.0,
    )

    assert (
        scene.prepared_geometry.geometry
        is scene.silhouette.geometry
    )


@pytest.mark.parametrize(
    "azimuth_offset",
    [-8.0, -3.0, 0.0, 3.0, 8.0],
)
@pytest.mark.parametrize(
    "altitude_offset",
    [-5.0, 0.0, 5.0],
)
@pytest.mark.parametrize(
    "diameter",
    [0.50, 0.55, 0.57],
)
def test_score_matches_direct_evaluation(
    observer,
    landmark,
    scene,
    azimuth_offset,
    altitude_offset,
    diameter,
):

    disk = CelestialDisk(
        azimuth_deg=(
            scene.evaluation_grid_azimuth_deg
            + azimuth_offset
        ),
        altitude_deg=(
            scene.evaluation_altitude_deg
            + altitude_offset
        ),
        angular_diameter_deg=diameter,
    )

    projection = project_celestial_disk(
        frame=scene.frame,
        disk=disk,
        boundary_count=2048,
    )

    expected = calculate_composition_score(
        scene.silhouette,
        projection,
    )

    shared = evaluate_prepared_composition(
        scene=scene,
        disk=disk,
    )

    automatic = evaluate_landmark_composition(
        observer=observer,
        landmark=landmark,
        disk=disk,
    )

    assert asdict(shared.score) == asdict(expected)
    assert asdict(automatic.score) == asdict(expected)

    assert shared.celestial_projection.boundary_count == 2048

    assert np.array_equal(
        shared.celestial_projection.boundary,
        projection.boundary,
    )

    assert np.array_equal(
        automatic.celestial_projection.boundary,
        projection.boundary,
    )

    assert 0.0 <= shared.score.score <= 1.0

    assert shared.approximate
    assert not shared.visibility_verified
    assert not shared.framing_verified


def test_scene_reuse(scene):

    original_geometry = scene.silhouette.geometry
    original_wkb = original_geometry.wkb
    original_prepared = scene.prepared_geometry

    results = []

    for offset in (-5.0, 0.0, 5.0, 0.0):

        disk = CelestialDisk(
            azimuth_deg=(
                scene.evaluation_grid_azimuth_deg
                + offset
            ),
            altitude_deg=scene.evaluation_altitude_deg,
            angular_diameter_deg=0.55,
        )

        result = evaluate_prepared_composition(
            scene=scene,
            disk=disk,
        )

        results.append(asdict(result.score))

    assert results[1] == results[3]

    assert scene.silhouette.geometry is original_geometry
    assert scene.silhouette.geometry.wkb == original_wkb
    assert scene.prepared_geometry is original_prepared


@pytest.mark.parametrize(
    "invalid_observer",
    [
        [],
        [0.0, 1.0],
        [0.0, 1.0, 2.0, 3.0],
        [[0.0, 1.0, 2.0]],
        [np.nan, 0.0, 0.0],
        [0.0, np.inf, 0.0],
        [0.0, 0.0, -np.inf],
    ],
)
def test_invalid_observer(
    landmark,
    invalid_observer,
):

    with pytest.raises(ValueError) as error:

        prepare_composition_scene(
            observer=invalid_observer,
            landmark=landmark,
        )

    assert not isinstance(
        error.value,
        CompositionUnavailableError,
    )


@pytest.mark.parametrize(
    "position",
    [
        [0.0, 0.0, 1.5],
        [-5.0, 0.0, 1.5],
        [5.0, 0.0, 1.5],
        [0.0, 0.0, 100.0],
    ],
)
def test_observer_inside_horizontal_bounds(
    landmark,
    position,
):

    with pytest.raises(
        CompositionUnavailableError
    ) as error:

        prepare_composition_scene(
            observer=position,
            landmark=landmark,
        )

    assert error.value.reason == (
        "observer_inside_landmark_horizontal_bounds"
    )


def test_empty_silhouette(
    observer,
    landmark,
):

    empty_landmark = replace(
        landmark,
        faces=np.empty(
            (0, 3),
            dtype=np.int64,
        ),
    )

    with pytest.raises(
        CompositionUnavailableError
    ) as error:

        prepare_composition_scene(
            observer=observer,
            landmark=empty_landmark,
        )

    assert error.value.reason == (
        "empty_landmark_silhouette"
    )


def test_celestial_disk_behind_camera(scene):

    disk = CelestialDisk(
        azimuth_deg=(
            scene.evaluation_grid_azimuth_deg
            + 180.0
        ),
        altitude_deg=(
            -scene.evaluation_altitude_deg
        ),
        angular_diameter_deg=0.55,
    )

    with pytest.raises(
        CompositionUnavailableError
    ) as error:

        evaluate_prepared_composition(
            scene=scene,
            disk=disk,
        )

    assert error.value.reason == (
        "celestial_disk_outside_projection_domain"
    )


def test_disk_partially_outside_projection_domain(
    scene,
):

    disk = CelestialDisk(
        azimuth_deg=(
            scene.evaluation_grid_azimuth_deg
            + 89.9
        ),
        altitude_deg=0.0,
        angular_diameter_deg=0.55,
    )

    with pytest.raises(
        CompositionUnavailableError
    ) as error:

        evaluate_prepared_composition(
            scene=scene,
            disk=disk,
        )

    assert error.value.reason == (
        "celestial_disk_outside_projection_domain"
    )


def test_mismatched_prepared_geometry(
    observer,
    landmark,
    scene,
):

    another_scene = prepare_composition_scene(
        observer=observer + np.array([
            10.0, 0.0, 0.0,
        ]),
        landmark=landmark,
    )

    invalid_scene = replace(
        scene,
        prepared_geometry=(
            another_scene.prepared_geometry
        ),
    )

    disk = CelestialDisk(
        azimuth_deg=scene.evaluation_grid_azimuth_deg,
        altitude_deg=scene.evaluation_altitude_deg,
        angular_diameter_deg=0.55,
    )

    with pytest.raises(
        ValueError,
        match="Prepared geometry does not match silhouette",
    ):

        evaluate_prepared_composition(
            scene=invalid_scene,
            disk=disk,
        )


def test_occultation_is_valid_zero_score(scene):

    disk = CelestialDisk(
        azimuth_deg=scene.evaluation_grid_azimuth_deg,
        altitude_deg=scene.evaluation_altitude_deg,
        angular_diameter_deg=0.50,
    )

    result = evaluate_prepared_composition(
        scene=scene,
        disk=disk,
    )

    assert result.score.score == 0.0

    assert (
        result.score.composition_type.value
        == "occulted"
    )


@pytest.mark.parametrize(
    "minimum, maximum",
    [
        ([1.0, 0.0, 0.0], [-1.0, 0.0, 20.0]),
        ([np.nan, 0.0, 0.0], [5.0, 0.0, 20.0]),
        ([-5.0, 0.0, 0.0], [np.inf, 0.0, 20.0]),
        ([-5.0, 0.0], [5.0, 0.0]),
    ],
)
def test_invalid_landmark_bounds(
    observer,
    landmark,
    minimum,
    maximum,
):

    invalid_landmark = replace(
        landmark,
        bounds_min=np.array(
            minimum,
            dtype=np.float64,
        ),
        bounds_max=np.array(
            maximum,
            dtype=np.float64,
        ),
    )

    with pytest.raises(
        ValueError,
        match="Invalid landmark bounds",
    ):

        prepare_composition_scene(
            observer=observer,
            landmark=invalid_landmark,
        )
