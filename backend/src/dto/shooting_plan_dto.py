"""Time-constrained shooting plans."""
from datetime import timezone
from typing import Any

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from src.dto.routing_dto import PointInput, RouteView
from src.dto.shooting_dto import ShootingSearchRequest


class PlanQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    origin: PointInput
    departure_at_utc: AwareDatetime
    shooting: ShootingSearchRequest
    setup_seconds: int = Field(default=300, ge=0, le=3600, strict=True)
    max_locations: int = Field(default=5, ge=1, le=10, strict=True)

    @model_validator(mode="after")
    def check_times(self):
        try:
            start = self.departure_at_utc.astimezone(timezone.utc)
            end = self.shooting.datetime_value.astimezone(timezone.utc)
        except OverflowError as exc:
            raise ValueError("Time outside UTC range") from exc
        if (end - start).total_seconds() < self.setup_seconds:
            raise ValueError("Departure leaves insufficient time for setup")
        return self


class PlanItem(BaseModel):
    shooting: dict[str, Any]
    route: RouteView
    slack_seconds: float
    latest_departure_utc: AwareDatetime
    partial: bool


class PlanResponse(BaseModel):
    arrival_deadline_utc: AwareDatetime
    checked_locations: int
    too_late: int
    no_route: int
    truncated: bool
    results: list[PlanItem]
