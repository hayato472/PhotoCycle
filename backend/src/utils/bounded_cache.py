"""Thread-safe bounded LRU cache for intermediate calculations."""

from collections import OrderedDict
from dataclasses import dataclass
from threading import RLock
from typing import Generic, Hashable, TypeVar


K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


@dataclass(frozen=True, slots=True)
class CacheInfo:
    hits: int
    misses: int
    evictions: int
    current_size: int
    max_size: int


class BoundedLRUCache(Generic[K, V]):
    """Thread-safe, entry-count-bounded LRU cache.

    Values must be immutable or protected by the caller.
    Concurrent cache misses may perform duplicate calculations.
    """

    def __init__(self, max_size: int):

        if (
            isinstance(max_size, bool)
            or not isinstance(max_size, int)
            or max_size < 1
        ):
            raise ValueError(
                "max_size must be a positive integer."
            )

        self._max_size = max_size
        self._data: OrderedDict[K, V] = OrderedDict()
        self._lock = RLock()

        self._hits = 0
        self._misses = 0
        self._evictions = 0
        self._generation = 0
    def get(self, key: K) -> tuple[bool, V | None]:

        with self._lock:

            if key not in self._data:
                self._misses += 1
                return False, None

            self._hits += 1
            self._data.move_to_end(key)

            return True, self._data[key]

    def put(self, key: K, value: V) -> None:

        with self._lock:

            self._data[key] = value
            self._data.move_to_end(key)

            while len(self._data) > self._max_size:

                self._data.popitem(last=False)
                self._evictions += 1

    def clear(
        self,
        *,
        reset_statistics: bool = False,
    ) -> None:

        with self._lock:

            self._data.clear()

            self._generation += 1

            if reset_statistics:
                self._hits = 0
                self._misses = 0
                self._evictions = 0

    def info(self) -> CacheInfo:

        with self._lock:

            return CacheInfo(
                hits=self._hits,
                misses=self._misses,
                evictions=self._evictions,
                current_size=len(self._data),
                max_size=self._max_size,
            )
    def generation(self) -> int:
        """現在のキャッシュ世代を取得する。"""

        with self._lock:
            return self._generation

    def get_with_generation(
        self,
        key: K,
    ) -> tuple[bool, V | None, int]:
        """検索結果と現在の世代を同時に取得する。"""

        with self._lock:

            found, value = self.get(key)

            return found, value, self._generation

    def put_if_generation(
        self,
        key: K,
        value: V,
        generation: int,
    ) -> bool:
        """計算開始時と同じ世代の場合のみ登録する。"""

        with self._lock:

            if generation != self._generation:
                return False

            self.put(key, value)

            return True
