import numpy as np
import pytest

from src.algorithm.composition.camera_projection import (
    create_camera_frame,
    unproject_directions,
)

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)

from src.algorithm.composition.celestial_projection import (
    DEFAULT_BOUNDARY_COUNT,
    HIGH_PRECISION_BOUNDARY_COUNT,
    generate_boundary_directions,
    project_celestial_disk,
)


def make_frame():

    return create_camera_frame(
        origin=np.zeros(3),
        grid_azimuth_deg=0.0,
        altitude_deg=0.0,
    )


def make_disk(
    azimuth=0.0,
    altitude=0.0,
    diameter=0.54,
):

    return CelestialDisk(
        azimuth_deg=azimuth,
        altitude_deg=altitude,
        angular_diameter_deg=diameter,
    )


def test_boundary_count_settings():

    assert DEFAULT_BOUNDARY_COUNT == 2048
    assert HIGH_PRECISION_BOUNDARY_COUNT == 4096


def test_default_projection():

    projection = project_celestial_disk(
        frame=make_frame(),
        disk=make_disk(),
    )

    assert projection.boundary_count == 2048

    assert projection.boundary.shape == (
        2048,
        2,
    )

    assert projection.geometry.is_valid
    assert not projection.geometry.is_empty
    assert projection.area > 0.0

    assert not projection.boundary.flags.writeable
    assert not projection.center.flags.writeable


@pytest.mark.parametrize(
    "count",
    [128, 512, 2048, 4096],
)
def test_boundary_directions(count):

    disk = make_disk()

    directions = generate_boundary_directions(
        disk=disk,
        boundary_count=count,
    )

    norms = np.linalg.norm(
        directions,
        axis=1,
    )

    center = disk.center_direction

    angles = np.arctan2(
        np.linalg.norm(
            np.cross(directions, center),
            axis=1,
        ),
        directions @ center,
    )

    assert directions.shape == (count, 3)

    np.testing.assert_allclose(
        norms,
        1.0,
        rtol=0.0,
        atol=1e-12,
    )

    np.testing.assert_allclose(
        angles,
        disk.angular_radius_rad,
        rtol=0.0,
        atol=1e-12,
    )


@pytest.mark.parametrize(
    "diameter",
    [0.45, 0.50, 0.54, 0.57],
)
def test_on_axis_area(diameter):

    disk = make_disk(
        diameter=diameter,
    )

    projection = project_celestial_disk(
        frame=make_frame(),
        disk=disk,
    )

    radius = np.tan(
        disk.angular_radius_rad
    )

    expected_area = np.pi * radius ** 2

    relative_error = abs(
        projection.area - expected_area
    ) / expected_area

    assert relative_error <= 2e-6


@pytest.mark.parametrize(
    "angle",
    [0, 15, 30, 45, 60, 75, 85],
)
def test_off_axis_area(angle):

    disk = make_disk(
        azimuth=angle,
    )

    projection = project_celestial_disk(
        frame=make_frame(),
        disk=disk,
    )

    rho = disk.angular_radius_rad

    alpha = np.radians(angle)

    expected_area = (
        np.pi
        * np.sin(rho) ** 2
        * np.cos(rho)
        / (
            np.cos(alpha) ** 2
            - np.sin(rho) ** 2
        ) ** 1.5
    )

    relative_error = abs(
        projection.area - expected_area
    ) / expected_area

    assert relative_error <= 2e-6


def test_projection_convergence():

    frame = make_frame()

    disk = make_disk(
        azimuth=30.0,
    )

    counts = [
        128,
        256,
        512,
        1024,
        2048,
        4096,
    ]

    areas = [
        project_celestial_disk(
            frame=frame,
            disk=disk,
            boundary_count=count,
        ).area
        for count in counts
    ]

    assert np.all(
        np.diff(areas) > 0.0
    )


@pytest.mark.parametrize(
    "azimuth, altitude",
    [
        (0.0, 0.0),
        (30.0, 20.0),
        (60.0, -15.0),
        (350.0, 30.0),
    ],
)
def test_projection_round_trip(
    azimuth,
    altitude,
):

    frame = make_frame()

    disk = make_disk(
        azimuth=azimuth,
        altitude=altitude,
    )

    projection = project_celestial_disk(
        frame=frame,
        disk=disk,
    )

    restored = unproject_directions(
        frame,
        projection.boundary,
    )

    expected = generate_boundary_directions(
        disk,
        DEFAULT_BOUNDARY_COUNT,
    )

    np.testing.assert_allclose(
        restored,
        expected,
        rtol=0.0,
        atol=1e-12,
    )


@pytest.mark.parametrize(
    "angle",
    [89.8, 90.0, 120.0, 180.0],
)
def test_invalid_projection_domain(angle):

    with pytest.raises(ValueError):

        project_celestial_disk(
            frame=make_frame(),
            disk=make_disk(
                azimuth=angle,
            ),
        )


@pytest.mark.parametrize(
    "count",
    [
        True,
        False,
        0,
        -1,
        15,
        16.5,
        "2048",
        65537,
        None,
    ],
)
def test_invalid_boundary_count(count):

    with pytest.raises(ValueError):

        project_celestial_disk(
            frame=make_frame(),
            disk=make_disk(),
            boundary_count=count,
        )