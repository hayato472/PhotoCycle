import { coverageText } from "../utils/skyCoverage.ts";
import { previewFrames } from "../utils/previewFrame.ts";
import type { Plan } from "../mocks/mockPlans";

type Point = { latitude: number; longitude: number };
type Body = "sun" | "moon";
type Query = {
  targetBody: Body | "auto";
  startLocation: Point;
  date: string; time: string; shotDate: string; shotTime: string;
  cycle: boolean; prepTime: number;
};
type Station = { station: { information: { name: string } } };
type Route = {
  mode: string;
  estimated_duration_seconds: number;
  estimated_distance_m: number;
  estimated_arrival_at_utc: string;
  rental_station?: Station | null;
  return_station?: Station | null;
  segments: { mode: string; origin: Point; destination: Point; network_path: Point[] }[];
};
type Result = {
  shooting: { candidate: Point; landmark: { name: string; lod?: number | null; geometry_source?: string };
    celestial_visibility?: Parameters<typeof coverageText>[0];
    terrain_checked?: boolean;
    camera?: Parameters<typeof previewFrames>[0];
    composition?: Parameters<typeof previewFrames>[1]; score: { total_score: number } };
  route: Route;
  partial: boolean;
};
type Reply = { results: Result[]; truncated: boolean; too_late: number; no_route: number };

export function jst(date = Date.now()) {
  return new Date(date + 9 * 3600000).toISOString().slice(0, 16);
}

async function post<T>(path: string, payload: unknown, signal: AbortSignal): Promise<T> {
  const response = await fetch("/api/" + path, {
    method: "POST", signal, headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (response.status === 422) throw Error("出発地点と日時を確認してください。");
  if (response.status === 503) throw Error("撮影・経路データを取得できませんでした。時間をおいて再試行してください。");
  if (!response.ok) throw Error("検索に失敗しました（HTTP " + response.status + "）");
  if (!response.headers.get("content-type")?.includes("application/json"))
    throw Error("接続を確認し、必要なら再ログインしてください。");
  return response.json();
}

export async function searchPlans(q: Query, signal: AbortSignal) {
  if (!q?.startLocation) throw Error("横浜エリアの出発地点を選択してください。");
  const { latitude, longitude } = q.startLocation;
  if (!(latitude >= 35.435 && latitude <= 35.475 && longitude >= 139.615 && longitude <= 139.665))
    throw Error("出発地点が経路探索範囲外です。横浜・みなとみらい周辺を地図から選択してください。");
  const origin = { latitude, longitude };
  const departure_at_utc = q.date + "T" + q.time + ":00+09:00";
  const shot = q.shotDate + "T" + q.shotTime + ":00+09:00";
  const offset = (Date.parse(shot) - Date.parse(departure_at_utc)) / 60000;
  if (!Number.isFinite(offset) || offset <= q.prepTime)
    throw Error("撮影日時は出発後、移動と準備の時間を確保して指定してください。");
  const bodies: Body[] = q.targetBody === "auto" ? ["sun","moon"] : [q.targetBody];
  const plans: Plan[] = [];
  let truncated = false, late = 0, missing = 0;
  for (const body of bodies) {
    const data = await post<Reply>("shooting/plan", {
      origin, departure_at_utc, setup_seconds: q.prepTime * 60, max_locations: 5,
      shooting: { body, datetime_value: shot, latitude: 35.45, longitude: 139.635,
        radius_m: 2000, quality: "fast", limit: 10 },
    }, signal);
    truncated ||= data.truncated;
    late += data.too_late;
    missing += data.no_route;
    const walks = new Map<string, Route | null>();
    for (const { shooting, route: best, partial } of data.results) {
      const c = shooting.candidate;
      let route = best;
      if (!q.cycle && best.mode === "bikeshare") {
        const destination = { latitude: c.latitude, longitude: c.longitude };
        const key = JSON.stringify(destination);
        if (!walks.has(key)) {
          const res = await post<{walking_route: Route | null}>("routing/search",
            {origin, destination, departure_at_utc, route_limit: 1}, signal);
          walks.set(key, res.walking_route);
        }
        const walk = walks.get(key);
        if (!walk || walk.mode !== "walk") { missing++; continue; }
        route = walk;
      }
      const slack = (Date.parse(shot) - Date.parse(route.estimated_arrival_at_utc)) / 1000 - q.prepTime * 60;
      if (!Number.isFinite(slack)) throw Error("到着時刻を確認できませんでした。");
      if (slack < 0) { late++; continue; }
      const id = "live-" + body + "-" + plans.length;
      const name = shooting.landmark.name;
      const score = shooting.score.total_score;
      const bike = route.mode === "bikeshare";
      const stations = bike ? [route.rental_station?.station.information.name,
        route.return_station?.station.information.name].filter(Boolean).join(" → ") : "";
      const distance = Math.round(route.estimated_distance_m);
      const arrival = jst(Date.parse(route.estimated_arrival_at_utc)).slice(11);
      const description = [score.toFixed(1) + "点", distance + " m", arrival + " 到着予定",
        "準備後の余裕 " + Math.floor(slack/60) + "分", stations,
        partial ? "一部の経路情報を取得できませんでした" : ""].filter(Boolean).join(" ｜ ");
      plans.push({
        id, body, score, title: name + " ・ " + (body === "sun" ? "太陽" : "月"),
        description, distance, arrival, stations,
        coverage: coverageText(shooting.celestial_visibility),
        terrainChecked: shooting.terrain_checked === true,
        transport: bike ? "徒歩＋シェアサイクル" : "徒歩",
        duration: Math.ceil(route.estimated_duration_seconds / 60),
        stops: [{ id, name, latitude: c.latitude, longitude: c.longitude, arrivalOffset: offset,
          preview: previewFrames(shooting.camera, shooting.composition),
          modelLod: shooting.landmark.lod, modelSource: shooting.landmark.geometry_source,
          composition: "指定なし", shootingMinutes: 0, reason: description }],
        legs: [], paths: route.segments.map(s => ({
          bike: s.mode === "bike",
          points: [s.origin, ...s.network_path, s.destination].map(p =>
            [p.longitude,p.latitude] as [number,number]),
        })),
      });
    }
  }
  plans.sort((a,b) => (b.score ?? 0) - (a.score ?? 0) || a.duration - b.duration);
  if (!plans.length) throw Error(late ? "準備までに間に合う候補がありません。出発を早めてください。"
    : missing ? "経路が見つかりません。出発地点を変更してください。"
    : "撮影候補がありません。天体や撮影日時を変更してください。");
  return { ...q, plans, truncated };
}
