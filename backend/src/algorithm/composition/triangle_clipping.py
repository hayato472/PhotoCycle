import numpy as np
from numpy.typing import NDArray


DEFAULT_NEAR_PLANE = 1e-6


def _validate_near_plane(near_plane):

    if (
        not np.isfinite(near_plane)
        or near_plane <= 0.0
    ):
        raise ValueError("Invalid near plane")


def _intersection(
    first,
    second,
    near_plane,
):

    denominator = second[2] - first[2]

    if denominator == 0.0:
        raise ValueError(
            "Parallel edge has no unique intersection"
        )

    t = (
        near_plane - first[2]
    ) / denominator

    t = np.clip(t, 0.0, 1.0)

    point = (
        first + t * (second - first)
    )

    # Eliminate floating-point depth error.
    point[2] = near_plane

    return point


def _remove_duplicate_vertices(vertices):

    if not vertices:
        return np.empty(
            (0, 3),
            dtype=np.float64,
        )

    unique = []

    for vertex in vertices:

        if (
            not unique
            or not np.array_equal(
                vertex,
                unique[-1],
            )
        ):
            unique.append(vertex)

    if (
        len(unique) > 1
        and np.array_equal(
            unique[0],
            unique[-1],
        )
    ):
        unique.pop()

    return np.asarray(
        unique,
        dtype=np.float64,
    )


def clip_triangle_to_near_plane(
    triangle,
    near_plane: float = DEFAULT_NEAR_PLANE,
) -> NDArray[np.float64]:

    _validate_near_plane(near_plane)

    triangle = np.asarray(
        triangle,
        dtype=np.float64,
    )

    if triangle.shape != (3, 3):
        raise ValueError(
            "Expected a 3x3 triangle"
        )

    if not np.isfinite(triangle).all():
        raise ValueError(
            "Non-finite triangle coordinates"
        )

    inside = triangle[:, 2] >= near_plane

    if np.all(inside):
        return triangle.copy()

    if not np.any(inside):
        return np.empty(
            (0, 3),
            dtype=np.float64,
        )

    output = []

    previous = triangle[-1]
    previous_inside = bool(inside[-1])

    for current, current_inside in zip(
        triangle,
        inside,
    ):

        current_inside = bool(current_inside)

        if current_inside:

            if not previous_inside:

                output.append(
                    _intersection(
                        previous,
                        current,
                        near_plane,
                    )
                )

            output.append(current.copy())

        elif previous_inside:

            output.append(
                _intersection(
                    previous,
                    current,
                    near_plane,
                )
            )

        previous = current
        previous_inside = current_inside

    polygon = _remove_duplicate_vertices(
        output
    )

    if len(polygon) < 3:

        return np.empty(
            (0, 3),
            dtype=np.float64,
        )

    return polygon


def triangulate_convex_polygon(
    polygon,
) -> NDArray[np.float64]:

    polygon = np.asarray(
        polygon,
        dtype=np.float64,
    )

    if (
        polygon.ndim != 2
        or polygon.shape[1] != 3
    ):
        raise ValueError(
            "Expected an Nx3 polygon"
        )

    if not np.isfinite(polygon).all():
        raise ValueError(
            "Non-finite polygon coordinates"
        )

    if len(polygon) < 3:

        return np.empty(
            (0, 3, 3),
            dtype=np.float64,
        )

    triangles = []

    for index in range(
        1,
        len(polygon) - 1,
    ):

        triangle = np.array([
            polygon[0],
            polygon[index],
            polygon[index + 1],
        ])

        cross = np.cross(
            triangle[1] - triangle[0],
            triangle[2] - triangle[0],
        )

        if not np.any(cross != 0.0):
            continue

        triangles.append(triangle)

    if not triangles:

        return np.empty(
            (0, 3, 3),
            dtype=np.float64,
        )

    return np.asarray(
        triangles,
        dtype=np.float64,
    )


def clip_triangles_to_near_plane(
    triangles,
    near_plane: float = DEFAULT_NEAR_PLANE,
) -> NDArray[np.float64]:

    _validate_near_plane(near_plane)

    triangles = np.asarray(
        triangles,
        dtype=np.float64,
    )

    if (
        triangles.ndim != 3
        or triangles.shape[1:] != (3, 3)
    ):
        raise ValueError(
            "Expected an Nx3x3 triangle array"
        )

    if not np.isfinite(triangles).all():
        raise ValueError(
            "Non-finite triangle coordinates"
        )

    inside = (
        triangles[:, :, 2] >= near_plane
    )

    fully_inside = np.all(
        inside,
        axis=1,
    )

    partially_inside = (
        np.any(inside, axis=1)
        & ~fully_inside
    )

    output = []

    if np.any(fully_inside):

        output.append(
            triangles[fully_inside].copy()
        )

    for triangle in triangles[
        partially_inside
    ]:

        polygon = clip_triangle_to_near_plane(
            triangle,
            near_plane,
        )

        clipped = triangulate_convex_polygon(
            polygon
        )

        if len(clipped):
            output.append(clipped)

    if not output:

        return np.empty(
            (0, 3, 3),
            dtype=np.float64,
        )

    return np.concatenate(
        output,
        axis=0,
    )