import numpy as np
import pytest

from src.algorithm.bikeshare.coordinates import (
    geographic_to_ecef,
    geographic_to_ecef_batch,
    geodesic_distances,
    validate_coordinates,
)


@pytest.mark.parametrize(
    "latitude,longitude",
    [
        (0, 0),
        (35.45, 139.63),
        (90, 180),
        (-90, -180),
        (0, 180),
        (0, -180),
    ],
)
def test_valid_coordinates(latitude, longitude):

    validate_coordinates(latitude, longitude)


@pytest.mark.parametrize(
    "latitude,longitude",
    [
        (91, 0),
        (-91, 0),
        (0, 181),
        (0, -181),
        (float("nan"), 0),
        (0, float("inf")),
        (True, 0),
        (0, False),
        ("35", 139),
        (None, 139),
    ],
)
def test_invalid_coordinates(latitude, longitude):

    with pytest.raises(ValueError):
        validate_coordinates(latitude, longitude)


def test_equator_prime_meridian():

    result = geographic_to_ecef(0, 0)

    np.testing.assert_allclose(
        result,
        [6378137.0, 0.0, 0.0],
        atol=1e-6,
    )


def test_equator_90_degrees():

    result = geographic_to_ecef(0, 90)

    np.testing.assert_allclose(
        result,
        [0.0, 6378137.0, 0.0],
        atol=1e-6,
    )


def test_north_pole():

    result = geographic_to_ecef(90, 0)

    np.testing.assert_allclose(
        result,
        [0.0, 0.0, 6356752.314245],
        atol=1e-5,
    )


def test_batch_matches_scalar():

    latitudes = [35.45, 43.06, 26.21, 0, -90]
    longitudes = [139.63, 141.35, 127.68, 180, 0]

    batch = geographic_to_ecef_batch(
        latitudes,
        longitudes,
    )

    scalar = np.array([
        geographic_to_ecef(lat, lon)
        for lat, lon in zip(latitudes, longitudes)
    ])

    assert batch.shape == (5, 3)

    np.testing.assert_allclose(
        batch,
        scalar,
        rtol=0,
        atol=1e-7,
    )


def test_empty_batch():

    result = geographic_to_ecef_batch([], [])

    assert result.shape == (0, 3)


@pytest.mark.parametrize(
    "latitudes,longitudes",
    [
        ([35], [139, 140]),
        ([[35]], [[139]]),
        ([91], [139]),
        ([35], [181]),
        ([np.nan], [139]),
        ([35], [np.inf]),
        ([True], [139]),
        (["35"], [139]),
        ([None], [139]),
    ],
)
def test_invalid_batch(latitudes, longitudes):

    with pytest.raises(ValueError):

        geographic_to_ecef_batch(
            latitudes,
            longitudes,
        )


def test_same_point_distance():

    result = geodesic_distances(
        35.45,
        139.63,
        [35.45],
        [139.63],
    )

    assert result[0] == pytest.approx(0.0)


def test_equator_one_degree():

    result = geodesic_distances(
        0,
        0,
        [0],
        [1],
    )

    assert result[0] == pytest.approx(
        111319.490793,
        abs=1e-5,
    )


def test_antimeridian():

    result = geodesic_distances(
        0,
        179.999,
        [0],
        [-179.999],
    )

    assert result[0] == pytest.approx(
        222.638982,
        abs=1e-5,
    )


def test_empty_distances():

    result = geodesic_distances(
        35.45,
        139.63,
        [],
        [],
    )

    assert result.shape == (0,)


def test_chord_distance_is_lower_bound():

    rng = np.random.default_rng(42)

    latitudes = rng.uniform(-90, 90, 1000)
    longitudes = rng.uniform(-180, 180, 1000)

    origin = geographic_to_ecef(
        35.45,
        139.63,
    )

    targets = geographic_to_ecef_batch(
        latitudes,
        longitudes,
    )

    chord_distances = np.linalg.norm(
        targets - origin,
        axis=1,
    )

    surface_distances = geodesic_distances(
        35.45,
        139.63,
        latitudes,
        longitudes,
    )

    assert np.all(
        chord_distances
        <= surface_distances + 1e-6
    )
