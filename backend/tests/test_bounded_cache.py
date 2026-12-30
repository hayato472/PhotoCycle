from concurrent.futures import ThreadPoolExecutor

import pytest

from src.utils.bounded_cache import BoundedLRUCache


@pytest.mark.parametrize(
    "max_size",
    [0, -1, 1.5, True, False, None, "10"],
)
def test_invalid_capacity(max_size):

    with pytest.raises(ValueError):
        BoundedLRUCache(max_size)


def test_cache_miss():

    cache = BoundedLRUCache(3)

    assert cache.get("a") == (False, None)
    assert cache.info().misses == 1


def test_cache_hit():

    cache = BoundedLRUCache(3)
    cache.put("a", 100)

    assert cache.get("a") == (True, 100)
    assert cache.info().hits == 1


def test_none_value():

    cache = BoundedLRUCache(3)
    cache.put("a", None)

    assert cache.get("a") == (True, None)
    assert cache.get("b") == (False, None)


def test_lru_eviction():

    cache = BoundedLRUCache(2)

    cache.put("a", 1)
    cache.put("b", 2)
    cache.put("c", 3)

    assert cache.get("a") == (False, None)
    assert cache.get("b") == (True, 2)
    assert cache.get("c") == (True, 3)

    assert cache.info().evictions == 1
    assert cache.info().current_size == 2


def test_access_updates_recency():

    cache = BoundedLRUCache(2)

    cache.put("a", 1)
    cache.put("b", 2)

    cache.get("a")
    cache.put("c", 3)

    assert cache.get("b") == (False, None)
    assert cache.get("a") == (True, 1)
    assert cache.get("c") == (True, 3)


def test_overwrite_updates_recency():

    cache = BoundedLRUCache(2)

    cache.put("a", 1)
    cache.put("b", 2)
    cache.put("a", 10)
    cache.put("c", 3)

    assert cache.get("a") == (True, 10)
    assert cache.get("b") == (False, None)
    assert cache.info().current_size == 2


def test_capacity_one():

    cache = BoundedLRUCache(1)

    cache.put("a", 1)
    cache.put("b", 2)

    assert cache.get("a") == (False, None)
    assert cache.get("b") == (True, 2)
    assert cache.info().evictions == 1


def test_clear_preserves_statistics():

    cache = BoundedLRUCache(2)

    cache.put("a", 1)
    cache.get("a")
    cache.get("b")

    cache.clear()

    info = cache.info()

    assert info.current_size == 0
    assert info.hits == 1
    assert info.misses == 1


def test_clear_resets_statistics():

    cache = BoundedLRUCache(1)

    cache.put("a", 1)
    cache.get("a")
    cache.get("b")
    cache.put("b", 2)

    cache.clear(reset_statistics=True)

    info = cache.info()

    assert info.current_size == 0
    assert info.hits == 0
    assert info.misses == 0
    assert info.evictions == 0


def test_concurrent_access():

    cache = BoundedLRUCache(64)

    def worker(index):

        cache.put(index, index * 2)

        found, value = cache.get(index)

        if found:
            assert value == index * 2

    with ThreadPoolExecutor(max_workers=8) as executor:

        list(executor.map(worker, range(2000)))

    info = cache.info()

    assert info.current_size == 64
    assert info.evictions == 1936
    assert info.hits + info.misses == 2000


def test_concurrent_shared_keys():

    cache = BoundedLRUCache(16)

    def worker(index):

        key = index % 16

        cache.put(key, key * 10)

        found, value = cache.get(key)

        assert found
        assert value == key * 10

    with ThreadPoolExecutor(max_workers=8) as executor:

        list(executor.map(worker, range(2000)))

    info = cache.info()

    assert info.current_size == 16
    assert info.hits == 2000
    assert info.misses == 0
    assert info.evictions == 0


@pytest.mark.parametrize('reset', [False, True])
def test_clear_rejects_stale_write(reset):
    cache = BoundedLRUCache(2)
    found, value, token = cache.get_with_generation('key')
    assert not found and value is None
    assert cache.put_if_generation('key', 1, token)
    assert cache.get_with_generation('key') == (True, 1, token)
    cache.clear(reset_statistics=reset)
    assert cache.generation() != token
    cache.put('key', 2)
    assert not cache.put_if_generation('key', 3, token)
    assert cache.get('key') == (True, 2)
