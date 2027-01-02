import test from 'node:test';
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {Cartesian3, Cartesian4, Matrix4, PerspectiveFrustum} from 'cesium';
import {fitFrame,previewFrames} from '../src/utils/previewFrame.ts';

const rad = Math.PI/180;
function direction(a,h) {
  return new Cartesian3(Math.sin(a*rad)*Math.cos(h*rad),
    Math.cos(a*rad)*Math.cos(h*rad),Math.sin(h*rad));
}
function project(pose,aspect) {
  const {headingDegrees:a,pitchDegrees:h,focalLength:mm}=pose;
  const right=direction(a+90,0), up=direction(a,h+90), forward=direction(a,h);
  const view=Matrix4.computeView(Cartesian3.ZERO,forward,up,right,new Matrix4());
  const frustum=new PerspectiveFrustum({aspectRatio:aspect,near:0.01,far:100,
    fov:2*Math.atan(18/mm/Math.min(1,aspect))});
  const matrix=Matrix4.multiply(frustum.projectionMatrix,view,new Matrix4());
  return (az,alt,diameter=0)=>{
    const v=direction(az,alt);
    const c=Matrix4.multiplyByVector(matrix,new Cartesian4(v.x,v.y,v.z,1),new Cartesian4());
    const radius=Math.tan(diameter*rad/2)*mm/18;
    return c.w<=0 ? Infinity : Math.max(Math.abs(c.x)+radius,Math.abs(c.y)+radius*aspect)/c.w;
  };
}

test('Python composition to Cesium projection, including north wrap and disk edges',()=>{
  const rows=JSON.parse(execFileSync(process.env.PYTHON || 'python',['-c',`
import json
from dataclasses import asdict
from src.algorithm.composition.angular_geometry import AngularBounds
from src.algorithm.composition.celestial_composition import evaluate_composition
rows=[]
for az in [359, 73, 182]:
    for h in [0, 20, 50, 70]:
        for width in [4, 16, 33]:
            bounds=AngularBounds(az,h,-width/2,width/2,h-3,h+3)
            result=evaluate_composition(bounds,(az+width/2+1)%360,h+5,0.54)
            rows.append([az,h,width,asdict(result)])
print(json.dumps(rows))
`],{cwd:fileURLToPath(new URL('../../backend/',import.meta.url)),encoding:'utf8'}));
  let count=0;
  for (const [az,h,width,angles] of rows) {
    const camera={azimuth_deg:angles.camera_grid_azimuth_deg,altitude_deg:angles.camera_altitude_deg,ellipsoid_height_m:45};
    const frames=previewFrames(camera,angles);
    const disk={azimuth_deg:(az+width/2+1)%360,altitude_deg:h+5,angular_diameter_deg:0.54};
    for(const aspect of [9/16,1,1.6,16/9]) for(const frame of [frames.full,frames.target]){
      const full=frame===frames.full;
      const pose=fitFrame(frame,aspect,full?disk:undefined);
      assert.equal(pose.clipped,false);
      const extent=project(pose,aspect);
      let peak=full?extent(disk.azimuth_deg,h+5,0.54):0;
      for(let i=-10;i<=10;i++) for(const edge of [-3,3])
        peak=Math.max(peak,extent(az+width*i/20,h+edge));
      assert.ok(peak<=1+1e-8,JSON.stringify({peak,az,h,width,aspect,full}));
      count++;
    }
  }
  assert.equal(count,288);
});
test('margin loss is different from cropping at 24 mm',()=>{
  const frame={heading:0,pitch:0,width:70,height:10};
  assert.equal(fitFrame(frame,1).focalLength,24);
  assert.equal(fitFrame(frame,1).clipped,false);
  assert.equal(fitFrame({...frame,width:80},1).clipped,true);
});
test('high altitude disk with a different bearing and narrow frame',()=>{
  const disk={azimuth_deg:12,altitude_deg:78,angular_diameter_deg:0.54};
  const frame={heading:359,pitch:78,width:2,height:1};
  const pose=fitFrame(frame,1.6,disk);
  assert.ok(project(pose,1.6)(12,78,0.54)<1);
  assert.ok(pose.focalLength < fitFrame(frame,1.6).focalLength);
});
test('oblique top corner no longer cut off on a panoramic viewport',()=>{
  const frame={heading:0,pitch:45,width:46,height:12};
  const pose=fitFrame(frame,4);
  const old={...pose,focalLength:18/(1.24*Math.max(Math.tan(23*rad),4*Math.tan(6*rad)))};
  const before=project(old,4)(23,51);
  const after=project(pose,4)(23,51);
  console.log({before,after});
  assert.ok(before>1 && after<1);
});
