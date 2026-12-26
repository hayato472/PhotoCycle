
"""Experimental projection of disk samples into 3D directions."""

from dataclasses import dataclass

import numpy as np

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)

from .sampling_candidates import (
    FloatArray,
    SamplingResult,
)

from .solid_angle import (
    equal_solid_angle_coordinates,
    spherical_cap_solid_angle,
)


@dataclass(frozen=True, slots=True, eq=False, init=False)
class ProjectedSamples:
    """Equal-solid-angle samples projected into 3D space.

    Directions use the same coordinate frame as CelestialDisk.
    Sample order and original quadrature weights are preserved.
    """

    disk: CelestialDisk
    sampling: SamplingResult
    corrected_coordinates: FloatArray
    directions: FloatArray
    solid_angle_sr: float

    def __init__(
        self,
        disk: CelestialDisk,
        sampling: SamplingResult,
    ) -> None:
        """Project and validate the supplied disk samples."""

        if not isinstance(disk, CelestialDisk):
            raise ValueError(
                "disk must be a CelestialDisk."
            )

        if not isinstance(sampling, SamplingResult):
            raise ValueError(
                "sampling must be a SamplingResult."
            )

        corrected = equal_solid_angle_coordinates(
            sampling.coordinates,
            disk.angular_diameter_deg,
        )

        directions = disk.directions_at(corrected)

        count = sampling.actual_count

        if corrected.shape != (count, 2):
            raise RuntimeError(
                "Unexpected corrected coordinate shape."
            )

        if directions.shape != (count, 3):
            raise RuntimeError(
                "Unexpected direction array shape."
            )

        if not np.all(np.isfinite(directions)):
            raise RuntimeError(
                "Non-finite direction vectors."
            )

        norms = np.linalg.norm(
            directions,
            axis=1,
        )

        if not np.allclose(
            norms,
            1.0,
            rtol=0.0,
            atol=1e-12,
        ):
            raise RuntimeError(
                "Direction vectors must have unit length."
            )

        solid_angle = spherical_cap_solid_angle(
            disk.angular_diameter_deg
        )

        corrected.setflags(write=False)
        directions.setflags(write=False)

        object.__setattr__(self, "disk", disk)
        object.__setattr__(self, "sampling", sampling)

        object.__setattr__(
            self,
            "corrected_coordinates",
            corrected,
        )

        object.__setattr__(
            self,
            "directions",
            directions,
        )

        object.__setattr__(
            self,
            "solid_angle_sr",
            solid_angle,
        )

    @property
    def actual_count(self) -> int:
        """Return the number of projected samples."""

        return self.sampling.actual_count

    @property
    def requested_count(self) -> int:
        """Return the originally requested sample count."""

        return self.sampling.requested_count

    @property
    def weights(self) -> FloatArray:
        """Return the original normalized sample weights."""

        return self.sampling.weights


def project_disk_samples(
    disk: CelestialDisk,
    sampling: SamplingResult,
) -> ProjectedSamples:
    """Project unit-disk samples into 3D unit directions."""

    return ProjectedSamples(
        disk=disk,
        sampling=sampling,
    )
