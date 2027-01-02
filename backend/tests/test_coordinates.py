import numpy as np
import pytest

from pyproj import Geod


def test_origin_conversion(
    coordinate_converter,
    mesh_origin
):

    local = coordinate_converter.geographic_to_local(
        latitude=mesh_origin.latitude,
        longitude=mesh_origin.longitude,
        elevation=mesh_origin.height
    )

    np.testing.assert_allclose(
        local,
        [0.0, 0.0, 0.0],
        atol=1e-6
    )


@pytest.mark.parametrize(
    "latitude,longitude,elevation",
    [
        (35.4549, 139.6314, 10.0),
        (35.4600, 139.6400, 100.0),
        (35.4450, 139.6250, -2.0)
    ]
)
def test_coordinate_roundtrip(
    coordinate_converter,
    latitude,
    longitude,
    elevation
):

    local = coordinate_converter.geographic_to_local(
        latitude,
        longitude,
        elevation
    )

    restored = coordinate_converter.local_to_geographic(
        local
    )

    np.testing.assert_allclose(
        restored,
        [latitude, longitude, elevation],
        atol=1e-8,
        rtol=0
    )


def test_meridian_convergence(
    coordinate_converter
):

    convergence = (
        coordinate_converter.meridian_convergence(
            35.4549,
            139.6314
        )
    )

    assert convergence == pytest.approx(
        -0.1171341693,
        abs=1e-6
    )


@pytest.mark.parametrize(
    "azimuth",
    [0.0, 90.0, 180.0, 270.0]
)
def test_true_north_direction(
    coordinate_converter,
    azimuth
):

    latitude = 35.4549
    longitude = 139.6314

    geod = Geod(ellps="WGS84")

    target_lon, target_lat, _ = geod.fwd(
        longitude,
        latitude,
        azimuth,
        10.0
    )

    start = (
        coordinate_converter.geographic_to_local(
            latitude,
            longitude,
            0.0
        )
    )

    end = (
        coordinate_converter.geographic_to_local(
            target_lat,
            target_lon,
            0.0
        )
    )

    expected = end - start

    expected /= np.linalg.norm(expected)

    actual = (
        coordinate_converter.direction_from_angles(
            latitude,
            longitude,
            azimuth,
            0.0
        )
    )

    np.testing.assert_allclose(
        actual,
        expected,
        atol=1e-6,
        rtol=0
    )


@pytest.mark.parametrize(
    "altitude",
    [-30.0, 0.0, 15.0, 30.0, 60.0, 90.0]
)
def test_direction_vector(
    coordinate_converter,
    altitude
):

    direction = (
        coordinate_converter.direction_from_angles(
            35.4549,
            139.6314,
            90.0,
            altitude
        )
    )

    assert np.linalg.norm(
        direction
    ) == pytest.approx(1.0)

    expected_z = np.sin(
        np.radians(altitude)
    )

    assert direction[2] == pytest.approx(
        expected_z,
        abs=1e-10
    )


def test_zenith_direction(
    coordinate_converter
):

    direction = (
        coordinate_converter.direction_from_angles(
            35.4549,
            139.6314,
            90.0,
            90.0
        )
    )

    np.testing.assert_allclose(
        direction,
        [0.0, 0.0, 1.0],
        atol=1e-10
    )


@pytest.mark.parametrize(
    "latitude,longitude,elevation",
    [
        (91.0, 139.0, 0.0),
        (-91.0, 139.0, 0.0),
        (35.0, 181.0, 0.0),
        (35.0, -181.0, 0.0),
        (35.0, 139.0, float("nan"))
    ]
)
def test_invalid_coordinates(
    coordinate_converter,
    latitude,
    longitude,
    elevation
):

    with pytest.raises(ValueError):

        coordinate_converter.geographic_to_local(
            latitude,
            longitude,
            elevation
        )


@pytest.mark.parametrize(
    "altitude",
    [-91.0, 91.0]
)
def test_invalid_altitude(
    coordinate_converter,
    altitude
):

    with pytest.raises(ValueError):

        coordinate_converter.direction_from_angles(
            35.4549,
            139.6314,
            90.0,
            altitude
        )


def test_convergence_reuses_only_identical_points(coordinate_converter):
    converter = coordinate_converter
    cache = converter._cached_convergence
    cache.cache_clear()
    lat, lon = 35.45, 139.635
    expected = converter._compute_convergence(lat, lon)
    for angle in (0.0, 270.0):
        assert converter.true_to_grid_azimuth(lat, lon, angle) == (angle - expected) % 360
    assert cache.cache_info().hits == 1
    for point in ((lat + 1e-8, lon), (lat, lon + 1e-8)):
        assert converter.meridian_convergence(*point) == converter._compute_convergence(*point)
    assert cache.cache_info().misses == 3
    with pytest.raises(ValueError):
        converter.meridian_convergence(float("nan"), lon)
    assert cache.cache_info().misses == 3


def test_convergence_isolated_by_projection(mesh_origin):
    from src.utils.coordinates import CoordinateConverter

    a = CoordinateConverter(mesh_origin, "EPSG:6677")
    b = CoordinateConverter(mesh_origin, "EPSG:6676")
    point = (35.45, 139.635)
    assert a.meridian_convergence(*point) != b.meridian_convergence(*point)
    assert a._cached_convergence.cache_info().currsize == 1
    assert b._cached_convergence.cache_info().currsize == 1
