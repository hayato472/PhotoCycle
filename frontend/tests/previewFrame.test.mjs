import {test} from 'node:test';
import assert from 'node:assert/strict';
import {fitFrame, previewFrames, loadDistrict} from '../src/utils/previewFrame.ts';
import {TILESET_CONFIGS} from '../src/config/plateau.ts';

const camera = {azimuth_deg:1,altitude_deg:6,ellipsoid_height_m:45};
const angles = {frame_width_deg:20,frame_height_deg:12,landmark_pitch_deg:3,
  landmark_heading_delta_deg:-3,landmark_width_deg:6,landmark_height_deg:4};
test('focus selected silhouette across north',()=>{
  const f=previewFrames(camera, angles);
  assert.equal(f.eye,45);
  assert.equal(f.target.heading,358);
  assert.ok(fitFrame(f.target,1.5).focalLength > fitFrame(f.full,1.5).focalLength);
  assert.equal(previewFrames(camera,{}),undefined);
});
test('wide screen accounts for short vertical axis and warns on clipping',()=>{
  const {full}=previewFrames(camera,angles);
  assert.ok(fitFrame(full,2).focalLength < fitFrame(full,1).focalLength);
  assert.equal(fitFrame({...full,width:130},1).clipped,true);
});
test('district fallback and lightweight selection',async()=>{
  const calls=[];
  const load=async lod=>{calls.push(lod); if(lod===2) throw Error('offline');return 'base'};
  assert.equal((await loadDistrict(true,load)).lod,1);
  await loadDistrict(false,load);
  assert.deepEqual(calls,[2,1,1]);
  assert.equal((await loadDistrict(true,async()=>true)).lod,2);
  await assert.rejects(loadDistrict(true,async()=>{throw Error('offline')}));
});
for (const district of TILESET_CONFIGS) {
  test(district.name+' LOD2 manifest',{skip:process.env.PHOTOCYCLE_LIVE!=='1'},async()=>{
    const response=await fetch(district.urls[2],{signal:AbortSignal.timeout(12000)});
    assert.ok(response.ok,String(response.status));
    const data=await response.json();
    assert.ok(data.root?.boundingVolume && data.asset?.version);
  });
}
