// Integration test using deterministic API fixtures, not live shooting predictions.
import { chromium } from "@playwright/test";
import assert from "node:assert/strict";
const browser = await chromium.launch({executablePath:process.env.CHROMIUM_PATH, headless:true,
  args:["--no-sandbox","--enable-unsafe-swiftshader","--disable-dev-shm-usage"]});
try {
  const context = await browser.newContext({viewport:{width:390,height:844},geolocation:{latitude:35.45,longitude:139.64},permissions:["geolocation"]});
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror",e=>errors.push(e.message));
  const shot = (id,iso,score) => ({
    candidate:{candidate_id:id,name:"候補"+id,latitude:35.45+(id==="A"?0.0001:0.0003),longitude:139.64,category:"walkway",ellipsoid_height_m:41.6},
    landmark:{landmark_id:id,name:"被写体"+id},body:"moon",datetime_utc:iso,
    composition:{composition_type:"side"},camera:{azimuth_deg:120,altitude_deg:20,ellipsoid_height_m:41.6,azimuth_reference:"true_north"},
    score:{total_score:score,eligible:true,weather_available:true},access_verified:false
  });
  await page.route("**/api/shooting/status",r=>r.fulfill({json:{ready:true}}));
  await page.route("**/api/shooting/search",r=>{
    const p = r.request().postDataJSON();
    return r.fulfill({json:{results:[shot("A",p.datetime_value,95),shot("B",p.datetime_value,85)],search_truncated:false}});
  });
  await page.route("**/api/shooting/windows",r=>{
    const p = r.request().postDataJSON(), t = Date.parse(p.start_datetime);
    return r.fulfill({json:{samples:[shot(p.candidate_id,new Date(t+(p.candidate_id==="A"?25:60)*60000).toISOString(),p.candidate_id==="A"?95:85)]}});
  });
  await page.route("https://basemaps.cartocdn.com/**",r=>r.fulfill({json:{version:8,sources:{},layers:[{id:"background",type:"background",paint:{"background-color":"#283440"}}]}}));
  await page.route("**/api/astronomy/**",r=>r.fulfill({status:503,body:""}));
  await page.route("**/api/weather/**",r=>r.fulfill({status:503,body:""}));
  await page.route("https://**",r=>r.abort());
  // Routing fixture for conditions normally created on the search page.
  await page.addInitScript(()=>{
    if(location.pathname === "/calculating" && !history.state?.usr) {
      const jst = new Date(Date.now()+9*3600000+60000).toISOString();
      history.replaceState({usr:{targetBody:"moon",date:jst.slice(0,10),time:jst.slice(11,16),prepTime:5,startLocation:{latitude:35.45,longitude:139.64},locationType:"map",cycle:true,train:true},key:"test",idx:0},"");
    }
  });
  const url=process.env.BASE_URL||"http://127.0.0.1:4176";
  await page.goto(url+"/calculating");
  await page.waitForURL("**/plans");
  assert.ok((await page.locator(".plan-card").first().innerText()).includes("95.0点"));
  await page.locator(".plan-detail-button").click();
  await page.waitForURL("**/plans/scored-1");
  assert.ok((await page.locator(".trip-itinerary").innerText()).includes("95.0点"));
  await page.locator(".trip-start").click();
  await page.waitForURL("**/movement/scored-1");
  await page.getByRole("button",{name:"再計算",exact:true}).click();
  await page.waitForURL("**/replan/scored-1");
  await page.getByRole("button",{name:"GPSで取得"}).click();
  await page.getByRole("button",{name:"現在時刻で検索"}).click();
  await page.locator(".sr-option").first().waitFor();
  await page.getByRole("button",{name:"新しいルートで進む"}).click();
  await page.waitForURL("**/movement/scored-1");
  assert.equal(errors.length,0,errors.join("\n"));
  console.log("Scored plan search → detail → navigation → GPS replan → adopt passed.");
} finally { await browser.close(); }
