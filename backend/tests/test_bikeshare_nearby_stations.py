import numpy as np
import pytest

from pyproj import Geod

from src.algorithm.bikeshare.nearby_stations import (
    StationSpatialIndex,
    validate_radius,
)
from src.algorithm.bikeshare.coordinates import (
    geodesic_distances,
)
from src.model.bikeshare import (
    BikeShareProvider,
    StationInformation,
)


GEOD = Geod(ellps="WGS84")

HELLO = BikeShareProvider.HELLO_CYCLING
DOCOMO = BikeShareProvider.DOCOMO

LATITUDE = 35.45
LONGITUDE = 139.63


def make_station(
    station_id,
    latitude=LATITUDE,
    longitude=LONGITUDE,
    provider=HELLO,
):

    return StationInformation(
        provider=provider,
        station_id=str(station_id),
        name=f"Station {station_id}",
        latitude=latitude,
        longitude=longitude,
        capacity=10,
    )


def station_at_distance(
    station_id,
    distance_m,
    azimuth=90,
):

    lon, lat, _ = GEOD.fwd(
        LONGITUDE,
        LATITUDE,
        azimuth,
        distance_m,
    )

    return make_station(
        station_id,
        latitude=lat,
        longitude=lon,
    )


@pytest.mark.parametrize(
    "radius",
    [0.1, 1, 500, 10000],
)
def test_valid_radius(radius):

    validate_radius(radius)


@pytest.mark.parametrize(
    "radius",
    [
        0,
        -1,
        10001,
        True,
        False,
        None,
        "500",
        float("nan"),
        float("inf"),
    ],
)
def test_invalid_radius(radius):

    with pytest.raises(ValueError):
        validate_radius(radius)


def test_empty_index():

    index = StationSpatialIndex([])

    assert index.station_count == 0

    assert index.search_nearby(
        LATITUDE,
        LONGITUDE,
    ) == ()


def test_single_station():

    index = StationSpatialIndex([
        make_station("1"),
    ])

    results = index.search_nearby(
        LATITUDE,
        LONGITUDE,
    )

    assert len(results) == 1
    assert results[0].station_key == "hellocycling:1"
    assert results[0].distance_m == pytest.approx(0)


def test_duplicate_station_key():

    with pytest.raises(ValueError):
        StationSpatialIndex([
            make_station("1"),
            make_station("1"),
        ])


def test_same_id_different_providers():

    index = StationSpatialIndex([
        make_station("1", provider=HELLO),
        make_station("1", provider=DOCOMO),
    ])

    results = index.search_nearby(
        LATITUDE,
        LONGITUDE,
    )

    assert len(results) == 2

    assert {
        result.station_key
        for result in results
    } == {
        "hellocycling:1",
        "docomo-cycle:1",
    }


def test_distance_filtering():

    index = StationSpatialIndex([
        station_at_distance("near", 100),
        station_at_distance("inside", 499),
        station_at_distance("outside", 501),
        station_at_distance("far", 1000),
    ])

    results = index.search_nearby(
        LATITUDE,
        LONGITUDE,
        radius_m=500,
    )

    assert [
        result.information.station_id
        for result in results
    ] == ["near", "inside"]


def test_boundary_inclusion():

    index = StationSpatialIndex([
        station_at_distance("inside", 499.99),
        station_at_distance("boundary", 500),
        station_at_distance("outside", 500.01),
    ])

    results = index.search_nearby(
        LATITUDE,
        LONGITUDE,
        radius_m=500,
    )

    assert [
        result.information.station_id
        for result in results
    ] == ["inside", "boundary"]


def test_distance_sorting():

    index = StationSpatialIndex([
        station_at_distance("3", 300),
        station_at_distance("1", 100),
        station_at_distance("2", 200),
    ])

    results = index.search_nearby(
        LATITUDE,
        LONGITUDE,
    )

    assert [
        result.information.station_id
        for result in results
    ] == ["1", "2", "3"]


def test_equal_distance_sorting():

    index = StationSpatialIndex([
        make_station("c"),
        make_station("a"),
        make_station("b"),
    ])

    results = index.search_nearby(
        LATITUDE,
        LONGITUDE,
    )

    assert [
        result.information.station_id
        for result in results
    ] == ["a", "b", "c"]


def test_antimeridian_search():

    index = StationSpatialIndex([
        make_station(
            "1",
            latitude=0,
            longitude=-179.999,
        ),
    ])

    results = index.search_nearby(
        0,
        179.999,
        radius_m=300,
    )

    assert len(results) == 1

    assert results[0].distance_m == pytest.approx(
        222.638982,
        abs=1e-5,
    )


def test_polar_search():

    index = StationSpatialIndex([
        make_station(
            "1",
            latitude=89.999,
            longitude=180,
        ),
    ])

    results = index.search_nearby(
        89.999,
        0,
        radius_m=300,
    )

    assert len(results) == 1


@pytest.mark.parametrize(
    "latitude,longitude",
    [
        (91, 0),
        (0, 181),
        (True, 0),
        (float("nan"), 0),
    ],
)
def test_invalid_search_coordinates(
    latitude,
    longitude,
):

    index = StationSpatialIndex([
        make_station("1"),
    ])

    with pytest.raises(ValueError):
        index.search_nearby(
            latitude,
            longitude,
        )


@pytest.mark.parametrize(
    "radius",
    [50, 100, 500, 1000, 5000, 10000],
)
def test_matches_brute_force(radius):

    rng = np.random.default_rng(42)

    latitudes = LATITUDE + rng.uniform(
        -0.1,
        0.1,
        2000,
    )

    longitudes = LONGITUDE + rng.uniform(
        -0.1,
        0.1,
        2000,
    )

    stations = [
        make_station(
            index,
            latitude=float(lat),
            longitude=float(lon),
        )
        for index, (lat, lon) in enumerate(
            zip(latitudes, longitudes)
        )
    ]

    spatial_index = StationSpatialIndex(stations)

    actual = spatial_index.search_nearby(
        LATITUDE,
        LONGITUDE,
        radius_m=radius,
    )

    distances = geodesic_distances(
        LATITUDE,
        LONGITUDE,
        latitudes,
        longitudes,
    )

    expected = sorted(
        [
            (
                station.station_key,
                float(distance),
            )
            for station, distance in zip(
                stations,
                distances,
            )
            if distance <= radius + 1e-6
        ],
        key=lambda item: (
            item[1],
            item[0],
        ),
    )

    assert [
        result.station_key
        for result in actual
    ] == [
        item[0]
        for item in expected
    ]

    np.testing.assert_allclose(
        [
            result.distance_m
            for result in actual
        ],
        [
            item[1]
            for item in expected
        ],
        rtol=0,
        atol=1e-6,
    )
