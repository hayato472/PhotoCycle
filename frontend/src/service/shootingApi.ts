// Backend contract: docs/shooting_search_api.md and shooting_time_search.md.
export type Body = "sun" | "moon";
export type Coordinates = { latitude: number; longitude: number };
export type ShotEvaluation = {
  candidate: Coordinates & { candidate_id: string; name: string | null; category: string; ellipsoid_height_m: number };
  landmark: { landmark_id: string; name: string };
  body: Body;
  datetime_utc: string;
  composition: { composition_type: "top" | "side" | "overlap" | "below" };
  camera: { azimuth_deg: number; altitude_deg: number; ellipsoid_height_m: number; azimuth_reference: string };
  score: { total_score: number; eligible: boolean; weather_available: boolean };
  access_verified?: boolean;
};
export type SearchConditions = {
  date?: string; time?: string; targetBody?: Body | "auto";
  startLocation?: Coordinates | null; locationName?: string; prepTime?: number;
  cycle?: boolean; train?: boolean;
};
async function request<T>(path: string, signal: AbortSignal, body?: object): Promise<T> {
  const response = await fetch("/api/shooting/" + path, {
    signal, ...(body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {}),
  });
  if (!response.ok) throw new Error("撮影検索API (" + path + "): HTTP " + response.status);
  return await response.json() as T;
}
export async function assertShootingReady(signal: AbortSignal) {
  const status = await request<{ ready: boolean }>("status", signal);
  if (!status.ready) throw new Error("撮影検索サービスの準備が完了していません。バックエンドの候補地点・3Dモデル・標高データを確認してください。");
}
export function searchShots(origin: Coordinates, body: Body, datetime: string, signal: AbortSignal) {
  return request<{ results: ShotEvaluation[]; search_truncated: boolean }>("search", signal, {
    latitude: origin.latitude, longitude: origin.longitude, body, datetime_value: datetime,
    radius_m: 2000, limit: 15, quality: "standard", include_terrain: false, include_framing: false,
  });
}
export function sampleShot(pair: ShotEvaluation, start: string, end: string, signal: AbortSignal) {
  return request<{ samples: ShotEvaluation[] }>("windows", signal, {
    candidate_id: pair.candidate.candidate_id, landmark_id: pair.landmark.landmark_id, body: pair.body,
    start_datetime: start, end_datetime: end, step_minutes: 5, min_score: 0, quality: "standard",
    include_terrain: false, include_weather: true, include_samples: true,
  });
}
