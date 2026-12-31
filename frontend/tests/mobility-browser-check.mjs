import { chromium } from "@playwright/test";
import assert from "node:assert/strict";
const browser = await chromium.launch({executablePath: process.env.CHROMIUM_PATH || undefined, headless:true,
  args:["--no-sandbox","--enable-unsafe-swiftshader","--disable-dev-shm-usage"]});
const fixture = (provider,purpose,i,latitude,longitude) => ({
  station: {
    station_key: provider+":"+purpose+i,
    information: {provider,station_id:purpose+i,name:(provider==="hellocycling"?"HELLO":"ドコモ")+" テスト"+(purpose==="rent"?"貸出":"返却")+i,latitude:latitude+i*.001,longitude:longitude+i*.0007,capacity:12},
    status:{provider,station_id:purpose+i,num_bikes_available:4+i,num_docks_available:5+i,is_installed:true,is_renting:true,is_returning:true,station_reported_at_utc:new Date().toISOString()},
  },
  distance_m:90+i*70,
  availability:{freshness:"fresh",data_age_seconds:10,rentable:true,returnable:true,availability_guaranteed:false},
});
async function run(viewport, screenshots) {
  const context = await browser.newContext({viewport,deviceScaleFactor:1});
  const page = await context.newPage();
  const apiCalls = [];
  const jsErrors = [];
  page.on("pageerror", e => jsErrors.push(e.message));
  await page.addInitScript(() => {
    if (!history.state?.usr && location.pathname.startsWith("/movement/")) {
      history.replaceState({usr:{planId:"balance",searchConditions:{cycle:true,train:true,locationType:"map",
        startLocation:{latitude:35.4535,longitude:139.6328},date:"2026-12-31",time:"20:00"},
        currentIndex:0,completedStopIds:[],startedAt:"2026-12-31T11:00:00Z"},key:"mobility-test",idx:0},"");
    }
  });
  // deterministic mock API: no calls to production GBFS.
  await page.route("**/api/bikeshare/stations/nearby?*", async route => {
    const url = new URL(route.request().url());
    const provider = url.searchParams.get("provider"), purpose = url.searchParams.get("purpose");
    apiCalls.push({provider,purpose});
    const latitude = Number(url.searchParams.get("latitude")), longitude = Number(url.searchParams.get("longitude"));
    const stations = [1,2].map(i=>fixture(provider,purpose,i,latitude,longitude));
    await route.fulfill({json:{stations,count:stations.length,partial:false,evaluated_at_utc:new Date().toISOString(),providers:[]}});
  });
  // Minimal deterministic dark map base so test can run without downloading external tiles.
  await page.route("https://basemaps.cartocdn.com/**", route => route.fulfill({json:{version:8,sources:{},
    layers:[{id:"background",type:"background",paint:{"background-color":"#283440"}}]}}));
  await page.goto((process.env.BASE_URL||"http://127.0.0.1:4175")+"/movement/balance");
  await page.getByRole("button",{name:"シェアサイクル",exact:true}).click();
  await page.getByRole("heading",{name:"HELLO CYCLING",exact:true}).waitFor();
  await page.getByRole("heading",{name:"ドコモ・バイクシェア",exact:true}).waitFor();
  assert.equal(apiCalls.length,4);
  await page.locator(".mob-map-pin").first().waitFor({timeout:15000});
  await page.waitForTimeout(550);
  const mapBounds = await page.locator(".mob-map-canvas").boundingBox();
  assert.ok(mapBounds && mapBounds.height > 100,"map canvas must have a visible height");
  const pin = await page.locator(".mob-map-pin").first().boundingBox();
  assert.ok(pin && pin.x >= mapBounds.x && pin.x < mapBounds.x + mapBounds.width && pin.y >= mapBounds.y && pin.y < mapBounds.y + mapBounds.height,"origin pin must be in map viewport");
  if (screenshots) await page.screenshot({path:screenshots+"/bike-options.png"});
  await page.locator(".mob-provider").first().getByRole("button",{name:"この組み合わせで案内"}).click();
  await page.getByRole("button",{name:"貸出ポートに到着"}).click();
  await page.getByRole("button",{name:"借りたことを確認"}).click();
  assert.equal(await page.getByRole("button",{name:"鉄道",exact:true}).isDisabled(),true);
  await page.getByRole("button",{name:"別の返却ポートを見る"}).click();
  await page.getByRole("button",{name:"返却先に変更"}).first().waitFor();
  if (screenshots) { await page.waitForTimeout(350); await page.screenshot({path:screenshots+"/bike-navigation.png"}); }
  await page.getByRole("button",{name:"返却先に変更"}).first().click();
  await page.getByRole("button",{name:"返却ポートに到着"}).click();
  await page.getByRole("button",{name:"返却完了を確認"}).click();
  await page.getByRole("button",{name:"撮影地点に到着"}).click();
  await page.waitForURL("**/navigation/balance");
  assert.equal(await page.getByRole("heading",{name:"撮影ガイド"}).count(),1);
  await page.goto((process.env.BASE_URL||"http://127.0.0.1:4175")+"/movement/balance");
  await page.getByRole("button",{name:"鉄道",exact:true}).click();
  await page.getByRole("textbox",{name:"乗車駅"}).fill("桜木町駅");
  await page.getByRole("textbox",{name:"下車駅"}).fill("日本大通り駅");
  await page.getByRole("button",{name:"乗車駅に到着"}).click();
  assert.ok((await page.locator(".mob-current h3").textContent()).includes("鉄道で移動"));
  const link = await page.getByRole("link",{name:"この区間の経路を地図で開く"}).getAttribute("href");
  assert.equal(new URL(link).searchParams.get("travelmode"),"transit");
  if (screenshots) await page.screenshot({path:screenshots+"/rail-navigation.png"});
  await page.getByRole("button",{name:"下車駅に到着"}).click();
  await page.getByRole("button",{name:"撮影地点に到着"}).click();
  await page.waitForURL("**/navigation/balance");
  // The destination's 3D may fail under mock/offline test; mobility itself must have no uncaught error.
  assert.equal(jsErrors.length,0,jsErrors.join("\n"));
  await context.close();
}
try {
  await run({width:1280,height:900},process.env.SCREENSHOTS_DIR);
  await run({width:390,height:844}, process.env.MOBILE_SCREENSHOTS_DIR);
  console.log("Desktop + mobile mobility integration passed (mocked API + map tiles).");
} finally { await browser.close(); }
