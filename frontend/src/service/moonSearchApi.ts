import type {
  AstronomyObserver,
  AstronomyPosition,
} from "./astronomyApi";

export type MoonEvent = {
  event_type: "moonrise" | "moonset";
  datetime_utc: string;
  azimuth_deg: number;
  altitude_deg: number;
};

export type MoonDay = {
  positions: AstronomyPosition[];
  events: MoonEvent[];
};

export async function searchMoonDay(
  date: string,
  signal?: AbortSignal,
): Promise<MoonDay> {
  // 横浜みなとみらいの代表観測地点
  const observer: AstronomyObserver = {
    latitude: 35.4526,
    longitude: 139.6429,
    ellipsoid_height_m: 41.6,
  };

  const start = Date.parse(
    `${date}T00:00:00+09:00`
  );

  // 日本時間の0時から翌日0時まで5分間隔
  const datetimes = Array.from(
    { length: 289 },
    (_, i) =>
      new Date(
        start + i * 5 * 60_000
      ).toISOString(),
  );

  async function post<T>(
    path: string,
    body: object,
  ): Promise<T> {
    const response = await fetch(path, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(body),
      signal,
    });

    if (!response.ok) {
      throw new Error(
        `API error: ${response.status}`
      );
    }

    return await response.json() as T;
  }

  const [batch, summary] = await Promise.all([
    post<{ positions: AstronomyPosition[] }>(
      "/api/astronomy/positions",
      {
        body: "moon",
        observer,
        datetimes,
      },
    ),

    post<{ moon_events: MoonEvent[] }>(
      "/api/astronomy/daily-summary",
      {
        observer,
        local_date: date,
        timezone_name: "Asia/Tokyo",
      },
    ),
  ]);

  return {
    positions: batch.positions.sort(
      (a, b) =>
        Date.parse(a.datetime_utc) -
        Date.parse(b.datetime_utc),
    ),
    events: summary.moon_events,
  };
}
