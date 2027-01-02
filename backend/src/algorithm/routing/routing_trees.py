"""Bounded shortest-path trees scoped to one synchronous search."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache

from scipy.sparse.csgraph import dijkstra


current_tree = ContextVar("routing_tree", default=None)


@contextmanager
def reuse_trees(*, maxsize=8):
    # An enclosing shooting plan may already own the trees.
    if current_tree.get() is not None:
        yield
        return

    @lru_cache(maxsize=maxsize)
    def tree(network, source):
        return dijkstra(network._seconds, directed=True, indices=source,
                        return_predecessors=True)

    token = current_tree.set(tree)
    try:
        yield
    finally:
        current_tree.reset(token)
        tree.cache_clear()
