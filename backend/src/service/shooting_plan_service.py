"""Join ranked shooting rows to travel estimates, once per location."""
from datetime import timedelta, timezone

from src.dto.shooting_plan_dto import PlanQuery, PlanResponse
from src.model.routing import GeoPoint
from src.service.plan_reasons import explain_plan
from src.service.routing_service import reuse_plan_routes


@reuse_plan_routes()
def build_plan(query: PlanQuery, ranked, routing) -> PlanResponse:
    departure = query.departure_at_utc.astimezone(timezone.utc)
    deadline = query.shooting.datetime_value.astimezone(timezone.utc) - timedelta(
        seconds=query.setup_seconds
    )
    origin = GeoPoint(**query.origin.model_dump())
    rows = ranked["results"]
    checked = {}
    results = []
    late = missing = 0
    min_delay = None
    truncated = ranked["eligible_count"] > len(rows)
    for row in rows:
        candidate = row["candidate"]
        point = GeoPoint(candidate["latitude"], candidate["longitude"])
        if point not in checked:
            if len(checked) >= query.max_locations:
                truncated = True
                continue
            options = routing.search(origin=origin, destination=point,
                                     departure_at_utc=departure, route_limit=1)
            route = options.best_route
            checked[point] = None
            if route is None:
                missing += 1
                continue
            slack = deadline - route.estimated_arrival_at_utc
            if slack < timedelta(0):
                late += 1
                delay = -slack.total_seconds()
                if min_delay is None or delay < min_delay:
                    min_delay = delay
                continue
            checked[point] = dict(route=route, slack_seconds=slack.total_seconds(),
                                  latest_departure_utc=departure + slack,
                                  partial=options.partial)
        if checked[point] is not None:
            results.append(dict(shooting=row, **checked[point]))
    results.sort(key=lambda item: (-item["shooting"]["score"]["total_score"],
                                   item["route"].estimated_duration_seconds))
    plan = PlanResponse(arrival_deadline_utc=deadline, checked_locations=len(checked),
                        too_late=late, no_route=missing, truncated=truncated, results=results)
    explain_plan(plan.results)
    if not results:
        if not checked:
            plan.empty_reason = "no_candidates"
        elif late and missing:
            plan.empty_reason = "mixed"
        else:
            plan.empty_reason = "too_late" if late else "no_route"
        plan.min_delay_seconds = min_delay
    return plan
