import { test } from "node:test";
import assert from "node:assert/strict";
import { groupMobilityMarkers } from "../src/utils/mobilityMarkerGroups.ts";

function marker(id, x, y, kind="rent", selected=false, provider="hellocycling") {
  return { id, kind, selected, place:{name:id, coordinates:{longitude:x,latitude:y}}, provider };
}
const project = p => ({ x:p.longitude, y:p.latitude });
test("nearby unselected port candidates group without inventing a coordinate", () => {
  const items=[marker("a",0,0),marker("b",10,12,"return",false,"docomo-cycle"),marker("c",90,90)];
  const groups=groupMobilityMarkers(items,project);
  assert.equal(groups.length,2);
  assert.equal(groups[0].isCluster,true);
  assert.equal(groups[0].primary,items[0]);
  assert.deepEqual(groups[0].nearby,[items[1]]);
  assert.equal(groups[1].isCluster,false);
});
test("origin and selected ports remain individually visible, their nearby candidates are accessible",()=>{
  const items=[marker("origin",0,0,"origin",true),marker("selected",50,0,"return",true,"docomo-cycle"),
    marker("a",10,0),marker("b",50,10)];
  const groups=groupMobilityMarkers(items,project);
  assert.deepEqual(groups.map(g=>g.primary.id),["origin","selected"]);
  assert.deepEqual(groups[0].nearby.map(m=>m.id),["a"]);
  assert.deepEqual(groups[1].nearby.map(m=>m.id),["b"]);
  assert.ok(groups.every(g=>!g.isCluster));
});
test("zoom splits dense candidate groups, missing coordinates are skipped",()=>{
  const items=[marker("a",0,0),marker("b",10,10),{...marker("missing",0,0),place:{name:"missing",coordinates:null}}];
  assert.equal(groupMobilityMarkers(items,project).length,1);
  assert.equal(groupMobilityMarkers(items,p=>({x:p.longitude*10,y:p.latitude*10})).length,2);
});
