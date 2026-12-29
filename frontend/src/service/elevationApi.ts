type ObserverElevationResponse = {
  available: boolean;
  eye_height_m: number;
  orthometric_height_m: number | null;
  ellipsoid_height_m: number | null;
  geoid_height_m: number | null;
  ground: {
    available: boolean;
    ground_elevation_m: number | null;
    source: string | null;
    status: string;
  };
};

const heightCache = new Map<string, number>();

export async function getObserverHeight(
  latitude: number,
  longitude: number,
  eyeHeight: number,
  signal?: AbortSignal,
): Promise<number | null> {
  if (signal?.aborted) return null;

  const key = [
    latitude,
    longitude,
    eyeHeight,
  ].join(":");

  const cached = heightCache.get(key);

  if (cached !== undefined) {
    return cached;
  }

  const controller = new AbortController();

  const abort = () => controller.abort();

  signal?.addEventListener("abort", abort, {
    once: true,
  });

  const timer = setTimeout(abort, 5000);

  try {
    const response = await fetch(
      "/api/elevation/observer",
      {
        method: "POST",

        headers: {
          "Content-Type": "application/json",
        },

        body: JSON.stringify({
          latitude,
          longitude,
          eye_height_m: eyeHeight,
          interpolation: "bilinear",
        }),

        signal: controller.signal,
      },
    );

    if (!response.ok) {
      throw new Error(
        `Elevation API error: ${response.status}`,
      );
    }

    const data =
      await response.json() as ObserverElevationResponse;

    const height = data.ellipsoid_height_m;

    if (
      !data.available ||
      typeof height !== "number" ||
      !Number.isFinite(height)
    ) {
      return null;
    }

    heightCache.set(key, height);

    if (heightCache.size > 128) {
      const oldest = heightCache.keys().next();

      if (!oldest.done) {
        heightCache.delete(oldest.value);
      }
    }

    console.info("[Elevation]", {
      latitude,
      longitude,
      ground: data.ground.ground_elevation_m,
      eyeHeight,
      ellipsoidHeight: height,
      source: data.ground.source,
    });

    return height;

  } catch (error) {
    if (!signal?.aborted) {
      console.warn("[Elevation]", error);
    }

    return null;

  } finally {
    clearTimeout(timer);

    signal?.removeEventListener(
      "abort",
      abort,
    );
  }
}
