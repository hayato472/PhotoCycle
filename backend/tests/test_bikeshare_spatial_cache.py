from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import MappingProxyType

import pytest

from src.model.bikeshare import (
    BikeShareProvider,
    StationInformation,
)
from src.repository.bikeshare_spatial_cache import (
    BikeShareSpatialCache,
)


HELLO = BikeShareProvider.HELLO_CYCLING
DOCOMO = BikeShareProvider.DOCOMO


def make_information(
    provider=HELLO,
    count=3,
    latitude=35.45,
    longitude=139.63,
):

    return MappingProxyType({
        str(index): StationInformation(
            provider=provider,
            station_id=str(index),
            name=f"Station {index}",
            latitude=latitude,
            longitude=longitude,
            capacity=10,
        )
        for index in range(count)
    })


def test_initial_build():

    cache = BikeShareSpatialCache()
    information = make_information()

    index = cache.get_index(
        HELLO,
        information,
    )

    assert index.station_count == 3

    stats = cache.stats(HELLO)

    assert stats.requests == 1
    assert stats.cache_hits == 0
    assert stats.index_builds == 1


def test_reuses_same_information():

    cache = BikeShareSpatialCache()
    information = make_information()

    first = cache.get_index(HELLO, information)
    second = cache.get_index(HELLO, information)

    assert first is second

    stats = cache.stats(HELLO)

    assert stats.requests == 2
    assert stats.cache_hits == 1
    assert stats.index_builds == 1


def test_rebuilds_on_information_change():

    cache = BikeShareSpatialCache()

    first = cache.get_index(
        HELLO,
        make_information(count=3),
    )

    second = cache.get_index(
        HELLO,
        make_information(count=5),
    )

    assert first is not second
    assert first.station_count == 3
    assert second.station_count == 5

    assert cache.stats(HELLO).index_builds == 2


def test_equal_but_distinct_information():

    cache = BikeShareSpatialCache()

    information_a = make_information()
    information_b = make_information()

    assert information_a == information_b
    assert information_a is not information_b

    first = cache.get_index(HELLO, information_a)
    second = cache.get_index(HELLO, information_b)

    assert first is not second
    assert cache.stats(HELLO).index_builds == 2


def test_provider_isolation():

    cache = BikeShareSpatialCache()

    hello_information = make_information(
        provider=HELLO,
        count=3,
    )

    docomo_information = make_information(
        provider=DOCOMO,
        count=5,
    )

    hello_index = cache.get_index(
        HELLO,
        hello_information,
    )

    docomo_index = cache.get_index(
        DOCOMO,
        docomo_information,
    )

    assert hello_index is not docomo_index
    assert hello_index.station_count == 3
    assert docomo_index.station_count == 5

    assert cache.stats(HELLO).index_builds == 1
    assert cache.stats(DOCOMO).index_builds == 1


def test_provider_mismatch():

    cache = BikeShareSpatialCache()

    information = make_information(
        provider=DOCOMO,
    )

    with pytest.raises(ValueError):

        cache.get_index(
            HELLO,
            information,
        )

    assert cache.stats(HELLO).index_builds == 0


def test_empty_information():

    cache = BikeShareSpatialCache()

    information = make_information(count=0)

    first = cache.get_index(HELLO, information)
    second = cache.get_index(HELLO, information)

    assert first.station_count == 0
    assert first is second


def test_failed_build_preserves_previous_index():

    cache = BikeShareSpatialCache()

    valid = make_information()

    first = cache.get_index(HELLO, valid)

    invalid = make_information(
        latitude=100,
    )

    with pytest.raises(ValueError):
        cache.get_index(HELLO, invalid)

    second = cache.get_index(HELLO, valid)

    assert first is second
    assert cache.stats(HELLO).index_builds == 1


def test_clear_single_provider():

    cache = BikeShareSpatialCache()

    hello = make_information(provider=HELLO)
    docomo = make_information(provider=DOCOMO)

    hello_first = cache.get_index(HELLO, hello)
    docomo_first = cache.get_index(DOCOMO, docomo)

    cache.clear(HELLO)

    hello_second = cache.get_index(HELLO, hello)
    docomo_second = cache.get_index(DOCOMO, docomo)

    assert hello_first is not hello_second
    assert docomo_first is docomo_second


def test_clear_all():

    cache = BikeShareSpatialCache()

    hello = make_information(provider=HELLO)
    docomo = make_information(provider=DOCOMO)

    hello_first = cache.get_index(HELLO, hello)
    docomo_first = cache.get_index(DOCOMO, docomo)

    cache.clear()

    assert cache.get_index(HELLO, hello) is not hello_first

    assert cache.get_index(DOCOMO, docomo) is not docomo_first


def test_concurrent_requests_build_once():

    cache = BikeShareSpatialCache()
    information = make_information(count=1000)

    workers = 16
    barrier = Barrier(workers)

    def worker():

        barrier.wait(timeout=10)

        return cache.get_index(
            HELLO,
            information,
        )

    with ThreadPoolExecutor(
        max_workers=workers,
    ) as executor:

        futures = [
            executor.submit(worker)
            for _ in range(workers)
        ]

        results = [
            future.result(timeout=30)
            for future in futures
        ]

    assert all(
        index is results[0]
        for index in results
    )

    stats = cache.stats(HELLO)

    assert stats.requests == 16
    assert stats.cache_hits == 15
    assert stats.index_builds == 1


def test_search_using_cached_index():

    cache = BikeShareSpatialCache()
    information = make_information()

    index = cache.get_index(
        HELLO,
        information,
    )

    results = index.search_nearby(
        35.45,
        139.63,
        radius_m=500,
    )

    assert len(results) == 3

    assert all(
        result.distance_m == pytest.approx(0)
        for result in results
    )
