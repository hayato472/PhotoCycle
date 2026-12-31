// Uses mock station availability, not production GBFS or real geolocation.
import { chromium } from "@playwright/test";
import assert from "node:assert/strict";
const browser = await chromium.launch({executablePath: process.env.CHROMIUM_PATH || undefined, headless:true,
  args:["--no-sandbox","--enable-unsafe-swiftshader","--disable-dev-shm-usage"]});
const fixture = (provider,purpose,i,latitude,longitude) => ({
  station: {
    station_key: provider+":"+purpose+i,
    information: {provider,station_id:purpose+i,name:(provider==="hellocycling"?"HELLO":"ドコモ")+" テスト"+(purpose==="rent"?"貸出":"返却")+i,
      latitude:latitude+0.001+i*0.00006,longitude:longitude+0.001+i*0.00006,capacity:12},
    status:{provider,station_id:purpose+i,num_bikes_available:4+i,num_docks_available:5+i,is_installed:true,is_renting:true,is_returning:true,
      station_reported_at_utc:new Date().toISOString()},
  },
  distance_m:170+i*10,
  availability:{freshness:"fresh",data_age_seconds:10,rentable:true,returnable:true,availability_guaranteed:false},
});
try {
  for (const viewport of [{width:1280,height:900},{width:390,height:844}]) {
    const context = await browser.newContext({viewport,deviceScaleFactor:1});
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror",e=>errors.push(e.message));
    await page.addInitScript(()=>{
      if (!history.state?.usr && location.pathname.startsWith("/movement/")) history.replaceState({usr:{planId:"balance",searchConditions:{cycle:true,train:true,locationType:"map",
        startLocation:{latitude:35.4535,longitude:139.6328},date:"2026-12-31",time:"20:00"},currentIndex:0,completedStopIds:[],startedAt:"2026-12-31T11:00:00Z"},key:"test",idx:0},"");
    });
    await page.route("**/api/bikeshare/stations/nearby?*", async route=>{
      const u=new URL(route.request().url()), provider=u.searchParams.get("provider"), purpose=u.searchParams.get("purpose"),
        lat=Number(u.searchParams.get("latitude")), lng=Number(u.searchParams.get("longitude"));
      const stations=[1,2,3,4].map(i=>fixture(provider,purpose,i,lat,lng));
      await route.fulfill({json:{stations,count:stations.length,partial:false,evaluated_at_utc:new Date().toISOString(),providers:[]}});
    });
    await page.route("https://basemaps.cartocdn.com/**", route=>route.fulfill({json:{version:8,sources:{},layers:[{id:"background",type:"background",paint:{"background-color":"#263541"}}]}}));
    await page.goto((process.env.BASE_URL || "http://127.0.0.1:4181")+"/movement/balance");
    await page.getByRole("button",{name:"シェアサイクル",exact:true}).click();
    await page.getByRole("heading",{name:"HELLO CYCLING",exact:true}).waitFor();
    await page.getByRole("heading",{name:"ドコモ・バイクシェア",exact:true}).waitFor();
    await page.locator(".mob-map-pin.mob-map-cluster").first().waitFor({timeout:15000});
    await page.waitForTimeout(550);
    assert.equal(await page.locator(".mob-map-pin.origin svg").count(),1);
    assert.equal(await page.locator(".mob-map-pin.destination svg").count(),1);
    const count=await page.locator(".mob-map-pin").count();
    assert.ok(count < 18,"dense port candidates must reduce the number of pins");
    const group=page.locator(".mob-map-pin.mob-map-cluster").first();
    await group.click();
    const popup=page.locator(".mob-map-popup-list");
    await popup.waitFor();
    const content=await popup.innerText();
    assert.ok(content.includes("HELLO CYCLING") && content.includes("ドコモ"),"mixed-provider group keeps provider details");
    assert.ok(content.includes("貸出") || content.includes("返却"));
    await page.locator(".maplibregl-popup-close-button").click();
    if(process.env.SCREENSHOTS_DIR) await page.screenshot({path:process.env.SCREENSHOTS_DIR+"/groups-"+viewport.width+".png"});
    await page.locator(".mob-provider").first().getByRole("button",{name:"この組み合わせで案内"}).click();
    await page.locator(".mob-map-pin.rent.selected").waitFor();
    await page.locator(".mob-map-pin.return.selected").waitFor();
    assert.equal(await page.locator(".mob-map-pin.rent.selected .mob-map-pin-role svg").count(),1);
    assert.equal(await page.locator(".mob-map-pin.return.selected .mob-map-pin-role svg").count(),1);
    if(process.env.SCREENSHOTS_DIR) {await page.waitForTimeout(400);await page.screenshot({path:process.env.SCREENSHOTS_DIR+"/selected-"+viewport.width+".png"});}
    await page.getByRole("button",{name:"貸出ポートに到着"}).click();
    await page.getByRole("button",{name:"借りたことを確認"}).click();
    assert.ok(await page.getByRole("button",{name:"鉄道",exact:true}).isDisabled());
    assert.equal(errors.length,0,errors.join("\n"));
    await context.close();
  }
  console.log("Desktop + mobile: icon rendering, mixed-provider popup, selected port pins and rental step passed.");
} finally {await browser.close();}
