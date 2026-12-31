import test from "node:test";
import assert from "node:assert/strict";
import { getProviderOptions } from "../src/service/bikeshareApi.ts";
import { bikeSteps, railSteps, validPair, recommendPair, isUsable, isRentalOpen, directionsUrl } from "../src/utils/mobilityJourney.ts";
const now = 1_800_000_000_000;
const origin = { name: "出発", coordinates: { latitude: 35.45, longitude: 139.63 } };
const destination = { name: "撮影", coordinates: { latitude: 35.46, longitude: 139.65 } };
function port(provider, id, distance, age=10) {
  return {
    station: { station_key: provider + ":" + id, information: { provider, station_id: id, name: id,
      latitude: 35.45, longitude: 139.64 }, status: { num_bikes_available: 2, num_docks_available: 3 } },
    distance_m: distance, availability: { freshness: "fresh", data_age_seconds: age, rentable: true, returnable: true, availability_guaranteed: false },
    evaluatedAt: new Date(now).toISOString(), receivedAtMs: now,
  };
}
test("different providers and identical station pairs are rejected", () => {
  assert.equal(validPair(port("hellocycling","a",10),port("docomo-cycle","b",10),now),false);
  assert.equal(validPair(port("hellocycling","a",10),port("hellocycling","a",10),now),false);
});
test("only fresh, backend-confirmed availability is selectable", () => {
  const p = port("hellocycling","a",20,179);
  assert.equal(isUsable(p,"rent",now+1000),true);
  assert.equal(isUsable(p,"rent",now+2000),false);
  p.availability.rentable = null;
  assert.equal(isUsable(p,"rent",now),false);
  assert.equal(isUsable(p,"return",now),true);
  p.availability.data_age_seconds = null;
  assert.equal(isUsable(p,"return",now),false);
});
test("pair ranking avoids same station and picks minimum combined access distance", () => {
  const option = { provider: "hellocycling", rent: [port("hellocycling","a",10),port("hellocycling","b",40)],
    drop: [port("hellocycling","a",10),port("hellocycling","c",20)], partial:false, errors:[] };
  const selected = recommendPair(option,now);
  assert.equal(selected.rent.station.information.station_id,"a");
  assert.equal(selected.drop.station.information.station_id,"c");
  assert.deepEqual(bikeSteps(origin,destination,selected).map(s=>s.kind),["walk","rent","cycle","return","walk"]);
  assert.equal(isRentalOpen("シェアサイクル",selected,2),true);
  assert.equal(isRentalOpen("シェアサイクル",selected,3),true);
  assert.equal(isRentalOpen("シェアサイクル",selected,4),false);
});
test("rail flow uses actual entered station names and correct external travel mode", () => {
  const from = {name:"乗車駅",coordinates:null}, to = {name:"下車駅",coordinates:null};
  const steps = railSteps(origin,destination,{from,to});
  assert.deepEqual(steps.map(s=>s.kind),["walk","rail","walk"]);
  const url = new URL(directionsUrl(from,to,"transit"));
  assert.equal(url.searchParams.get("origin"),"乗車駅");
  assert.equal(url.searchParams.get("destination"),"下車駅");
  assert.equal(url.searchParams.get("travelmode"),"transit");
  assert.equal(new URL(directionsUrl(null,destination,"walking")).searchParams.has("origin"),false);
});
test("each operator gets separate rent and return API queries; rental refresh is same-operator only", async t => {
  const calls = [];
  t.mock.method(globalThis,"fetch", async url => {
    const parsed = new URL(url,"http://test"); calls.push(parsed);
    const p = parsed.searchParams.get("provider"), purpose = parsed.searchParams.get("purpose");
    if (p === "docomo-cycle" && purpose === "rent") return new Response('{"detail":"unavailable"}',{status:503});
    return Response.json({ stations: [port(p,purpose,10)], partial:false, evaluated_at_utc:new Date(now).toISOString() });
  });
  const opt = await getProviderOptions(origin.coordinates,destination.coordinates,800,new AbortController().signal);
  assert.equal(calls.length,4);
  assert.equal(opt[0].rent.length,1);
  assert.equal(opt[1].partial,true);
  assert.equal(opt[1].drop.length,1);
  assert.equal(calls.find(c=>c.searchParams.get("purpose")==="rent").searchParams.get("latitude"),"35.45");
  assert.equal(calls.find(c=>c.searchParams.get("purpose")==="return").searchParams.get("latitude"),"35.46");
  calls.length=0;
  await getProviderOptions(origin.coordinates,destination.coordinates,800,new AbortController().signal,"docomo-cycle");
  assert.equal(calls.length,1);
  assert.equal(calls[0].searchParams.get("provider"),"docomo-cycle");
  assert.equal(calls[0].searchParams.get("purpose"),"return");
});
