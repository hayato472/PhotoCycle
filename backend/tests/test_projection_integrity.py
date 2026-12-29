"""Regression tests for exact projection integrity verification."""

from dataclasses import replace

import numpy as np
import pytest

from shapely.affinity import scale, translate
from shapely.geometry import Polygon
from shapely.strtree import STRtree

from framing_test_helpers import make_test_landmark

from src.algorithm.composition.camera_projection import (
    create_camera_frame,
)

from src.algorithm.composition.landmark_silhouette import (
    build_landmark_silhouette,
)

from src.algorithm.composition.prepared_landmark_geometry import (
    prepare_landmark_geometry,
)

from src.algorithm.composition.celestial_projection import (
    project_celestial_disk,
)

from src.algorithm.composition.projection_integrity import (
    ProjectionIntegrityError,
    _compare_exact,
    verify_landmark_projection_integrity,
    verify_celestial_projection_integrity,
)

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)


SHAPE_CASES = (
    ("solid", 50, 1, 0, 0, 0.04),
    ("single_opening", 48, 1, 1, 1, 0.0384),
    ("multiple_openings", 46, 1, 2, 2, 0.0368),
    ("tiny_opening", 48, 1, 1, 1, 0.0399999996),
    ("disconnected", 40, 2, 0, 0, 0.032),
    ("nested_island", 34, 2, 1, 1, 0.0272),
)

SHAPE_KINDS = tuple(
    case[0] for case in SHAPE_CASES
)

CAMERA_ANGLES = (
    (0.0, 0.0),
    (5.0, 3.0),
    (355.0, -3.0),
    (15.0, 10.0),
)


def make_scene(
    kind="multiple_openings",
    azimuth=0.0,
    altitude=0.0,
):

    landmark = make_test_landmark(kind)

    frame = create_camera_frame(
        np.zeros(3, dtype=np.float64),
        azimuth,
        altitude,
    )

    silhouette = build_landmark_silhouette(
        frame,
        landmark.vertices,
        landmark.faces,
    )

    prepared = prepare_landmark_geometry(
        silhouette
    )

    return {
        "frame": frame,
        "landmark": landmark,
        "silhouette": silhouette,
        "prepared_geometry": prepared,
    }


@pytest.fixture
def scene():

    return make_scene()


@pytest.fixture
def celestial_scene():

    frame = create_camera_frame(
        np.zeros(3, dtype=np.float64),
        0.0,
        0.0,
    )

    disk = CelestialDisk(
        azimuth_deg=3.0,
        altitude_deg=2.0,
        angular_diameter_deg=0.55,
    )

    first = project_celestial_disk(
        frame,
        disk,
    )

    second = project_celestial_disk(
        frame,
        disk,
    )

    return first, second


def modified_array(array):

    result = array.copy()

    assert result.size > 0

    result.flat[0] += 0.125
    result.setflags(write=False)

    assert not np.array_equal(
        result,
        array,
    )

    return result


def reject_landmark(
    scene,
    expected_path,
    **changes,
):

    arguments = dict(scene)
    arguments.update(changes)

    with pytest.raises(
        ProjectionIntegrityError
    ) as captured:

        verify_landmark_projection_integrity(
            **arguments
        )

    assert expected_path in str(
        captured.value
    )


def reject_celestial(
    celestial_scene,
    expected_path,
    **changes,
):

    first, reference = celestial_scene

    modified = replace(
        first,
        **changes,
    )

    with pytest.raises(
        ProjectionIntegrityError
    ) as captured:

        verify_celestial_projection_integrity(
            celestial_projection=modified,
            reconstructed_celestial=reference,
        )

    assert expected_path in str(
        captured.value
    )


def replace_geometry(
    silhouette,
    geometry,
):

    assert geometry.is_valid
    assert not geometry.is_empty

    if geometry.geom_type == "Polygon":

        polygons = (geometry,)

    else:

        assert geometry.geom_type == "MultiPolygon"

        polygons = tuple(
            geometry.geoms
        )

    return replace(
        silhouette,
        geometry=geometry,
        area=float(geometry.area),
        bounds=tuple(geometry.bounds),
        component_count=len(polygons),
        hole_count=sum(
            len(polygon.interiors)
            for polygon in polygons
        ),
    )


@pytest.mark.parametrize(
    (
        "kind,triangles,components,"
        "holes,openings,area"
    ),
    SHAPE_CASES,
)
def test_analytical_mesh_reference(
    kind,
    triangles,
    components,
    holes,
    openings,
    area,
):

    scene = make_scene(kind)

    landmark = scene["landmark"]
    silhouette = scene["silhouette"]
    prepared = scene["prepared_geometry"]

    assert len(landmark.faces) == triangles

    assert (
        silhouette.input_triangle_count
        == triangles
    )

    assert (
        silhouette.clipped_triangle_count
        == triangles
    )

    assert (
        silhouette.projected_triangle_count
        == triangles
    )

    assert silhouette.degenerate_triangle_count == 0

    assert silhouette.component_count == components
    assert silhouette.hole_count == holes
    assert prepared.opening_count == openings

    assert not silhouette.near_plane_clipped
    assert not silhouette.is_empty

    assert silhouette.geometry.is_valid

    assert silhouette.area == pytest.approx(
        area,
        rel=1e-12,
        abs=1e-15,
    )

    assert silhouette.bounds == (
        -0.1, -0.1, 0.1, 0.1
    )

    assert prepared.geometry is silhouette.geometry

    if kind == "tiny_opening":

        assert prepared.opening_areas[0] == pytest.approx(
            4e-10,
            rel=1e-12,
            abs=1e-20,
        )

    if kind == "nested_island":

        assert prepared.opening_areas[0] == pytest.approx(
            0.0128,
            rel=1e-12,
            abs=1e-15,
        )


@pytest.mark.parametrize(
    "kind",
    SHAPE_KINDS,
)
@pytest.mark.parametrize(
    "azimuth,altitude",
    CAMERA_ANGLES,
)
def test_valid_landmark_reconstruction(
    kind,
    azimuth,
    altitude,
):

    scene = make_scene(
        kind,
        azimuth,
        altitude,
    )

    verify_landmark_projection_integrity(
        **scene
    )


@pytest.mark.parametrize(
    "kind",
    SHAPE_KINDS,
)
def test_landmark_reconstruction_is_deterministic(
    kind,
):

    first = make_scene(kind)
    second = make_scene(kind)

    verify_landmark_projection_integrity(
        **first
    )

    verify_landmark_projection_integrity(
        **second
    )

    assert first["silhouette"].geometry.equals_exact(
        second["silhouette"].geometry,
        tolerance=0.0,
    )

    for field_name in (
        "opening_areas",
        "segment_starts",
        "segment_vectors",
        "segment_squared_lengths",
    ):

        assert np.array_equal(
            getattr(
                first["prepared_geometry"],
                field_name,
            ),
            getattr(
                second["prepared_geometry"],
                field_name,
            ),
        )


@pytest.mark.parametrize(
    "field_name",
    (
        "area",
        "bounds",
        "component_count",
        "hole_count",
        "input_triangle_count",
        "clipped_triangle_count",
        "projected_triangle_count",
        "degenerate_triangle_count",
        "near_plane_clipped",
    ),
)
def test_incorrect_silhouette_metadata(
    scene,
    field_name,
):

    silhouette = scene["silhouette"]

    original = getattr(
        silhouette,
        field_name,
    )

    if field_name == "bounds":

        value = (0.0, 0.0, 1.0, 1.0)

    elif field_name == "near_plane_clipped":

        value = not original

    elif field_name == "area":

        value = original * 1.1

    else:

        value = original + 1

    reject_landmark(
        scene,
        f"LandmarkSilhouette.{field_name}",
        silhouette=replace(
            silhouette,
            **{field_name: value},
        ),
    )


def test_incorrect_triangle_partition(scene):

    silhouette = scene["silhouette"]

    modified = replace(
        silhouette,
        projected_triangle_count=(
            silhouette.projected_triangle_count - 1
        ),
        degenerate_triangle_count=(
            silhouette.degenerate_triangle_count + 1
        ),
    )

    reject_landmark(
        scene,
        "LandmarkSilhouette.projected_triangle_count",
        silhouette=modified,
    )


def test_smaller_silhouette(scene):

    silhouette = scene["silhouette"]

    geometry = scale(
        silhouette.geometry,
        xfact=0.8,
        yfact=0.8,
        origin="center",
    )

    modified = replace_geometry(
        silhouette,
        geometry,
    )

    reject_landmark(
        scene,
        "LandmarkSilhouette.geometry",
        silhouette=modified,
        prepared_geometry=prepare_landmark_geometry(
            modified
        ),
    )


@pytest.mark.parametrize(
    "kind",
    (
        "single_opening",
        "multiple_openings",
        "tiny_opening",
    ),
)
def test_filled_opening(kind):

    scene = make_scene(kind)

    silhouette = scene["silhouette"]
    original = silhouette.geometry

    modified_geometry = Polygon(
        original.exterior.coords,
        [
            ring.coords
            for ring in list(
                original.interiors
            )[1:]
        ],
    )

    assert modified_geometry.bounds == original.bounds

    assert (
        len(modified_geometry.interiors)
        == len(original.interiors) - 1
    )

    modified = replace_geometry(
        silhouette,
        modified_geometry,
    )

    reject_landmark(
        scene,
        "LandmarkSilhouette.geometry",
        silhouette=modified,
        prepared_geometry=prepare_landmark_geometry(
            modified
        ),
    )


@pytest.mark.parametrize(
    "kind",
    (
        "solid",
        "single_opening",
        "multiple_openings",
    ),
)
def test_added_opening(kind):

    scene = make_scene(kind)

    silhouette = scene["silhouette"]
    original = silhouette.geometry

    point = original.representative_point()

    clearance = point.distance(
        original.boundary
    )

    hole = point.buffer(
        clearance * 0.25
    )

    assert original.contains(hole)

    geometry = original.difference(hole)

    assert geometry.bounds == original.bounds

    assert (
        len(geometry.interiors)
        == len(original.interiors) + 1
    )

    modified = replace_geometry(
        silhouette,
        geometry,
    )

    reject_landmark(
        scene,
        "LandmarkSilhouette.geometry",
        silhouette=modified,
        prepared_geometry=prepare_landmark_geometry(
            modified
        ),
    )


def test_equal_metadata_different_geometry():

    exterior = (
        (0, 0),
        (8, 0),
        (8, 8),
        (0, 8),
        (0, 0),
    )

    first = Polygon(
        exterior,
        [[
            (1, 1),
            (3, 1),
            (3, 3),
            (1, 3),
            (1, 1),
        ]],
    )

    second = Polygon(
        exterior,
        [[
            (5, 5),
            (7, 5),
            (7, 7),
            (5, 7),
            (5, 5),
        ]],
    )

    assert first.area == second.area == 60.0
    assert first.bounds == second.bounds

    assert (
        len(first.interiors)
        == len(second.interiors)
        == 1
    )

    assert first.symmetric_difference(
        second
    ).area == 8.0

    _compare_exact(
        first,
        first,
        "geometry",
    )

    with pytest.raises(
        ProjectionIntegrityError
    ):

        _compare_exact(
            second,
            first,
            "geometry",
        )


@pytest.mark.parametrize(
    "field_name",
    (
        "area",
        "width",
        "height",
        "equivalent_diameter",
        "fill_ratio",
    ),
)
def test_incorrect_prepared_metadata(
    scene,
    field_name,
):

    prepared = scene["prepared_geometry"]

    modified = replace(
        prepared,
        **{
            field_name: getattr(
                prepared,
                field_name,
            ) * 1.1,
        },
    )

    reject_landmark(
        scene,
        f"PreparedLandmarkGeometry.{field_name}",
        prepared_geometry=modified,
    )


@pytest.mark.parametrize(
    "field_name",
    (
        "boundary",
        "openings",
        "filled_geometry",
    ),
)
def test_incorrect_prepared_geometry(
    scene,
    field_name,
):

    prepared = scene["prepared_geometry"]

    geometry = translate(
        getattr(
            prepared,
            field_name,
        ),
        xoff=0.001,
    )

    reject_landmark(
        scene,
        f"PreparedLandmarkGeometry.{field_name}",
        prepared_geometry=replace(
            prepared,
            **{field_name: geometry},
        ),
    )


@pytest.mark.parametrize(
    "field_name",
    (
        "opening_components",
        "opening_boundaries",
    ),
)
def test_incorrect_opening_geometry(
    scene,
    field_name,
):

    prepared = scene["prepared_geometry"]

    values = list(
        getattr(
            prepared,
            field_name,
        )
    )

    assert len(values) == 2

    values[0] = translate(
        values[0],
        xoff=0.001,
    )

    reject_landmark(
        scene,
        f"PreparedLandmarkGeometry.{field_name}",
        prepared_geometry=replace(
            prepared,
            **{field_name: tuple(values)},
        ),
    )


@pytest.mark.parametrize(
    "field_name",
    (
        "opening_areas",
        "segment_starts",
        "segment_vectors",
        "segment_squared_lengths",
    ),
)
@pytest.mark.parametrize(
    "mutation",
    (
        "values",
        "writeability",
        "dtype",
        "shape",
    ),
)
def test_incorrect_prepared_array(
    scene,
    field_name,
    mutation,
):

    prepared = scene["prepared_geometry"]

    original = getattr(
        prepared,
        field_name,
    )

    if mutation == "values":

        modified = modified_array(
            original
        )

    elif mutation == "writeability":

        modified = original.copy()

        assert modified.flags.writeable

    elif mutation == "dtype":

        modified = original.astype(
            np.float32
        )

        assert modified.dtype != original.dtype

        modified.setflags(write=False)

    else:

        modified = original.copy().reshape(
            original.shape + (1,)
        )

        assert modified.shape != original.shape

        modified.setflags(write=False)

    reject_landmark(
        scene,
        f"PreparedLandmarkGeometry.{field_name}",
        prepared_geometry=replace(
            prepared,
            **{field_name: modified},
        ),
    )


@pytest.mark.parametrize(
    "mutation",
    (
        "reversed",
        "missing",
        "translated",
    ),
)
def test_incorrect_spatial_index(
    scene,
    mutation,
):

    prepared = scene["prepared_geometry"]

    geometries = list(
        prepared.opening_tree.geometries
    )

    assert len(geometries) == 2

    if mutation == "reversed":

        geometries.reverse()

    elif mutation == "missing":

        geometries.pop()

    else:

        geometries[0] = translate(
            geometries[0],
            xoff=0.001,
        )

    modified = replace(
        prepared,
        opening_tree=STRtree(
            geometries
        ),
    )

    reject_landmark(
        scene,
        "PreparedLandmarkGeometry.opening_tree",
        prepared_geometry=modified,
    )


@pytest.mark.parametrize(
    "azimuth,altitude",
    CAMERA_ANGLES,
)
@pytest.mark.parametrize(
    "diameter",
    (0.50, 0.55, 0.57),
)
def test_valid_celestial_reconstruction(
    azimuth,
    altitude,
    diameter,
):

    frame = create_camera_frame(
        np.zeros(3, dtype=np.float64),
        azimuth,
        altitude,
    )

    disk = CelestialDisk(
        azimuth_deg=3.0,
        altitude_deg=2.0,
        angular_diameter_deg=diameter,
    )

    first = project_celestial_disk(
        frame,
        disk,
    )

    second = project_celestial_disk(
        frame,
        disk,
    )

    assert first.boundary_count == 2048
    assert second.boundary_count == 2048

    verify_celestial_projection_integrity(
        celestial_projection=first,
        reconstructed_celestial=second,
    )


@pytest.mark.parametrize(
    "field_name",
    (
        "area",
        "bounds",
        "angular_diameter_deg",
        "minimum_forward_depth",
        "boundary_count",
        "approximate",
    ),
)
def test_incorrect_celestial_metadata(
    celestial_scene,
    field_name,
):

    celestial, _ = celestial_scene

    original = getattr(
        celestial,
        field_name,
    )

    if field_name == "bounds":

        value = (0.0, 0.0, 1.0, 1.0)

    elif field_name == "approximate":

        value = not original

    elif field_name == "boundary_count":

        value = original // 2

    else:

        value = original * 0.5

    reject_celestial(
        celestial_scene,
        f"CelestialProjection.{field_name}",
        **{field_name: value},
    )


@pytest.mark.parametrize(
    "field_name",
    ("center", "boundary"),
)
def test_incorrect_celestial_coordinates(
    celestial_scene,
    field_name,
):

    celestial, _ = celestial_scene

    reject_celestial(
        celestial_scene,
        f"CelestialProjection.{field_name}",
        **{
            field_name: modified_array(
                getattr(
                    celestial,
                    field_name,
                )
            ),
        },
    )


def test_incorrect_celestial_geometry(
    celestial_scene,
):

    celestial, _ = celestial_scene

    reject_celestial(
        celestial_scene,
        "CelestialProjection.geometry",
        geometry=translate(
            celestial.geometry,
            xoff=0.001,
        ),
    )


def test_landmark_verification_is_non_mutating(
    scene,
):

    landmark = scene["landmark"]
    silhouette = scene["silhouette"]
    prepared = scene["prepared_geometry"]

    arrays = (
        landmark.vertices,
        landmark.faces,
        landmark.bounds_min,
        landmark.bounds_max,
        prepared.opening_areas,
        prepared.segment_starts,
        prepared.segment_vectors,
        prepared.segment_squared_lengths,
    )

    snapshots = [
        (
            array.copy(),
            array.dtype,
            array.shape,
            array.flags.writeable,
        )
        for array in arrays
    ]

    geometries = (
        silhouette.geometry,
        prepared.geometry,
        prepared.boundary,
        prepared.openings,
        prepared.filled_geometry,
        *prepared.opening_components,
        *prepared.opening_boundaries,
    )

    geometry_snapshots = [
        geometry.wkb
        for geometry in geometries
    ]

    verify_landmark_projection_integrity(
        **scene
    )

    reject_landmark(
        scene,
        "PreparedLandmarkGeometry.area",
        prepared_geometry=replace(
            prepared,
            area=prepared.area * 1.1,
        ),
    )

    verify_landmark_projection_integrity(
        **scene
    )

    for array, snapshot in zip(
        arrays,
        snapshots,
    ):

        values, dtype, shape, writable = snapshot

        assert np.array_equal(
            array,
            values,
        )

        assert array.dtype == dtype
        assert array.shape == shape
        assert array.flags.writeable == writable

    assert [
        geometry.wkb
        for geometry in geometries
    ] == geometry_snapshots


def test_celestial_verification_is_non_mutating(
    celestial_scene,
):

    first, second = celestial_scene

    center = first.center.copy()
    boundary = first.boundary.copy()
    geometry = first.geometry.wkb

    verify_celestial_projection_integrity(
        celestial_projection=first,
        reconstructed_celestial=second,
    )

    reject_celestial(
        celestial_scene,
        "CelestialProjection.area",
        area=first.area * 1.1,
    )

    verify_celestial_projection_integrity(
        celestial_projection=first,
        reconstructed_celestial=second,
    )

    assert np.array_equal(
        first.center,
        center,
    )

    assert np.array_equal(
        first.boundary,
        boundary,
    )

    assert first.geometry.wkb == geometry
    assert not first.center.flags.writeable
    assert not first.boundary.flags.writeable
