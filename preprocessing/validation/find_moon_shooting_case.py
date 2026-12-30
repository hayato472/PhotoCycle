"""月の撮影可能時間帯が存在する検証条件を探索する。"""

import json

from datetime import datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from src.main import app

from benchmark_shooting_time_search import (
    CANDIDATE_ID,
    LANDMARK_ID,
)


URL = "/api/shooting/windows"

START = datetime.fromisoformat(
    "2026-12-29T00:00:00+09:00"
)

OUTPUT = Path(
    "data/cache/performance/time_search/"
    "moon_positive/case.json"
)


def main():

    selected = None

    with TestClient(app) as client:

        assert app.state.shooting_service.is_ready

        for day in range(7):

            start = START + timedelta(days=day)

            payload = {
                "candidate_id": CANDIDATE_ID,
                "landmark_id": LANDMARK_ID,
                "body": "moon",
                "start_datetime": start.isoformat(),
                "end_datetime": (
                    start + timedelta(days=1)
                ).isoformat(),
                "step_minutes": 5,
                "min_score": 0.0,
                "quality": "standard",
                "include_terrain": False,
                "include_weather": False,
                "include_samples": False,
            }

            response = client.post(
                URL,
                json=payload,
            )

            assert response.status_code == 200, (
                response.text
            )

            result = response.json()

            print(
                f"date={start.date()} "
                f"windows={result['window_count']} "
                f"matching={result['matching_sample_count']} "
                f"best_score={result['best_score']}",
                flush=True,
            )

            if result["window_count"] == 0:
                continue

            best = datetime.fromisoformat(
                result["best_datetime_utc"]
            )

            detailed_start = (
                best - timedelta(minutes=90)
            )

            detailed_payload = dict(
                payload,
                start_datetime=(
                    detailed_start.isoformat()
                ),
                end_datetime=(
                    detailed_start
                    + timedelta(minutes=180)
                ).isoformat(),
                step_minutes=1,
                include_samples=True,
            )

            detailed_response = client.post(
                URL,
                json=detailed_payload,
            )

            assert detailed_response.status_code == 200

            detailed = detailed_response.json()

            if detailed["matching_sample_count"] == 0:
                continue

            selected = {
                "payload": detailed_payload,
                "window_count": detailed["window_count"],
                "matching_sample_count": (
                    detailed["matching_sample_count"]
                ),
                "best_score": detailed["best_score"],
                "best_datetime_utc": (
                    detailed["best_datetime_utc"]
                ),
            }

            break

    if selected is None:

        print("No positive moon case found.")
        return

    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT.write_text(
        json.dumps(
            selected,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print("\n=== Selected moon case ===")

    print(
        json.dumps(
            selected,
            ensure_ascii=False,
            indent=2,
        )
    )

    print(f"\nSaved: {OUTPUT}")


if __name__ == "__main__":
    main()
