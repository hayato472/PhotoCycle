"""Thread-safe, lazy GBFS feed cache."""

import math

from dataclasses import dataclass
from enum import Enum
from threading import Lock
from time import monotonic
from typing import Callable, Generic, TypeVar

from src.client.gbfs_client import GBFSProviderError
from src.model.bikeshare import GBFSFeed


T = TypeVar("T")


class FeedCacheState(str, Enum):
    EMPTY = "empty"
    READY = "ready"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True, slots=True)
class FeedCacheResult(Generic[T]):

    feed: GBFSFeed[T] | None
    state: FeedCacheState
    from_cache: bool
    refresh_failed: bool
    cache_age_seconds: float | None
    retry_after_seconds: float


@dataclass(frozen=True, slots=True)
class FeedCacheStats:

    requests: int
    cache_hits: int
    refresh_attempts: int
    refresh_successes: int
    refresh_failures: int
    cooldown_hits: int


class BikeShareFeedCache(Generic[T]):

    def __init__(
        self,
        loader: Callable[[], GBFSFeed[T]],
        retry_cooldown_seconds: float = 60.0,
        zero_ttl_seconds: float = 60.0,
        clock: Callable[[], float] = monotonic,
    ):

        for value in (
            retry_cooldown_seconds,
            zero_ttl_seconds,
        ):
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or value <= 0
            ):
                raise ValueError(
                    "Cache intervals must be positive"
                    " finite numbers"
                )

        self._loader = loader
        self._clock = clock

        self._retry_cooldown_seconds = (
            retry_cooldown_seconds
        )

        self._zero_ttl_seconds = zero_ttl_seconds

        self._lock = Lock()

        self._feed: GBFSFeed[T] | None = None
        self._loaded_at: float | None = None
        self._expires_at: float | None = None
        self._retry_at: float | None = None

        self._refresh_failed = False

        self._requests = 0
        self._cache_hits = 0
        self._refresh_attempts = 0
        self._refresh_successes = 0
        self._refresh_failures = 0
        self._cooldown_hits = 0

    def _is_valid(self, now: float) -> bool:

        return (
            self._feed is not None
            and self._expires_at is not None
            and now < self._expires_at
        )

    def _in_cooldown(self, now: float) -> bool:

        return (
            self._retry_at is not None
            and now < self._retry_at
        )

    def _result(
        self,
        now: float,
        from_cache: bool,
    ) -> FeedCacheResult[T]:

        if self._feed is None:

            state = (
                FeedCacheState.UNAVAILABLE
                if self._refresh_failed
                else FeedCacheState.EMPTY
            )

        elif self._refresh_failed or not self._is_valid(now):

            state = FeedCacheState.DEGRADED

        else:

            state = FeedCacheState.READY

        age = (
            None
            if self._loaded_at is None
            else max(0.0, now - self._loaded_at)
        )

        retry_after = (
            0.0
            if self._retry_at is None
            else max(0.0, self._retry_at - now)
        )

        return FeedCacheResult(
            feed=self._feed,
            state=state,
            from_cache=from_cache,
            refresh_failed=self._refresh_failed,
            cache_age_seconds=age,
            retry_after_seconds=retry_after,
        )

    def get(self) -> FeedCacheResult[T]:

        # A separate lock is used for each feed.
        # Concurrent requests recheck the cache
        # after acquiring the lock.
        with self._lock:

            self._requests += 1

            now = self._clock()

            if self._is_valid(now):

                self._cache_hits += 1

                return self._result(
                    now,
                    from_cache=True,
                )

            if self._in_cooldown(now):

                self._cooldown_hits += 1

                return self._result(
                    now,
                    from_cache=self._feed is not None,
                )

            self._refresh_attempts += 1

            try:

                new_feed = self._loader()

                ttl = new_feed.metadata.ttl_seconds

                if type(ttl) is not int or ttl < 0:
                    raise GBFSProviderError(
                        "Invalid feed TTL"
                    )

                effective_ttl = (
                    ttl if ttl > 0
                    else self._zero_ttl_seconds
                )

            except GBFSProviderError:

                completed_at = self._clock()

                self._refresh_failures += 1
                self._refresh_failed = True

                self._retry_at = (
                    completed_at
                    + self._retry_cooldown_seconds
                )

                # Keep the previous successful feed.
                return self._result(
                    completed_at,
                    from_cache=self._feed is not None,
                )

            completed_at = self._clock()

            # Publish only after successful loading
            # and validation.
            self._feed = new_feed
            self._loaded_at = completed_at

            self._expires_at = (
                completed_at + effective_ttl
            )

            self._retry_at = None
            self._refresh_failed = False

            self._refresh_successes += 1

            return self._result(
                completed_at,
                from_cache=False,
            )

    def peek(self) -> FeedCacheResult[T]:

        """Inspect the cache without external requests."""

        with self._lock:

            return self._result(
                self._clock(),
                from_cache=self._feed is not None,
            )

    def stats(self) -> FeedCacheStats:

        with self._lock:

            return FeedCacheStats(
                requests=self._requests,
                cache_hits=self._cache_hits,
                refresh_attempts=self._refresh_attempts,
                refresh_successes=self._refresh_successes,
                refresh_failures=self._refresh_failures,
                cooldown_hits=self._cooldown_hits,
            )
