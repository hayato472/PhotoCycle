import numpy as np

from preprocessing.visibility.disk_projection import (
    project_disk_samples,
)

from preprocessing.visibility.occlusion_models import (
    FullClearModel,
    FullBlockedModel,
    evaluate_sampling,
)


def test_sampling_method_fixture(
    sampling_method,
    make_sampling,
):
    sampling = make_sampling(
        sampling_method,
        128,
    )

    assert sampling.requested_count == 128

    assert sampling.actual_count > 0

    assert sampling.coordinates.shape == (
        sampling.actual_count,
        2,
    )

    assert np.isclose(
        sampling.weights.sum(),
        1.0,
        rtol=0.0,
        atol=1e-12,
    )


def test_celestial_disk_fixture(
    celestial_disk,
):
    assert celestial_disk.azimuth_deg == 180.0

    assert celestial_disk.altitude_deg == 30.0

    assert celestial_disk.angular_diameter_deg == 0.53


def test_uniform_sampling_fixture(
    uniform_sampling,
):
    assert uniform_sampling.actual_count == 128

    assert np.allclose(
        uniform_sampling.weights,
        1.0 / 128,
        rtol=0.0,
        atol=1e-12,
    )


def test_non_uniform_sampling_fixture(
    non_uniform_sampling,
):
    assert non_uniform_sampling.actual_count == 4

    assert np.array_equal(
        non_uniform_sampling.weights,
        np.array([0.1, 0.2, 0.3, 0.4]),
    )


def test_zero_weight_sampling_fixture(
    zero_weight_sampling,
):
    assert zero_weight_sampling.actual_count == 4

    assert np.count_nonzero(
        zero_weight_sampling.weights == 0.0
    ) == 2


def test_boundary_coordinates_fixture(
    boundary_coordinates,
):
    assert boundary_coordinates.shape == (181, 2)

    assert np.array_equal(
        boundary_coordinates[0],
        np.array([0.0, 0.0]),
    )

    assert np.all(
        np.linalg.norm(
            boundary_coordinates,
            axis=1,
        ) <= 1.0 + 1e-12
    )


def test_projection_import(
    celestial_disk,
    uniform_sampling,
):
    projected = project_disk_samples(
        celestial_disk,
        uniform_sampling,
    )

    assert projected.directions.shape == (128, 3)


def test_occlusion_import(
    uniform_sampling,
):
    assert evaluate_sampling(
        FullClearModel(),
        uniform_sampling,
    ) == 1.0

    assert evaluate_sampling(
        FullBlockedModel(),
        uniform_sampling,
    ) == 0.0