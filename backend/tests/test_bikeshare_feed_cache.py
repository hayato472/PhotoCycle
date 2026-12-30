from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timezone
from threading import Barrier, Event
from unittest.mock import Mock

import pytest

from src.client.gbfs_client import (
    GBFSProviderError,
    GBFSValidationError,
)
from src.model.bikeshare import (
    BikeShareProvider,
    FeedMetadata,
    GBFSFeed,
    StationInformation,
)
from src.repository.bikeshare_feed_cache import (
    BikeShareFeedCache,
    FeedCacheState,
)


NOW = datetime(
    2026, 12, 30, 12, 0,
    tzinfo=timezone.utc,
)


class FakeClock:

    def __init__(self):
        self.value = 0.0

    def __call__(self):
        return self.value

    def advance(self, seconds):
        self.value += seconds


def make_feed(ttl=60, name="Test Station"):

    provider = BikeShareProvider.HELLO_CYCLING

    return GBFSFeed(
        metadata=FeedMetadata(
            provider=provider,
            version="2.3",
            ttl_seconds=ttl,
            fetched_at_utc=NOW,
            feed_updated_at_utc=NOW,
        ),
        stations=(
            StationInformation(
                provider=provider,
                station_id="123",
                name=name,
                latitude=35.45,
                longitude=139.63,
                capacity=10,
            ),
        ),
    )


@pytest.fixture
def setup_cache():

    clock = FakeClock()
    feed = make_feed()
    loader = Mock(return_value=feed)

    cache = BikeShareFeedCache(
        loader=loader,
        clock=clock,
    )

    return cache, clock, loader, feed


def test_initialization_is_lazy(setup_cache):

    cache, _, loader, _ = setup_cache

    result = cache.peek()

    assert result.state == FeedCacheState.EMPTY
    assert result.feed is None

    loader.assert_not_called()


def test_first_load(setup_cache):

    cache, _, loader, feed = setup_cache

    result = cache.get()

    assert result.feed is feed
    assert result.state == FeedCacheState.READY
    assert result.from_cache is False
    assert result.refresh_failed is False
    assert result.cache_age_seconds == 0

    loader.assert_called_once()


def test_cache_hit(setup_cache):

    cache, clock, loader, feed = setup_cache

    cache.get()
    clock.advance(30)

    result = cache.get()

    assert result.feed is feed
    assert result.from_cache is True
    assert result.cache_age_seconds == 30

    loader.assert_called_once()


@pytest.mark.parametrize(
    "age,expected_calls",
    [
        (0, 1),
        (59.999, 1),
        (60, 2),
        (60.001, 2),
        (120, 2),
    ],
)
def test_ttl_boundary(
    setup_cache,
    age,
    expected_calls,
):

    cache, clock, loader, _ = setup_cache

    cache.get()
    clock.advance(age)
    cache.get()

    assert loader.call_count == expected_calls


def test_successful_refresh_replaces_feed(setup_cache):

    cache, clock, loader, original = setup_cache

    cache.get()

    updated = make_feed(name="Updated Station")
    loader.return_value = updated

    clock.advance(60)

    result = cache.get()

    assert result.feed is updated
    assert result.feed is not original
    assert result.cache_age_seconds == 0
    assert result.from_cache is False


def test_ttl_is_measured_from_completion():

    clock = FakeClock()

    def loader():

        clock.advance(10)

        return make_feed(ttl=60)

    cache = BikeShareFeedCache(
        loader=loader,
        clock=clock,
    )

    cache.get()

    clock.advance(59)

    assert cache.get().from_cache is True

    clock.advance(1)

    assert cache.get().from_cache is False


def test_zero_ttl_fallback():

    clock = FakeClock()
    loader = Mock(return_value=make_feed(ttl=0))

    cache = BikeShareFeedCache(
        loader=loader,
        clock=clock,
        zero_ttl_seconds=60,
    )

    cache.get()

    clock.advance(59)

    assert cache.get().from_cache is True

    clock.advance(1)

    assert cache.get().from_cache is False
    assert loader.call_count == 2


def test_provider_specific_ttl():

    clock = FakeClock()
    loader = Mock(return_value=make_feed(ttl=1800))

    cache = BikeShareFeedCache(
        loader=loader,
        clock=clock,
    )

    cache.get()

    clock.advance(1799)
    assert cache.get().from_cache is True

    clock.advance(1)
    assert cache.get().from_cache is False


@pytest.mark.parametrize(
    "error",
    [
        GBFSProviderError("network failure"),
        GBFSValidationError("invalid feed"),
    ],
)
def test_failure_preserves_previous_feed(
    setup_cache,
    error,
):

    cache, clock, loader, original = setup_cache

    cache.get()
    clock.advance(60)

    loader.side_effect = error

    result = cache.get()

    assert result.feed is original
    assert result.state == FeedCacheState.DEGRADED
    assert result.from_cache is True
    assert result.refresh_failed is True
    assert result.retry_after_seconds == 60


def test_initial_failure(setup_cache):

    cache, _, loader, _ = setup_cache

    loader.side_effect = GBFSProviderError(
        "network failure"
    )

    result = cache.get()

    assert result.feed is None
    assert result.state == FeedCacheState.UNAVAILABLE
    assert result.refresh_failed is True
    assert result.from_cache is False


def test_cooldown_prevents_repeated_requests(setup_cache):

    cache, clock, loader, _ = setup_cache

    loader.side_effect = GBFSProviderError(
        "network failure"
    )

    cache.get()

    for _ in range(10):
        cache.get()

    clock.advance(59.999)

    cache.get()

    assert loader.call_count == 1

    clock.advance(0.001)

    cache.get()

    assert loader.call_count == 2


def test_cooldown_starts_after_failure_completion():

    clock = FakeClock()

    def loader():

        clock.advance(10)

        raise GBFSProviderError("timeout")

    cache = BikeShareFeedCache(
        loader=loader,
        clock=clock,
    )

    result = cache.get()

    assert clock.value == 10
    assert result.retry_after_seconds == 60

    clock.advance(59)

    result = cache.get()

    assert result.retry_after_seconds == 1

    assert cache.stats().refresh_attempts == 1


def test_recovery_after_cooldown(setup_cache):

    cache, clock, loader, _ = setup_cache

    cache.get()
    clock.advance(60)

    loader.side_effect = GBFSProviderError(
        "temporary failure"
    )

    cache.get()

    updated = make_feed(name="Recovered Station")

    loader.side_effect = None
    loader.return_value = updated

    clock.advance(60)

    result = cache.get()

    assert result.feed is updated
    assert result.state == FeedCacheState.READY
    assert result.refresh_failed is False
    assert result.retry_after_seconds == 0


@pytest.mark.parametrize(
    "invalid_ttl",
    [-1, True, None, "60", 60.0],
)
def test_invalid_ttl_does_not_replace_cache(
    setup_cache,
    invalid_ttl,
):

    cache, clock, loader, original = setup_cache

    cache.get()
    clock.advance(60)

    invalid_feed = replace(
        original,
        metadata=replace(
            original.metadata,
            ttl_seconds=invalid_ttl,
        ),
    )

    loader.return_value = invalid_feed

    result = cache.get()

    assert result.feed is original
    assert result.refresh_failed is True


def test_unexpected_programming_error_is_not_hidden(
    setup_cache,
):

    cache, _, loader, _ = setup_cache

    loader.side_effect = RuntimeError(
        "unexpected programming error"
    )

    with pytest.raises(RuntimeError):
        cache.get()


def test_peek_does_not_refresh_expired_cache(setup_cache):

    cache, clock, loader, original = setup_cache

    cache.get()
    clock.advance(120)

    result = cache.peek()

    assert result.feed is original
    assert result.state == FeedCacheState.DEGRADED

    loader.assert_called_once()


def test_statistics(setup_cache):

    cache, clock, loader, _ = setup_cache

    cache.get()
    cache.get()

    clock.advance(60)

    loader.side_effect = GBFSProviderError(
        "failure"
    )

    cache.get()
    cache.get()

    stats = cache.stats()

    assert stats.requests == 4
    assert stats.cache_hits == 1
    assert stats.refresh_attempts == 2
    assert stats.refresh_successes == 1
    assert stats.refresh_failures == 1
    assert stats.cooldown_hits == 1


@pytest.mark.parametrize(
    "value",
    [0, -1, float("nan"), float("inf"), True, "60"],
)
@pytest.mark.parametrize(
    "field",
    ["retry_cooldown_seconds", "zero_ttl_seconds"],
)
def test_invalid_cache_intervals(value, field):

    with pytest.raises(ValueError):

        BikeShareFeedCache(
            loader=Mock(),
            **{field: value},
        )


@pytest.mark.parametrize(
    "preload",
    [False, True],
)
def test_concurrent_requests_refresh_only_once(preload):

    clock = FakeClock()

    workers = 8

    barrier = Barrier(workers)
    entered = Event()
    release = Event()

    feed = make_feed()

    loader = Mock(return_value=feed)

    cache = BikeShareFeedCache(
        loader=loader,
        clock=clock,
    )

    if preload:

        cache.get()
        clock.advance(60)

    def blocking_loader():

        entered.set()

        if not release.wait(timeout=5):
            raise RuntimeError("Test timeout")

        return feed

    loader.side_effect = blocking_loader

    def worker():

        barrier.wait(timeout=5)

        return cache.get()

    with ThreadPoolExecutor(
        max_workers=workers
    ) as executor:

        futures = [
            executor.submit(worker)
            for _ in range(workers)
        ]

        try:
            assert entered.wait(timeout=5)
        finally:
            release.set()

        results = [
            future.result(timeout=5)
            for future in futures
        ]

    assert all(
        result.feed is feed
        for result in results
    )

    assert sum(
        not result.from_cache
        for result in results
    ) == 1

    expected_calls = 2 if preload else 1

    assert loader.call_count == expected_calls


def test_concurrent_failure_is_not_retried_immediately():

    workers = 8

    barrier = Barrier(workers)

    loader = Mock(
        side_effect=GBFSProviderError(
            "network failure"
        )
    )

    cache = BikeShareFeedCache(
        loader=loader,
        clock=FakeClock(),
    )

    def worker():

        barrier.wait(timeout=5)

        return cache.get()

    with ThreadPoolExecutor(
        max_workers=workers
    ) as executor:

        results = list(
            executor.map(
                lambda _: worker(),
                range(workers),
            )
        )

    assert loader.call_count == 1

    assert all(
        result.state == FeedCacheState.UNAVAILABLE
        for result in results
    )

    assert cache.stats().cooldown_hits == 7
