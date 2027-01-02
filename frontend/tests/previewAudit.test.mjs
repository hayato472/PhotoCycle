import {test} from 'node:test';
import assert from 'node:assert/strict';
import {Cartesian3, Cartesian4, Matrix4, PerspectiveFrustum} from 'cesium';
import {fitFrame,previewFrames} from '../src/utils/previewFrame.ts';
import {coverageText} from '../src/utils/skyCoverage.ts';

const example={visible_fraction:0.5,blocked_fraction:0.25,unknown_fraction:0.25,
  below_horizon_fraction:0,sample_count:40};
test('unknown samples remain separate from blocked samples',()=>{
  assert.match(coverageText(example),/遮蔽 25.0% ｜ 判定不能 25.0%/);
  assert.equal(coverageText({...example,visible_fraction:1}),undefined);
  assert.equal(coverageText({...example,sample_count:0}),undefined);
});

const rad=Math.PI/180;
function ray(a,h){
  return new Cartesian3(Math.sin(a*rad)*Math.cos(h*rad),
    Math.cos(a*rad)*Math.cos(h*rad),Math.sin(h*rad));
}
function projector(pose,aspect){
  const {headingDegrees:a,pitchDegrees:h,focalLength:mm}=pose;
  const view=Matrix4.computeView(Cartesian3.ZERO,ray(a,h),ray(a,h+90),ray(a+90,0),new Matrix4());
  const f=new PerspectiveFrustum({aspectRatio:aspect,near:0.01,far:100,
    fov:2*Math.atan(18/mm/Math.min(1,aspect))});
  const matrix=Matrix4.multiply(f.projectionMatrix,view,new Matrix4());
  return (az,alt,diameter=0)=>{
    const v=ray(az,alt);
    const c=Matrix4.multiplyByVector(matrix,new Cartesian4(v.x,v.y,v.z,1),new Cartesian4());
    if(c.w<=0) return {x:null,y:null,inside:false};
    const r=Math.tan(diameter*rad/2)*mm/18;
    return {x:Math.round(50*(1+c.x/c.w)),y:Math.round(50*(1-c.y/c.w)),
      inside:Math.max(Math.abs(c.x)+r, Math.abs(c.y)+r*aspect)<=c.w+1e-8};
  };
}
test('top-left percent coordinates, wrap, disk and behind-camera checks',()=>{
  const xy=projector({headingDegrees:359,pitchDegrees:0,focalLength:50},1.6);
  assert.deepEqual(xy(359,0),{x:50,y:50,inside:true});
  assert.ok(xy(2,3).x>50 && xy(2,3).y<50);
  assert.equal(xy(179,0).inside,false);
  assert.equal(xy(359,0,40).inside,false);
});

function compare(row,check){
  const a=row.position,b=check.position;
  const angle=Math.hypot(((a.azimuth_deg-b.azimuth_deg+540)%360)-180,a.altitude_deg-b.altitude_deg);
  assert.ok(angle<0.001,'Angle mismatch: '+angle);
  assert.ok(coverageText(row.celestial_visibility) && coverageText(check));
  assert.equal(check.sample_count,row.celestial_visibility.sample_count);
  assert.equal(check.terrain_checked,row.terrain_checked);
  for(const key of ['visible_fraction','blocked_fraction','unknown_fraction','below_horizon_fraction']){
    const delta=Math.abs(row.celestial_visibility[key]-check[key]);
    assert.ok(delta<=1/check.sample_count+1e-6,key+' mismatch: '+delta);
  }
}
test('detect inconsistent visibility and tolerate wrap-around',()=>{
  const row={position:{azimuth_deg:359.9999,altitude_deg:3},celestial_visibility:example,terrain_checked:false};
  const check={...example,position:{azimuth_deg:0,altitude_deg:3},terrain_checked:false};
  compare(row,check);
  assert.throws(()=>compare(row,{...check,visible_fraction:0.25,blocked_fraction:0.5}),/mismatch/);
});

async function post(path,data){
  const res=await fetch('http://127.0.0.1:8003/api/'+path,{method:'POST',
    signal:AbortSignal.timeout(110000),headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
  assert.ok(res.ok,path+' HTTP '+res.status);
  return res.json();
}
test('Yokohama plan vs direct visibility and Cesium projection',{
  skip:process.env.PHOTOCYCLE_LIVE!=='1',timeout:240000,
},async t=>{
  const shooting={body:'sun',datetime_value:'2027-01-03T15:38:00+09:00',
    latitude:35.45,longitude:139.635,radius_m:2000,quality:'fast',limit:10};
  const data=await post('shooting/plan',{origin:{latitude:35.45,longitude:139.63},
    departure_at_utc:'2027-01-03T13:00:00+09:00',setup_seconds:300,max_locations:5,shooting});
  assert.ok(data.results.length,'No plans returned');
  for(const {shooting:row} of data.results){
    await t.test(row.landmark.name+' '+row.candidate.candidate_id,async()=>{
      const {latitude,longitude}=row.candidate;
      const direct=await post('celestial-visibility/check',{latitude,longitude,
        height_reference:'ellipsoid',height_m:row.camera.ellipsoid_height_m,
        body:shooting.body,datetime_value:shooting.datetime_value,quality:shooting.quality});
      const {full,target}=previewFrames(row.camera,row.composition);
      const disk=direct.position;
      const pose=fitFrame(full,1.6,disk);
      const xy=projector(pose,1.6);
      const sun=xy(disk.azimuth_deg,disk.altitude_deg,disk.angular_diameter_deg);
      const building=xy(target.heading,target.pitch);
      console.log({sun,building,mm:pose.focalLength.toFixed(1),clipped:pose.clipped,
        plan:coverageText(row.celestial_visibility),direct:coverageText(direct)});
      compare(row,direct);
      assert.ok(sun.inside && building.inside,'Subject outside preview');
    });
  }
});
