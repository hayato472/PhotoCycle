import { test } from "node:test";
import assert from "node:assert/strict";
import { buildScoredPlans, generateScoredPlans, walkMinutes } from "../src/utils/scoredItinerary.ts";
import { getStopShootingDateTime } from "../src/utils/shootingDateTime.ts";

const start = Date.parse("2026-12-31T12:00:00+09:00");
const origin = { latitude: 35.45, longitude: 139.64, name: "出発地点" };
const shot = (id, minute, score, lat = origin.latitude, extra = {}) => ({
  candidate: { candidate_id: id, name: id, latitude: lat, longitude: origin.longitude, category: "walkway", ellipsoid_height_m: 41.6 },
  landmark: { landmark_id: "landmark-" + id, name: "建物" + id },
  body: "moon", datetime_utc: new Date(start + minute * 60_000).toISOString(),
  composition: { composition_type: "side" },
  camera: { azimuth_deg: 120, altitude_deg: 20, ellipsoid_height_m: 41.6, azimuth_reference: "true_north" },
  score: { total_score: score, eligible: true, weather_available: true },
  ...extra,
});
test("departure time changes which locations and order are feasible; scores and exact time unchanged", () => {
  const samples = [shot("A", 15, 95), shot("B", 45, 90), shot("C", 95, 83)];
  const early = buildScoredPlans(samples, origin, start, 5)[0];
  assert.deepEqual(early.stops.map(s => s.candidateId), ["A", "B", "C"]);
  const late = buildScoredPlans(samples, origin, start + 20*60_000, 5)[0];
  assert.deepEqual(late.stops.map(s => s.candidateId), ["B", "C"]);
  assert.equal(late.stops[0].score, 90);
  assert.equal(late.stops[0].shootingDateTimeUtc, samples[1].datetime_utc);
  assert.equal(getStopShootingDateTime({date:"2026-12-31", time:"08:00"}, late.stops[0]), samples[1].datetime_utc);
  assert.equal(late.stops[0].cameraAzimuthDeg, 120);
});
test("time-dependent backend scores change visit order", () => {
  const samples = [shot("A", 15, 90), shot("B", 15, 15), shot("A", 45, 15), shot("B", 45, 95)];
  const route = buildScoredPlans(samples, origin, start, 5)[0];
  assert.deepEqual(route.stops.map(s => s.candidateId), ["A","B"]);
  const changed = buildScoredPlans([shot("A",15,15),shot("B",15,90),shot("A",45,95),shot("B",45,15)], origin, start, 5)[0];
  assert.deepEqual(changed.stops.map(s => s.candidateId), ["B","A"]);
});
test("unreachable, ineligible, completed and duplicate landmark candidates cannot be used", () => {
  assert.ok(walkMinutes(origin, {latitude:35.46,longitude:139.64}) > 20);
  const samples = [shot("far", 10, 100, 35.46),
    shot("bad", 40, 100, origin.latitude, { score:{total_score:100,eligible:false,weather_available:true} }),
    shot("done", 40, 100), shot("A", 40, 80), shot("A", 60, 95), shot("B", 75, 85, origin.latitude,
      {landmark:{landmark_id:"landmark-A",name:"同じ被写体"}})];
  const plans = buildScoredPlans(samples, origin, start, 10, {candidateIds:["done"]});
  assert.ok(plans.length);
  for(const plan of plans) {
    assert.equal(plan.stops.length, 1);
    assert.ok(["A","B"].includes(plan.stops[0].candidateId));
  }
});
test("API payload uses backend contract; unavailable service never produces mock plans", async () => {
  const saved = globalThis.fetch;
  const calls = [];
  try {
    globalThis.fetch = async (url, options) => {
      const payload = options.body && JSON.parse(options.body);
      calls.push({url,payload});
      if (url.endsWith("/status")) return Response.json({ready:true});
      if (url.endsWith("/search")) return Response.json({results:[shot("A",15,80)],search_truncated:false});
      if (url.endsWith("/windows")) return Response.json({samples:[shot("A",15,80),shot("A",45,90)]});
      throw Error(url);
    };
    const plans = await generateScoredPlans({date:"2026-12-31",time:"12:00",targetBody:"moon",prepTime:5,startLocation:origin},new AbortController().signal,()=>{});
    assert.equal(plans[0].source,"scored");
    assert.equal(plans[0].stops[0].score,80);
    assert.equal(plans.find(p => p.title === "構図重視").stops[0].score,90);
    assert.equal(calls.filter(c=>c.url.endsWith("/search")).length,4);
    const windows = calls.find(c=>c.url.endsWith("/windows")).payload;
    assert.equal(windows.step_minutes,5); assert.equal(windows.include_weather,true); assert.equal(windows.include_samples,true);
    assert.equal(windows.candidate_id,"A");
    globalThis.fetch = async () => Response.json({ready:false});
    await assert.rejects(generateScoredPlans({date:"2026-12-31",time:"12:00",startLocation:origin},new AbortController().signal,()=>{}), /準備/);
    globalThis.fetch = async () => new Response("unavailable",{status:503});
    await assert.rejects(generateScoredPlans({date:"2026-12-31",time:"12:00",startLocation:origin},new AbortController().signal,()=>{}), /503/);
  } finally { globalThis.fetch = saved; }
});
