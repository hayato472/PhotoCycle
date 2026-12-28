
export type WeatherData = {
  datetime_utc: string;
  temperature_2m: number | null;
  cloud_cover: number | null;
  cloud_cover_low: number | null;
  cloud_cover_mid: number | null;
  cloud_cover_high: number | null;
  visibility: number | null;
  precipitation: number | null;
  precipitation_probability: number | null;
  shortwave_radiation: number | null;
  direct_normal_irradiance: number | null;
  wind_speed_10m: number | null;
  wind_gusts_10m: number | null;
  weather_code: number | null;
};

export type WeatherResponse = {
  requested_datetime_utc: string;
  weather: WeatherData;
  forecast_latitude: number;
  forecast_longitude: number;
  model_latitude: number;
  model_longitude: number;
  fetched_at_utc: string;
  stale: boolean;
  provider: string;
  spatially_approximated: boolean;
  temporal_method: string;
  visibility_confirmed: boolean;
};

export async function getWeatherAt(
  datetime: string,
  signal?: AbortSignal,
): Promise<WeatherResponse> {
  const response = await fetch("/api/weather/at", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      datetime_value: datetime,
    }),
    signal,
  });

  if (!response.ok) {
    const detail = await response.text();

    throw new Error(
      `Weather API error (${response.status}): ${detail}`,
    );
  }

  return (await response.json()) as WeatherResponse;
}
