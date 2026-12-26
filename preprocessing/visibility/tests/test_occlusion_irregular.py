import math

import numpy as np
import pytest

from preprocessing.visibility.occlusion_models import (
    OcclusionModel,
    OcclusionType,
    IrregularOcclusionModel,
    evaluate_sampling,
)

from preprocessing.visibility.sampling_candidates import (
    sample_sunflower,
)


ABS_TOL = 1e-12

COUNTS = (
    1, 2, 16, 64, 256, 1024, 4096
)

POLYGONS = (
    (
        (-0.5, -0.5),
        (0.5, -0.5),
        (0.5, 0.5),
        (-0.5, 0.5),
    ),
    (
        (-0.7, -0.6),
        (0.7, -0.6),
        (0.0, 0.8),
    ),
    (
        (-0.8, -0.5),
        (0.3, -0.5),
        (0.3, -0.1),
        (-0.1, -0.1),
        (-0.1, 0.6),
        (-0.8, 0.6),
    ),
    (
        (-0.9, -0.8),
        (0.9, -0.8),
        (0.9, 0.8),
        (0.3, 0.8),
        (0.3, -0.2),
        (-0.3, -0.2),
        (-0.3, 0.8),
        (-0.9, 0.8),
    ),
    (
        (-1.5, -1.5),
        (1.5, -1.5),
        (1.5, 1.5),
        (-1.5, 1.5),
    ),
    (
        (1.2, 1.2),
        (1.5, 1.2),
        (1.5, 1.5),
        (1.2, 1.5),
    ),
    (
        (-0.001, -0.001),
        (0.001, -0.001),
        (0.001, 0.001),
        (-0.001, 0.001),
    ),
    (
        (-0.9, -0.9),
        (0.9, -0.9),
        (0.9, -0.2),
        (0.6, -0.2),
        (0.6, 0.5),
        (0.2, 0.5),
        (0.2, 0.1),
        (-0.2, 0.1),
        (-0.2, 0.8),
        (-0.6, 0.8),
        (-0.6, -0.1),
        (-0.9, -0.1),
    ),
)

POLYGON_IDS = (
    "rectangle",
    "triangle",
    "l-shape",
    "u-shape",
    "full-coverage",
    "outside-disk",
    "tiny-polygon",
    "skyline",
)


@pytest.fixture(params=COUNTS)
def sampling(request):

    return sample_sunflower(request.param)


@pytest.fixture(
    params=POLYGONS,
    ids=POLYGON_IDS,
)
def vertices(request):

    return request.param


# --------------------------------------------------
# Independent reference implementation
# --------------------------------------------------

def reference_contains(point, vertices):

    x, y = map(float, point)

    inside = False

    for index in range(len(vertices)):

        ax, ay = vertices[index]

        bx, by = vertices[
            (index + 1) % len(vertices)
        ]

        cross = (
            (bx - ax) * (y - ay)
            - (by - ay) * (x - ax)
        )

        # Exact boundary check
        if cross == 0.0:

            if (
                min(ax, bx) <= x <= max(ax, bx)
                and min(ay, by) <= y <= max(ay, by)
            ):

                return True

        # Half-open crossing rule
        if (ay > y) != (by > y):

            crossing_x = (
                ax
                + (y - ay) * (bx - ax)
                / (by - ay)
            )

            if x < crossing_x:

                inside = not inside

    return inside


def reference_mask(coordinates, vertices):

    return np.asarray(
        [
            reference_contains(point, vertices)
            for point in coordinates
        ],
        dtype=np.bool_,
    )


def distance_to_boundary(point, vertices):

    point = np.asarray(
        point,
        dtype=np.float64,
    )

    minimum = math.inf

    for index in range(len(vertices)):

        first = np.asarray(
            vertices[index],
            dtype=np.float64,
        )

        second = np.asarray(
            vertices[
                (index + 1) % len(vertices)
            ],
            dtype=np.float64,
        )

        edge = second - first

        length_squared = float(
            np.dot(edge, edge)
        )

        if length_squared == 0.0:

            distance = np.linalg.norm(
                point - first
            )

        else:

            ratio = np.clip(
                np.dot(point - first, edge)
                / length_squared,
                0.0,
                1.0,
            )

            nearest = first + ratio * edge

            distance = np.linalg.norm(
                point - nearest
            )

        minimum = min(
            minimum,
            float(distance),
        )

    return minimum


# --------------------------------------------------
# 1. Model metadata
# --------------------------------------------------

def test_irregular_model_type():

    model = IrregularOcclusionModel(
        vertices=POLYGONS[0],
    )

    assert isinstance(model, OcclusionModel)

    assert (
        model.model_type
        == OcclusionType.IRREGULAR_OCCLUSION
    )


# --------------------------------------------------
# 2. Independent geometric reference
# --------------------------------------------------

def test_irregular_reference_mask(
    sampling,
    vertices,
):

    model = IrregularOcclusionModel(
        vertices=vertices,
    )

    coordinates = sampling.coordinates

    actual = model.blocked_mask(
        coordinates
    )

    expected = reference_mask(
        coordinates,
        vertices,
    )

    assert actual.dtype == np.bool_

    assert actual.shape == (
        sampling.actual_count,
    )

    mismatches = np.flatnonzero(
        actual != expected
    )

    # Floating-point ambiguity is allowed only
    # extremely close to polygon boundaries.
    for index in mismatches:

        distance = distance_to_boundary(
            coordinates[index],
            vertices,
        )

        assert distance <= ABS_TOL

    # Limit the possible effect of ambiguous points.
    mismatch_weight = math.fsum(
        float(sampling.weights[index])
        for index in mismatches
    )

    assert (
        mismatch_weight
        <= 1.0 / sampling.actual_count + ABS_TOL
    )


# --------------------------------------------------
# 3. Mask complementarity
# --------------------------------------------------

def test_irregular_mask_complementarity(
    sampling,
    vertices,
):

    model = IrregularOcclusionModel(
        vertices=vertices,
    )

    blocked = model.blocked_mask(
        sampling.coordinates
    )

    visible = model.visible_mask(
        sampling.coordinates
    )

    np.testing.assert_array_equal(
        visible,
        ~blocked,
    )

    assert not np.any(blocked & visible)

    assert np.all(blocked | visible)


# --------------------------------------------------
# 4. Independent weighted fraction
# --------------------------------------------------

def test_irregular_weighted_fraction(
    sampling,
    vertices,
):

    model = IrregularOcclusionModel(
        vertices=vertices,
    )

    blocked = model.blocked_mask(
        sampling.coordinates
    )

    expected = math.fsum(
        float(weight)
        for weight, flag in zip(
            sampling.weights,
            blocked,
        )
        if not flag
    ) / math.fsum(sampling.weights)

    actual = evaluate_sampling(
        model,
        sampling,
    )

    assert 0.0 <= actual <= 1.0

    assert math.isclose(
        actual,
        expected,
        rel_tol=0.0,
        abs_tol=ABS_TOL,
    )


# --------------------------------------------------
# 5. Explicit interior and boundary points
# --------------------------------------------------

def test_irregular_rectangle_boundary():

    model = IrregularOcclusionModel(
        vertices=POLYGONS[0],
    )

    coordinates = np.asarray(
        [
            (0.0, 0.0),
            (0.5, 0.0),
            (-0.5, 0.0),
            (0.0, 0.5),
            (0.0, -0.5),
            (0.5, 0.5),
            (-0.5, -0.5),
            (-0.5, 0.5),
            (0.5, -0.5),
            (0.6, 0.0),
            (-0.6, 0.0),
            (0.0, 0.6),
            (0.0, -0.6),
        ],
        dtype=np.float64,
    )

    expected = np.asarray(
        [True] * 9 + [False] * 4,
        dtype=np.bool_,
    )

    np.testing.assert_array_equal(
        model.blocked_mask(coordinates),
        expected,
    )


# --------------------------------------------------
# 6. Adjacent floating-point boundary values
# --------------------------------------------------

def test_irregular_nextafter_boundary():

    model = IrregularOcclusionModel(
        vertices=POLYGONS[0],
    )

    inner = np.nextafter(0.5, 0.0)

    outer = np.nextafter(0.5, 1.0)

    coordinates = np.asarray(
        [
            (inner, 0.0),
            (0.5, 0.0),
            (outer, 0.0),
            (-inner, 0.0),
            (-0.5, 0.0),
            (-outer, 0.0),
            (0.0, inner),
            (0.0, 0.5),
            (0.0, outer),
            (0.0, -inner),
            (0.0, -0.5),
            (0.0, -outer),
        ],
        dtype=np.float64,
    )

    np.testing.assert_array_equal(
        model.blocked_mask(coordinates),
        [True, True, False] * 4,
    )


# --------------------------------------------------
# 7. Concave polygon semantics
# --------------------------------------------------

def test_irregular_concave_polygon():

    model = IrregularOcclusionModel(
        vertices=POLYGONS[3],
    )

    coordinates = np.asarray(
        [
            (-0.6, 0.4),
            (0.6, 0.4),
            (0.0, -0.5),
            (0.0, 0.4),
            (0.0, 0.0),
            (0.3, 0.4),
            (-0.3, 0.4),
        ],
        dtype=np.float64,
    )

    expected = [
        True,
        True,
        True,
        False,
        False,
        True,
        True,
    ]

    np.testing.assert_array_equal(
        model.blocked_mask(coordinates),
        expected,
    )


# --------------------------------------------------
# 8. Complete disk coverage
# --------------------------------------------------

def test_irregular_full_coverage(sampling):

    model = IrregularOcclusionModel(
        vertices=POLYGONS[4],
    )

    assert np.all(
        model.blocked_mask(
            sampling.coordinates
        )
    )

    assert evaluate_sampling(
        model,
        sampling,
    ) == 0.0


# --------------------------------------------------
# 9. Polygon outside the disk
# --------------------------------------------------

def test_irregular_outside_disk(sampling):

    model = IrregularOcclusionModel(
        vertices=POLYGONS[5],
    )

    assert not np.any(
        model.blocked_mask(
            sampling.coordinates
        )
    )

    assert evaluate_sampling(
        model,
        sampling,
    ) == 1.0


# --------------------------------------------------
# 10. Vertex orientation invariance
# --------------------------------------------------

def test_irregular_vertex_orientation(
    sampling,
    vertices,
):

    forward = IrregularOcclusionModel(
        vertices=vertices,
    )

    reverse = IrregularOcclusionModel(
        vertices=tuple(reversed(vertices)),
    )

    np.testing.assert_array_equal(
        forward.blocked_mask(
            sampling.coordinates
        ),
        reverse.blocked_mask(
            sampling.coordinates
        ),
    )

    assert evaluate_sampling(
        forward,
        sampling,
    ) == evaluate_sampling(
        reverse,
        sampling,
    )


# --------------------------------------------------
# 11. Cyclic vertex ordering invariance
# --------------------------------------------------

def test_irregular_cyclic_vertex_order(
    sampling,
    vertices,
):

    reference = IrregularOcclusionModel(
        vertices=vertices,
    )

    expected = reference.blocked_mask(
        sampling.coordinates
    )

    for offset in range(len(vertices)):

        shifted = (
            vertices[offset:]
            + vertices[:offset]
        )

        model = IrregularOcclusionModel(
            vertices=shifted,
        )

        np.testing.assert_array_equal(
            model.blocked_mask(
                sampling.coordinates
            ),
            expected,
        )


# --------------------------------------------------
# 12. Coordinate permutation invariance
# --------------------------------------------------

def test_irregular_coordinate_permutation(
    sampling,
    vertices,
):

    model = IrregularOcclusionModel(
        vertices=vertices,
    )

    coordinates = sampling.coordinates

    order = np.random.default_rng(
        42
    ).permutation(sampling.actual_count)

    original = model.blocked_mask(
        coordinates
    )

    reordered = model.blocked_mask(
        coordinates[order]
    )

    np.testing.assert_array_equal(
        reordered,
        original[order],
    )


# --------------------------------------------------
# 13. Batch partition invariance
# --------------------------------------------------

def test_irregular_batch_partition(
    sampling,
    vertices,
):

    model = IrregularOcclusionModel(
        vertices=vertices,
    )

    coordinates = sampling.coordinates

    complete = model.blocked_mask(
        coordinates
    )

    parts = np.array_split(
        coordinates,
        min(7, sampling.actual_count),
    )

    combined = np.concatenate(
        [
            model.blocked_mask(part)
            for part in parts
        ]
    )

    np.testing.assert_array_equal(
        combined,
        complete,
    )


# --------------------------------------------------
# 14. Repeated evaluation
# --------------------------------------------------

def test_irregular_reproducibility(
    sampling,
    vertices,
):

    model = IrregularOcclusionModel(
        vertices=vertices,
    )

    first = model.blocked_mask(
        sampling.coordinates
    )

    fraction = evaluate_sampling(
        model,
        sampling,
    )

    for _ in range(3):

        np.testing.assert_array_equal(
            model.blocked_mask(
                sampling.coordinates
            ),
            first,
        )

        assert evaluate_sampling(
            model,
            sampling,
        ) == fraction


# --------------------------------------------------
# 15. Input and output isolation
# --------------------------------------------------

def test_irregular_array_isolation(
    sampling,
    vertices,
):

    model = IrregularOcclusionModel(
        vertices=vertices,
    )

    coordinates = sampling.coordinates.copy()

    before = coordinates.copy()

    weights_before = sampling.weights.copy()

    first = model.blocked_mask(coordinates)

    second = model.blocked_mask(coordinates)

    visible = model.visible_mask(coordinates)

    evaluate_sampling(model, sampling)

    np.testing.assert_array_equal(
        coordinates,
        before,
    )

    np.testing.assert_array_equal(
        sampling.weights,
        weights_before,
    )

    np.testing.assert_array_equal(
        first,
        second,
    )

    assert not np.shares_memory(
        first,
        second,
    )

    assert not np.shares_memory(
        first,
        visible,
    )

    assert not np.shares_memory(
        first,
        coordinates,
    )


# --------------------------------------------------
# 16. Maximum supported vertex count
# --------------------------------------------------

def test_irregular_maximum_vertex_count(
    sampling,
):

    angles = (
        np.arange(1024, dtype=np.float64)
        * (2.0 * math.pi / 1024)
    )

    vertices = tuple(
        zip(
            0.5 * np.cos(angles),
            0.5 * np.sin(angles),
        )
    )

    model = IrregularOcclusionModel(
        vertices=vertices,
    )

    coordinates = sampling.coordinates

    radii = np.linalg.norm(
        coordinates,
        axis=1,
    )

    actual = model.blocked_mask(
        coordinates
    )

    inner_radius = (
        0.5 * math.cos(math.pi / 1024)
    )

    assert np.all(
        actual[radii < inner_radius]
    )

    assert not np.any(
        actual[radii > 0.5]
    )