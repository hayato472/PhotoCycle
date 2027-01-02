"""Bounded shortest-path trees scoped to one synchronous search."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache

from scipy.sparse.csgraph import dijkstra


current_alternative_tree = ContextVar("alternative_tree", default=None)
current_tree = ContextVar("routing_tree", default=None)


@contextmanager
def reuse_trees(*, maxsize=8, alternative_maxsize=0):
    # An enclosing shooting plan may already own the trees.
    if current_tree.get() is not None:
        yield
        return

    @lru_cache(maxsize=maxsize)
    def tree(network, source):
        return dijkstra(network._seconds, directed=True, indices=source,
                        return_predecessors=True)

    @lru_cache(maxsize=alternative_maxsize)
    def alternative(network, origins):
        return network._csr_tree(origins)

    token = current_tree.set(tree)
    alt_token = current_alternative_tree.set(alternative if alternative_maxsize else None)
    try:
        yield
    finally:
        current_alternative_tree.reset(alt_token)
        alternative.cache_clear()
        current_tree.reset(token)
        tree.cache_clear()
