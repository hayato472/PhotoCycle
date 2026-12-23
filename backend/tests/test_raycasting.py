import numpy as np
import pytest


def test_engine_warmup(
    raycasting_engine
):

    assert raycasting_engine.is_warmed_up

    assert raycasting_engine.warmup() == 0.0


def test_building_mesh(
    sample_building_mesh
):

    assert sample_building_mesh.building_count == 1

    assert sample_building_mesh.vertex_count == 8

    assert sample_building_mesh.face_count == 12

    assert sample_building_mesh.lod2_count == 1

    assert sample_building_mesh.lod1_count == 0


def test_horizontal_hit(
    raycasting_engine
):

    hit = raycasting_engine.cast_ray(
        origin=[0.0, 0.0, 10.0],
        direction=[1.0, 0.0, 0.0]
    )

    assert hit.hit is True

    assert hit.distance == pytest.approx(
        10.0,
        abs=1e-5
    )

    assert hit.building_id == "test-building-001"

    assert hit.lod == 2

    assert hit.face_index is not None

    np.testing.assert_allclose(
        hit.location,
        [10.0, 0.0, 10.0],
        atol=1e-5
    )


def test_above_building(
    raycasting_engine
):

    hit = raycasting_engine.cast_ray(
        origin=[0.0, 0.0, 25.0],
        direction=[1.0, 0.0, 0.0]
    )

    assert hit.hit is False

    assert hit.distance is None

    assert hit.location is None

    assert hit.building_id is None


def test_opposite_direction(
    raycasting_engine
):

    hit = raycasting_engine.cast_ray(
        origin=[0.0, 0.0, 10.0],
        direction=[-1.0, 0.0, 0.0]
    )

    assert hit.hit is False


def test_roof_hit(
    raycasting_engine
):

    hit = raycasting_engine.cast_ray(
        origin=[15.0, 0.0, 30.0],
        direction=[0.0, 0.0, -1.0]
    )

    assert hit.hit is True

    assert hit.distance == pytest.approx(
        10.0,
        abs=1e-5
    )

    np.testing.assert_allclose(
        hit.location,
        [15.0, 0.0, 20.0],
        atol=1e-5
    )


def test_direction_normalization(
    raycasting_engine
):

    hit = raycasting_engine.cast_ray(
        origin=[0.0, 0.0, 10.0],
        direction=[100.0, 0.0, 0.0]
    )

    assert hit.hit is True

    assert hit.distance == pytest.approx(
        10.0,
        abs=1e-5
    )


def test_batch_raycasting(
    raycasting_engine
):

    origins = np.array([
        [0.0, 0.0, 10.0],
        [0.0, 0.0, 25.0],
        [0.0, 0.0, 10.0]
    ])

    directions = np.array([
        [1.0, 0.0, 0.0],
        [1.0, 0.0, 0.0],
        [-1.0, 0.0, 0.0]
    ])

    results = raycasting_engine.cast_rays(
        origins,
        directions
    )

    assert len(results) == 3

    assert [result.hit for result in results] == [
        True,
        False,
        False
    ]


def test_intersects_any(
    raycasting_engine
):

    origins = np.array([
        [0.0, 0.0, 10.0],
        [0.0, 0.0, 25.0],
        [0.0, 0.0, 10.0]
    ])

    directions = np.array([
        [1.0, 0.0, 0.0],
        [1.0, 0.0, 0.0],
        [-1.0, 0.0, 0.0]
    ])

    results = raycasting_engine.intersects_any(
        origins,
        directions
    )

    np.testing.assert_array_equal(
        results,
        [True, False, False]
    )


@pytest.mark.parametrize(
    "direction",
    [
        [0.0, 0.0, 0.0],
        [float("nan"), 0.0, 0.0],
        [float("inf"), 0.0, 0.0],
        [1.0, 0.0]
    ]
)
def test_invalid_direction(
    raycasting_engine,
    direction
):

    with pytest.raises(ValueError):

        raycasting_engine.cast_ray(
            origin=[0.0, 0.0, 10.0],
            direction=direction
        )


def test_mismatched_batch_sizes(
    raycasting_engine
):

    origins = np.array([
        [0.0, 0.0, 10.0],
        [0.0, 0.0, 25.0]
    ])

    directions = np.array([
        [1.0, 0.0, 0.0]
    ])

    with pytest.raises(ValueError):

        raycasting_engine.cast_rays(
            origins,
            directions
        )


def test_empty_batch(
    raycasting_engine
):

    with pytest.raises(ValueError):

        raycasting_engine.cast_rays(
            np.empty((0, 3)),
            np.empty((0, 3))
        )