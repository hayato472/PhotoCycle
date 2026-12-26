from src.repository.candidate_repository import (
    CandidateRepository,
)

from src.model.shooting_candidate import (
    CandidateCategory,
    NearbyCandidate,
    ShootingCandidate,
)


class CandidateService:

    def __init__(
        self,
        repository: CandidateRepository,
    ):
        self.repository = repository

    @property
    def is_ready(self) -> bool:
        return self.repository.is_loaded

    @property
    def count(self) -> int:
        return self.repository.count

    def get_candidate(
        self,
        candidate_id: str,
    ) -> ShootingCandidate | None:

        return self.repository.get_by_id(
            candidate_id
        )

    def search_nearby(
        self,
        latitude: float,
        longitude: float,
        radius_m: float = 1000.0,
        limit: int = 100,
        categories: set[CandidateCategory] | None = None,
    ) -> list[NearbyCandidate]:

        return self.repository.search_nearby(
            latitude=latitude,
            longitude=longitude,
            radius_m=radius_m,
            limit=limit,
            categories=categories,
        )
