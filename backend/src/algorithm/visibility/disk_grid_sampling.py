"""Regular equal-solid-angle grid sampling for celestial disks."""

import math

from dataclasses import dataclass
from numbers import Integral

import numpy as np
from numpy.typing import NDArray

from src.algorithm.visibility.celestial_disk import CelestialDisk


SUPPORTED_RESOLUTIONS = (16, 32, 64, 128)
DEFAULT_RESOLUTION = 64

FloatArray = NDArray[np.float64]


def validate_resolution(resolution: int) -> int:
    """Validate a supported square grid resolution."""

    if isinstance(resolution, (bool, np.bool_)):
        raise ValueError("Resolution must be an integer.")

    if not isinstance(resolution, Integral):
        raise ValueError("Resolution must be an integer.")

    resolution = int(resolution)

    if resolution not in SUPPORTED_RESOLUTIONS:
        raise ValueError(
            f"Resolution must be one of "
            f"{SUPPORTED_RESOLUTIONS}."
        )

    return resolution


@dataclass(frozen=True, slots=True, eq=False, init=False)
class DiskGridSamples:
    """Regular cell-center samples in equal-solid-angle coordinates.

    Rows increase downward.
    Columns increase toward the disk's horizontal basis.

    Only cell centers inside the unit disk are sampled.
    """

    disk: CelestialDisk
    resolution: int
    inside_mask: NDArray[np.bool_]
    row_indices: NDArray[np.int64]
    column_indices: NDArray[np.int64]
    coordinates: FloatArray
    corrected_coordinates: FloatArray
    directions: FloatArray
    weights: FloatArray
    solid_angle_sr: float

    def __init__(
        self,
        disk: CelestialDisk,
        resolution: int = DEFAULT_RESOLUTION,
    ) -> None:

        if not isinstance(disk, CelestialDisk):
            raise ValueError("disk must be a CelestialDisk.")

        size = validate_resolution(resolution)

        # Cell-center coordinates in [-1, 1].
        axis = (
            2.0
            * (np.arange(size, dtype=np.float64) + 0.5)
            / size
            - 1.0
        )

        u, v = np.meshgrid(
            axis,
            -axis,
            indexing="xy",
        )

        # Keep only centers inside the unit disk.
        inside_mask = (u**2 + v**2) <= 1.0

        row_indices, column_indices = np.nonzero(
            inside_mask
        )

        row_indices = row_indices.astype(
            np.int64, copy=False
        )

        column_indices = column_indices.astype(
            np.int64, copy=False
        )

        coordinates = np.column_stack(
            (
                u[inside_mask],
                v[inside_mask],
            )
        )

        count = len(coordinates)

        if count == 0:
            raise RuntimeError("Empty disk sampling grid.")

        # Equal-solid-angle radial correction.
        rho = disk.angular_radius_rad
        half_sine = math.sin(rho * 0.5)

        solid_angle = (
            4.0 * math.pi * half_sine**2
        )

        if (
            not math.isfinite(solid_angle)
            or solid_angle <= 0.0
        ):
            raise ValueError(
                "Disk solid angle cannot be represented."
            )

        radii = np.linalg.norm(
            coordinates,
            axis=1,
        )

        if rho <= 1e-8:
            corrected = coordinates.copy()

        else:
            theta = 2.0 * np.arcsin(
                np.clip(
                    radii * half_sine,
                    0.0,
                    1.0,
                )
            )

            corrected_radii = theta / rho

            scales = np.ones_like(radii)

            np.divide(
                corrected_radii,
                radii,
                out=scales,
                where=radii > 0.0,
            )

            corrected = (
                coordinates * scales[:, None]
            )

        # Reuse the existing validated disk model.
        directions = disk.directions_at(corrected)

        if directions.shape != (count, 3):
            raise RuntimeError(
                "Unexpected direction array shape."
            )

        if not np.isfinite(directions).all():
            raise RuntimeError(
                "Generated directions must be finite."
            )

        if not np.allclose(
            np.linalg.norm(directions, axis=1),
            1.0,
            rtol=0.0,
            atol=1e-12,
        ):
            raise RuntimeError(
                "Generated directions must be unit vectors."
            )

        # Equal weights approximate integration over the disk.
        weights = np.full(
            count,
            1.0 / count,
            dtype=np.float64,
        )

        arrays = {
            "inside_mask": inside_mask,
            "row_indices": row_indices,
            "column_indices": column_indices,
            "coordinates": coordinates,
            "corrected_coordinates": corrected,
            "directions": directions,
            "weights": weights,
        }

        for name, array in arrays.items():
            array.setflags(write=False)
            object.__setattr__(self, name, array)

        object.__setattr__(self, "disk", disk)

        object.__setattr__(
            self, "resolution", size
        )

        object.__setattr__(
            self, "solid_angle_sr", solid_angle
        )

    @property
    def sample_count(self) -> int:
        """Number of sampled cells inside the disk."""

        return len(self.coordinates)

    @property
    def actual_count(self) -> int:
        return self.sample_count

    @property
    def grid_shape(self) -> tuple[int, int]:
        return (self.resolution, self.resolution)


def sample_disk_grid(
    disk: CelestialDisk,
    resolution: int = DEFAULT_RESOLUTION,
) -> DiskGridSamples:
    """Generate a regular celestial disk sampling grid."""

    return DiskGridSamples(
        disk=disk,
        resolution=resolution,
    )
