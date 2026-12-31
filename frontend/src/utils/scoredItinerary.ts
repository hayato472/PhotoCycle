import type { Plan, Stop, Composition } from "../mocks/mockPlans";
import {
  assertShootingReady, searchShots, sampleShot,
  type Body, type Coordinates, type ShotEvaluation, type SearchConditions,
} from "../service/shootingApi.ts";

export const HORIZON_MINUTES = 120;
const SHOOT_MINUTES = 5;
const MINUTE = 60_000;
const MAX_PAIRS = 8;
export const MAX_STOPS = 3;
const labels: Record<ShotEvaluation["composition"]["composition_type"], Composition> = {
  top: "真上", side: "横", overlap: "重なり", below: "下方",
};

export function validOrigin(p: Coordinates | null | undefined): p is Coordinates {
  return !!p && Number.isFinite(p.latitude) && Number.isFinite(p.longitude)
    && Math.abs(p.latitude) <= 90 && Math.abs(p.longitude) <= 180;
}
export function walkMinutes(a: Coordinates, b: Coordinates): number {
  const rad = Math.PI / 180;
  const x = Math.sin((b.latitude - a.latitude) * rad / 2) ** 2
    + Math.cos(a.latitude * rad) * Math.cos(b.latitude * rad)
    * Math.sin((b.longitude - a.longitude) * rad / 2) ** 2;
  return Math.ceil(6371000 * 2 * Math.asin(Math.sqrt(Math.min(1, x))) * 1.3 / 65);
}
function validShot(s: ShotEvaluation) {
  return s?.score?.eligible === true && Number.isFinite(s.score.total_score)
    && s.score.total_score >= 0 && s.score.total_score <= 100
    && validOrigin(s.candidate) && !!s.candidate.candidate_id && !!s.landmark?.landmark_id
    && Number.isFinite(Date.parse(s.datetime_utc)) && (s.body === "moon" || s.body === "sun");
}
const pairKey = (s: ShotEvaluation) => JSON.stringify([s.candidate.candidate_id, s.landmark.landmark_id, s.body]);
type Route = { shots: ShotEvaluation[]; arrivals: number[]; walks: number[]; waits: number[]; finish: number; sum: number; totalWalk: number; totalWait: number };
const utility = (r: Route) => r.sum - r.totalWalk * 0.8 - r.totalWait * 0.45;
const signature = (r: Route) => JSON.stringify(r.shots.map(pairKey));
const scheduledSignature = (r: Route) => JSON.stringify(r.shots.map(s => [pairKey(s), s.datetime_utc]));
export type Exclusions = { candidateIds?: string[]; landmarkIds?: string[] };
const excluded = (s: ShotEvaluation, omit: Exclusions) =>
  !!omit.candidateIds?.includes(s.candidate.candidate_id) || !!omit.landmarkIds?.includes(s.landmark.landmark_id);

export function buildScoredPlans(samples: ShotEvaluation[], origin: Coordinates & { name: string }, start: number,
  prep: number, omit: Exclusions = {}, searchTruncated = false): Plan[] {
  const end = start + HORIZON_MINUTES * MINUTE;
  const eligible = samples.filter(s => validShot(s) && !excluded(s, omit) && Date.parse(s.datetime_utc) >= start && Date.parse(s.datetime_utc) + SHOOT_MINUTES * MINUTE <= end);
  const empty: Route = { shots: [], arrivals: [], walks: [], waits: [], finish: start, sum: 0, totalWalk: 0, totalWait: 0 };
  const all: Route[] = [];
  let beam = [empty];
  for (let depth = 0; depth < MAX_STOPS; depth++) {
    const next: Route[] = [];
    for (const r of beam) {
      const last = r.shots.at(-1)?.candidate ?? origin;
      for (const s of eligible) {
        if (r.shots.some(old => old.candidate.candidate_id === s.candidate.candidate_id || old.landmark.landmark_id === s.landmark.landmark_id)) continue;
        const walk = walkMinutes(last, s.candidate);
        const arrival = r.finish + walk * MINUTE;
        const shot = Date.parse(s.datetime_utc);
        if (arrival + prep * MINUTE > shot) continue;
        const wait = Math.round((shot - arrival) / MINUTE) - prep;
        next.push({
          shots: [...r.shots, s], arrivals: [...r.arrivals, arrival], walks: [...r.walks, walk], waits: [...r.waits, wait],
          finish: shot + SHOOT_MINUTES * MINUTE, sum: r.sum + s.score.total_score,
          totalWalk: r.totalWalk + walk, totalWait: r.totalWait + wait,
        });
      }
    }
    // Preserve both quality and earlier finishing states for each visit order.
    const seen = new Set<string>();
    const diverse = next.sort((a, b) => utility(b) - utility(a) || a.finish - b.finish).filter(r => {
      const k = signature(r) + ":" + r.finish;
      if (seen.has(k)) return false;
      seen.add(k); return true;
    });
    beam = [...new Set([
      ...diverse.slice(0, 40),
      ...[...diverse].sort((a,b)=>b.sum-a.sum || a.finish-b.finish).slice(0,12),
      ...[...diverse].sort((a,b)=>a.finish-b.finish || b.sum-a.sum).slice(0,12),
    ])];
    all.push(...beam);
    if (!beam.length) break;
  }
  const modes = [
    { title: "バランス重視", rank: (r: Route) => utility(r), description: "撮影スコアと移動・待ち時間のバランス" },
    { title: "構図重視", rank: (r: Route) => r.sum / r.shots.length, description: "各撮影地点の平均撮影スコアを優先" },
    { title: "短時間で撮影", rank: (r: Route) => r.sum / r.shots.length - (r.finish - start) / MINUTE * 1.1, description: "短い所要時間で撮影できる候補を優先" },
  ];
  const used = new Set<string>();
  const revision = new Date().toISOString();
  const plans: Plan[] = [];
  for (const mode of modes) {
    const r = [...all].sort((a, b) => mode.rank(b) - mode.rank(a) || a.finish - b.finish)
      .find(r => !used.has(scheduledSignature(r)));
    if (!r) continue;
    used.add(scheduledSignature(r));
    const stops: Stop[] = r.shots.map((s, i) => ({
      id: "shot-" + encodeURIComponent(pairKey(s)),
      name: s.candidate.name ? s.candidate.name + " · " + s.landmark.name : s.landmark.name + "の撮影地点",
      longitude: s.candidate.longitude, latitude: s.candidate.latitude,
      composition: labels[s.composition.composition_type] ?? "横",
      candidateId: s.candidate.candidate_id, landmarkId: s.landmark.landmark_id,
      shootingBody: s.body, score: s.score.total_score, weatherAvailable: s.score.weather_available,
      arrivalOffset: Math.round((r.arrivals[i] - start) / MINUTE),
      arrivalDateTimeUtc: new Date(r.arrivals[i]).toISOString(), shootingDateTimeUtc: s.datetime_utc,
      shootingMinutes: SHOOT_MINUTES, prepMinutes: prep, waitMinutes: r.waits[i],
      reason: s.landmark.name + "と" + (s.body === "moon" ? "月" : "太陽") + "の構図",
      cameraAzimuthDeg: s.camera?.azimuth_deg, cameraAltitudeDeg: s.camera?.altitude_deg,
      cameraHeightM: s.camera?.ellipsoid_height_m, accessVerified: s.access_verified,
    }));
    plans.push({
      id: "scored-" + (plans.length + 1), source: "scored", title: mode.title, description: mode.description,
      duration: Math.ceil((r.finish - start) / MINUTE), transport: "徒歩（概算）", stops,
      legs: stops.slice(1).map((s, i) => ({ fromStopId: stops[i].id, toStopId: s.id, mode: "徒歩", duration: r.walks[i+1] })),
      origin, routeStartStopId: stops[0].id, planningStartUtc: new Date(start).toISOString(), revision,
      totalWalkMinutes: r.totalWalk, scoreAverage: r.sum / stops.length, searchTruncated,
    });
  }
  return plans;
}

export async function generateScoredPlans(conditions: SearchConditions, signal: AbortSignal,
  progress: (message: string) => void, override?: { origin: Coordinates & { name: string }; start: number; omit?: Exclusions }): Promise<Plan[]> {
  const start = override?.start ?? Date.parse(conditions.date + "T" + conditions.time + ":00+09:00");
  const location = override?.origin ?? conditions.startLocation;
  if (!validOrigin(location)) throw new Error("実際の候補検索には座標が必要です。出発地点を地図またはGPSで指定してください。");
  if (!Number.isFinite(start)) throw new Error("出発日時を指定してください。");
  const prep = conditions.prepTime ?? 15;
  if (!Number.isInteger(prep) || prep < 0 || prep > 60) throw new Error("撮影準備時間が不正です。");
  const origin = { ...location, name: override?.origin.name ?? (conditions.locationName || "出発地点") };
  const omit = override?.omit ?? {};
  progress("撮影検索サービスに接続中");
  await assertShootingReady(signal);
  const bodies: Body[] = conditions.targetBody === "moon" || conditions.targetBody === "sun" ? [conditions.targetBody] : ["sun", "moon"];
  const offsets = [...new Set([Math.max(15, prep + 5), 45, 75, 105])].sort((a,b) => a-b);
  const buckets: ShotEvaluation[][] = [];
  let truncated = false;
  let count = 0;
  for (const offset of offsets) for (const body of bodies) {
    progress("時間帯別の撮影候補を検索 " + (++count) + " / " + offsets.length * bodies.length);
    const result = await searchShots(origin, body, new Date(start + offset * MINUTE).toISOString(), signal);
    if (!Array.isArray(result.results)) throw new Error("撮影検索APIのレスポンス形式が異なります。");
    truncated ||= result.search_truncated;
    buckets.push(result.results.filter(s => validShot(s) && !excluded(s, omit)));
  }
  const pairs = new Map<string, ShotEvaluation>();
  // Round-robin across search times and bodies; prevent one instant monopolizing the shortlist.
  for (let i = 0; i < 15 && pairs.size < MAX_PAIRS; i++) {
    for (const bucket of buckets) {
      const s = bucket[i];
      if (s && pairs.size < MAX_PAIRS) pairs.set(pairKey(s), s);
    }
  }
  const samples: ShotEvaluation[] = [];
  let done = 0;
  for (const pair of pairs.values()) {
    progress("候補の撮影時刻・スコアを評価 " + (++done) + " / " + pairs.size);
    const result = await sampleShot(pair, new Date(start).toISOString(),
      new Date(start + (HORIZON_MINUTES + 1) * MINUTE).toISOString(), signal);
    if (!Array.isArray(result.samples)) throw new Error("撮影時間帯APIのレスポンス形式が異なります。");
    samples.push(...result.samples.filter(s => validShot(s) && pairKey(s) === pairKey(pair)));
  }
  progress("撮影時刻に間に合う巡回順を計算中");
  // On a live replan, account for the time spent computing while preserving the original search horizon.
  const usableStart = override ? Math.max(start, Math.ceil(Date.now()/MINUTE)*MINUTE) : start;
  return buildScoredPlans(samples, origin, usableStart, prep, omit, truncated);
}
