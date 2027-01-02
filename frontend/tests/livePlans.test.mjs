import test from 'node:test';
import assert from 'node:assert/strict';
import { searchPlans } from '../src/service/livePlans.ts';

const origin = {latitude:35.45, longitude:139.63};
const destination = {latitude:35.455, longitude:139.639};
const q = {startLocation:{...origin,name:'出発'},targetBody:'sun',cycle:true,
  date:'2027-01-03',time:'13:00',shotDate:'2027-01-03',shotTime:'15:38',prepTime:5};
const route = {mode:'walk',estimated_distance_m:805,estimated_duration_seconds:720,
  estimated_arrival_at_utc:'2027-01-03T04:12:00Z',
  segments:[{origin,destination,mode:'walk',network_path:[origin,destination]}]};
const station = name => ({station:{information:{name}}});
const bike = {...route,mode:'bikeshare',rental_station:station('駅'),return_station:station('公園'),
  segments:[{...route.segments[0],mode:'bike'}]};
const reply = (r,score=80) => ({truncated:true,no_route:0,too_late:0,results:[{
  partial:false,route:r,shooting:{candidate:destination,landmark:{name:'横浜税関'},score:{total_score:score}}
}]});
const run = (changes={}) => searchPlans({...q,...changes}, new AbortController().signal);

test('JST request, strict origin, station names and GeoJSON order', async t => {
  t.mock.method(globalThis,'fetch',async (path,opts) => {
    assert.equal(path,'/api/shooting/plan');
    const request = JSON.parse(opts.body);
    assert.deepEqual(request.origin,origin);
    assert.equal(request.setup_seconds,300);
    assert.equal(request.shooting.datetime_value,'2027-01-03T15:38:00+09:00');
    return Response.json(reply(bike));
  });
  const {plans:[p]} = await run();
  assert.equal(p.arrival,'13:12');
  assert.equal(p.stations,'駅 → 公園');
  assert.equal(p.stops[0].arrivalOffset,158);
  assert.deepEqual(p.paths[0].points[0],[139.63,35.45]);
});
test('auto merges by score',async t=>{
  t.mock.method(globalThis,'fetch',async (_,o)=>Response.json(reply(route,
    JSON.parse(o.body).shooting.body==='moon'?90:80)));
  assert.deepEqual((await run({targetBody:'auto'})).plans.map(p=>p.body),['moon','sun']);
});
test('walking only checks deadline and uses walking path',async t=>{
  let walk=route;
  t.mock.method(globalThis,'fetch',async path=>Response.json(path==='/api/routing/search'
    ? {walking_route:walk} : reply(bike)));
  assert.equal((await run({cycle:false})).plans[0].transport,'徒歩');
  walk={...route,estimated_arrival_at_utc:'2027-01-03T06:35:00Z'};
  await assert.rejects(run({cycle:false}),/間に合う/);
});
test('invalid inputs do not contact API',async t=>{
  const f=t.mock.method(globalThis,'fetch',()=>assert.fail());
  await assert.rejects(run({shotTime:'13:01'}),/準備/);
  await assert.rejects(run({startLocation:{...origin,latitude:36}}),/範囲外/);
  assert.equal(f.mock.callCount(),0);
});
test('empty, login redirect, unavailable',async t=>{
  const replies=[Response.json({...reply(route),results:[]}),new Response('<html>'),new Response('',{status:503})];
  t.mock.method(globalThis,'fetch',async()=>replies.shift());
  for (const message of [/候補がありません/,/ログイン/,/経路データ/]) await assert.rejects(run(),message);
});

test('owner preview on port 8003 with real Yokohama data', {
  skip: process.env.PHOTOCYCLE_LIVE !== '1', timeout:120000,
}, async t => {
  const send = globalThis.fetch;
  t.mock.method(globalThis,'fetch',(path,opts)=>send(new URL(path,'http://127.0.0.1:8003'),opts));
  const {plans} = await searchPlans(q,AbortSignal.timeout(110000));
  assert.ok(plans.length);
  for (const plan of plans) {
    assert.ok(Number.isFinite(plan.score));
    assert.ok(plan.stops[0].preview?.full.width > 0, "Restart the updated backend and search again");
    assert.ok(plan.paths.length && plan.paths.every(s=>s.points.every(p=>p.every(Number.isFinite))));
    assert.ok(plan.stops.every(s=>Number.isFinite(s.latitude) && Number.isFinite(s.longitude)));
    console.log(plan.title,plan.transport,plan.arrival,plan.distance,'m');
  }
});
