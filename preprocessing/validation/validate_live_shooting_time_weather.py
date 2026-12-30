"""実際の気象APIと撮影時間帯検索の接続検証。"""

import json

from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from fastapi.encoders import jsonable_encoder

from src.main import app

from src.client.open_meteo_client import (
    WeatherProviderError,
)

from validate_shooting_time_api import (
    make_payload,
    post,
    assert_equivalent,
)

from validate_shooting_time_weather import (
    assert_weather_scores,
)


OUTPUT = Path(
    "data/cache/performance/time_search/"
    "weather/live_results.json"
)


def main():

    with TestClient(app) as client:

        shooting = app.state.shooting_service
        weather = shooting.weather

        assert shooting.is_ready
        assert weather is not None

        with patch.object(
            weather.client,
            "fetch_forecast",
            wraps=weather.client.fetch_forecast,
        ) as fetch:

            try:

                forecast, stale = weather.get_forecast()

            except WeatherProviderError as exc:

                print(
                    "W07: INCONCLUSIVE "
                    f"provider unavailable: {exc}"
                )

                return 2

            assert len(forecast.hourly) > 0

            first = forecast.hourly[0].datetime_utc
            last = forecast.hourly[-1].datetime_utc

            print("Provider:", forecast.provider)
            print("Forecast start:", first)
            print("Forecast end:", last)
            print("Hourly records:", len(forecast.hourly))
            print("Stale:", stale)

            assert not stale

            # 予報期間内の14時（日本時間）を選択。
            jst = timezone(timedelta(hours=9))

            now = datetime.now(jst)

            start = now.replace(
                hour=14,
                minute=0,
                second=0,
                microsecond=0,
            )

            if start < now:
                start += timedelta(days=1)

            start = start.astimezone(timezone.utc)

            assert first <= start

            assert (
                start + timedelta(minutes=179)
                <= last
            )

            payload = make_payload(
                start=start,
                minutes=180,
                include_samples=True,
            )

            disabled = dict(
                payload,
                include_weather=False,
            )

            enabled = dict(
                payload,
                include_weather=True,
            )

            calls_before = fetch.call_count

            reference, disabled_ms = post(
                client,
                disabled,
            )

            assert (
                fetch.call_count == calls_before
            )

            assert (
                reference["weather_available_count"]
                == 0
            )

            actual, enabled_ms = post(
                client,
                enabled,
            )

            available = assert_weather_scores(
                reference,
                actual,
            )

            assert actual["evaluation_count"] == 180
            assert available > 0

            assert (
                fetch.call_count == calls_before
            )

            repeated, repeated_ms = post(
                client,
                enabled,
            )

            comparison = assert_equivalent(
                actual["samples"],
                repeated["samples"],
                "W07-repeat",
            )

            assert (
                fetch.call_count == calls_before
            )

            assert (
                actual["matching_sample_count"]
                == reference["matching_sample_count"]
            )

            report = {
                "id": "W07",
                "status": "PASS",
                "provider": forecast.provider,
                "forecast_start_utc": first,
                "forecast_end_utc": last,
                "hourly_records": len(forecast.hourly),
                "stale": stale,
                "search_start_utc": start,
                "evaluation_count": 180,
                "weather_available_count": available,
                "provider_calls": fetch.call_count,
                "disabled_ms": disabled_ms,
                "enabled_ms": enabled_ms,
                "repeated_ms": repeated_ms,
                "best_score_without_weather": (
                    reference["best_score"]
                ),
                "best_score_with_weather": (
                    actual["best_score"]
                ),
                "window_count": actual["window_count"],
                "matching_sample_count": (
                    actual["matching_sample_count"]
                ),
                "comparison": comparison,
            }

            OUTPUT.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            OUTPUT.write_text(
                json.dumps(
                    jsonable_encoder(report),
                    ensure_ascii=False,
                    indent=2,
                    allow_nan=False,
                ),
                encoding="utf-8",
            )

            print(
                json.dumps(
                    jsonable_encoder(report),
                    ensure_ascii=False,
                    indent=2,
                )
            )

            print(f"\nSaved: {OUTPUT}")
            print("W07: PASS")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
