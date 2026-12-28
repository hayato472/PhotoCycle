export type CelestialBody = "sun" | "moon";

export type AstronomyObserver = {
  latitude: number;
  longitude: number;
  ellipsoid_height_m: number;
};

export type AstronomyPositionRequest = {
  body: CelestialBody;
  observer: AstronomyObserver;
  datetime_value: string;
};

export type AstronomyPosition = {
  body: CelestialBody;
  observer: AstronomyObserver;
  datetime_utc: string;
  azimuth_deg: number;
  altitude_deg: number;
  distance_km: number;
  angular_diameter_deg: number;
  phase_angle_deg: number | null;
  illumination_percent: number | null;
  refraction_applied: boolean;
  above_geometric_horizon: boolean | null;
};

export async function getAstronomyPosition(
  request: AstronomyPositionRequest,
  signal?: AbortSignal,
): Promise<AstronomyPosition> {
  const response = await fetch(
    "/api/astronomy/position",
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(request),
      signal,
    },
  );

  if (!response.ok) {
    const detail = await response.text();

    throw new Error(
      `Astronomy API error (${response.status}): ${detail}`,
    );
  }

  return await response.json() as AstronomyPosition;
}

export async function getCelestialPositions(
  observer: AstronomyObserver,
  datetime: string,
  signal?: AbortSignal,
): Promise<{
  sun: AstronomyPosition;
  moon: AstronomyPosition;
}> {
  const [sun, moon] = await Promise.all([
    getAstronomyPosition(
      {
        body: "sun",
        observer,
        datetime_value: datetime,
      },
      signal,
    ),
    getAstronomyPosition(
      {
        body: "moon",
        observer,
        datetime_value: datetime,
      },
      signal,
    ),
  ]);

  return { sun, moon };
}