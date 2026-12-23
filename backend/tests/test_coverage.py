import pytest

from src.utils.coverage import MeshCoverage


@pytest.fixture
def coverage():

    return MeshCoverage(
        available_meshes=(
            "53391540",
            "53391541"
        ),
        missing_meshes=(
            "53391552",
        )
    )


def test_mesh_code(coverage):

    mesh_code = coverage.get_mesh_code(
        35.4549,
        139.6314
    )

    assert mesh_code == "53391540"


def test_inside_coverage(coverage):

    assert coverage.contains(
        35.4549,
        139.6314
    )


def test_outside_coverage(coverage):

    assert not coverage.contains(
        35.6812,
        139.7671
    )


def test_outside_mesh_code(coverage):

    mesh_code = coverage.get_mesh_code(
        35.6812,
        139.7671
    )

    assert mesh_code == "53394611"


def test_overlapping_mesh_codes():

    with pytest.raises(ValueError):

        MeshCoverage(
            available_meshes=("53391540",),
            missing_meshes=("53391540",)
        )


@pytest.mark.parametrize(
    "latitude,longitude",
    [
        (-1.0, 139.0),
        (91.0, 139.0),
        (35.0, 99.0),
        (35.0, 180.0),
        (float("nan"), 139.0),
        (35.0, float("inf"))
    ]
)
def test_invalid_mesh_coordinates(
    coverage,
    latitude,
    longitude
):

    with pytest.raises(ValueError):

        coverage.get_mesh_code(
            latitude,
            longitude
        )