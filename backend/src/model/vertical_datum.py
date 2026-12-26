"""Domain models for geoid and vertical datum conversion."""

from dataclasses import dataclass
from enum import Enum


class HeightReference(str, Enum):
    """Supported height reference types."""

    ELLIPSOID = "ellipsoid"
    ORTHOMETRIC = "orthometric"


@dataclass(frozen=True, slots=True)
class GeoidInfo:
    """Metadata describing a verified geoid grid."""

    dataset: str
    version: str
    provider: str

    filename: str
    size_bytes: int
    sha256: str

    geographic_crs: str
    vertical_crs: str
    compound_crs: str

    width: int
    height: int

    longitude_resolution_deg: float
    latitude_resolution_deg: float

    west: float
    south: float
    east: float
    north: float

    nodata: float
    valid_cells: int

    reported_standard_deviation_m: float

    @property
    def total_cells(self) -> int:
        return self.width * self.height

    @property
    def invalid_cells(self) -> int:
        return self.total_cells - self.valid_cells

    @property
    def valid_ratio(self) -> float:
        return self.valid_cells / self.total_cells


@dataclass(frozen=True, slots=True)
class HeightConversionResult:
    """Height conversion result at an observation point."""

    latitude: float
    longitude: float

    ellipsoid_height_m: float
    orthometric_height_m: float
    geoid_height_m: float

    input_reference: HeightReference

    geoid_model: str
    geoid_version: str

    geographic_crs: str
    vertical_crs: str