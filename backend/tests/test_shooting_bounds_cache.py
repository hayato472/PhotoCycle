import numpy as np

from src.service.shooting_search_service import ShootingSearchService
from src.utils.bounded_cache import BoundedLRUCache


def test_bounds_reuse_requires_same_mesh_and_observer():
    service = ShootingSearchService.__new__(ShootingSearchService)
    service._bounds_cache = BoundedLRUCache(4)
    service._celestial_visibility_cache = BoundedLRUCache(4)
    service._landmark_visibility_cache = BoundedLRUCache(4)
    vertices = np.array([[-1., 10., 0.], [1., 10., 0.], [0., 10., 3.]])
    origin = np.zeros(3)

    def bounds():
        key = service._geometry_key(vertices)
        result = service._angular_bounds(origin, vertices, key)
        assert result == service._angular_bounds(origin, vertices, None)
        return result

    first = bounds()
    assert bounds() is first
    origin[2] = 1.5
    raised = bounds()
    assert raised != first
    vertices[2, 2] += 5
    updated = bounds()
    assert updated != raised
    service.clear_visibility_caches()
    assert bounds() is not updated
