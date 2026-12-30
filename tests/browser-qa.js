async (page) => {
  const origin="http://127.0.0.1:8120";
  const meshReference=[{"name": "Everest", "lon": 86.925, "lat": 27.988, "tile": [9, 759, 335], "mesh_ellipsoid_m": 8234.344930208854}, {"name": "Tibet", "lon": 90, "lat": 32, "tile": [9, 768, 347], "mesh_ellipsoid_m": 4623.136379170112}, {"name": "Sichuan", "lon": 104, "lat": 30.7, "tile": [9, 807, 343], "mesh_ellipsoid_m": 467.1752684171931}, {"name": "Qinling", "lon": 108.5, "lat": 34, "tile": [9, 820, 352], "mesh_ellipsoid_m": 1331.6049453531111}, {"name": "North China Plain", "lon": 116, "lat": 38, "tile": [9, 841, 364], "mesh_ellipsoid_m": 2.64071467290786}, {"name": "Tarim", "lon": 83.5, "lat": 39.5, "tile": [9, 749, 368], "mesh_ellipsoid_m": 995.2652108837981}, {"name": "Turpan", "lon": 89.2, "lat": 42.8, "tile": [9, 765, 377], "mesh_ellipsoid_m": -193.10165274769057}, {"name": "Yangtze mouth", "lon": 122, "lat": 31.3, "tile": [9, 859, 345], "mesh_ellipsoid_m": 12.112120827233618}];
  const requestLog=[], errors=[], external=[], failures=[];
  page.on("request",r=>requestLog.push({type:"request",url:r.url(),resource:r.resourceType()}));
  page.on("response",r=>requestLog.push({type:"response",url:r.url(),status:r.status()}));
  page.on("requestfailed",r=>failures.push({url:r.url(),error:r.failure()?.errorText}));
  page.on("pageerror",e=>errors.push(String(e)));
  page.on("console",m=>{if(["error","warning"].includes(m.type()))errors.push(m.type()+": "+m.text())});
  await page.route("**/*",r=>{
    const u=r.request().url();
    if(u.startsWith(origin+"/")||u.startsWith("blob:")||u.startsWith("data:"))return r.continue();
    external.push(u);return r.abort();
  });
  const cdp=await page.context().newCDPSession(page);
  await cdp.send("Network.enable");await cdp.send("Network.setCacheDisabled",{cacheDisabled:true});
  await page.goto("about:blank");
  await page.setViewportSize({width:1440,height:900});
  const start=Date.now();
  await page.goto(origin+"/",{waitUntil:"domcontentloaded"});
  await page.waitForFunction(()=>window.terrainQA?.viewer.scene.globe.tilesLoaded && window.terrainQA.loaded(),{},{timeout:90000});
  const firstLoad=Date.now()-start;
  const legend=await page.evaluate(()=>Array.from(document.querySelectorAll(".lowticks span")).map(e=>{const r=e.getBoundingClientRect();return [r.x,r.width]}));
  if(legend.length!==4||legend.some((v,i)=>i>0&&v[0]<legend[i-1][0]+legend[i-1][1]+3))throw Error("Lowland captions overlap");
  const waitLoaded=async()=>{
    const deadline=Date.now()+90000;
    while(Date.now()<deadline){
      await page.waitForFunction(()=>window.terrainQA?.viewer.scene.globe.tilesLoaded&&window.terrainQA.loaded(),{},{timeout:90000});
      const stable=await page.evaluate(async()=>{
        const t=window.performance.now();
        while(window.performance.now()-t<500){
          window.terrainQA.viewer.scene.requestRender();
          await new Promise(r=>requestAnimationFrame(r));
          if(!window.terrainQA.loaded()||!window.terrainQA.viewer.scene.globe.tilesLoaded)return false;
        }
        return true;
      });
      if(stable)return;
    }
    throw Error("Tile queue not stable within 90 seconds");
  };
  await waitLoaded();
  await page.screenshot({path:"reports/browser-qa/accepted4/00-china.png"});
  const areas=[
  ["01-everest","珠峰区域",86.925,27.988,8353.8330078125,-28.478866577148438],
  ["02-tibet","青藏高原",90,32,4658.140625,-35.10762405395508],
  ["03-sichuan","四川盆地",104,30.7,508.502685546875,-42.167640686035156],
  ["04-qinling","秦岭",108.5,34,1318.349853515625,-34.0066032409668],
  ["05-plain","华北平原",116,38,13.876533508300781,-11.385773658752441],
  ["06-tarim","塔里木盆地",83.5,39.5,1044.45495605469,-61.02021408081055],
  ["07-turpan","吐鲁番盆地",89.2,42.8,-128.07308959960938,-66.81798553466797],
  ["08-yangtze","长江口",122,31.3,-2.25,13.63459587097168]];
  const views=[];
  for(const [file,label,lon,lat,expectedH,expectedN] of areas){
    const t=Date.now();
    await page.getByRole("button",{name:new RegExp("^"+label)}).click();
    await waitLoaded();
    const state=await page.evaluate(async({lon,lat})=>{
      const q=await window.terrainQA.query(lon,lat);
      const scene=window.terrainQA.viewer.scene;
      const h=scene.globe.getHeight(window.Cesium.Cartographic.fromDegrees(lon,lat));
      const cam=scene.camera.positionCartographic;
      const p=window.Cesium.Cartographic.fromDegrees(lon,lat);
      const terrainSample=await window.Cesium.sampleTerrainMostDetailed(window.terrainQA.viewer.terrainProvider,[p],true);
      const meshHeight=terrainSample[0].height;
      return {q,renderedHeight:h,meshHeight,camera:[window.Cesium.Math.toDegrees(cam.longitude),window.Cesium.Math.toDegrees(cam.latitude),cam.height],loaded:scene.globe.tilesLoaded};
    },{lon,lat});
    if(!state.q||Math.abs(state.q.orthometric-expectedH)>1e-5||Math.abs(state.q.geoid-expectedN)>1e-5)throw Error("Source height mismatch "+label+JSON.stringify(state));
    const reference=meshReference.find(p=>Math.abs(p.lon-lon)<1e-8&&Math.abs(p.lat-lat)<1e-8);
    const meshDelta=Math.abs(state.meshHeight-reference.mesh_ellipsoid_m);
    if(!Number.isFinite(meshDelta)||meshDelta>0.1)throw Error("Decoded mesh interpolation mismatch "+JSON.stringify({label,meshDelta,state,reference}));
    await waitLoaded();
    const box=await page.locator("#map").boundingBox();
    await page.mouse.click(box.x+box.width/2,box.y+box.height/2);
    await page.waitForFunction(()=>document.querySelector("#height")?.textContent?.endsWith(" m"),{},{timeout:12000});
    const ui={height:await page.locator("#height").textContent(),ellipsoid:await page.locator("#ellipsoid").textContent(),geoid:await page.locator("#geoid").textContent(),coordinate:await page.locator("#coordinates").textContent()};
    await waitLoaded();
    await page.screenshot({path:"reports/browser-qa/accepted4/"+file+".png"});
    ui.coordinate=Array.from(ui.coordinate||'').map(c=>c.charCodeAt(0)<128?c:'?').join('');
    views.push({file,label:file,seconds:(Date.now()-t)/1000,...state,meshDelta,meshExpected:reference.mesh_ellipsoid_m,ui,stable:await page.evaluate(()=>window.terrainQA.loaded()&&window.terrainQA.viewer.scene.globe.tilesLoaded)});
  }
  // Real input route verification, not an injected camera API.
  await page.getByRole("button",{name:/^珠峰区域/}).click();await waitLoaded();
  const screen=await page.locator("#map").boundingBox();
  const camera=()=>page.evaluate(()=>{const c=window.terrainQA.viewer.camera.positionCartographic;return [c.longitude,c.latitude,c.height]});
  const initial=await camera();
  await page.mouse.move(screen.x+screen.width*.5,screen.y+screen.height*.5);await page.mouse.wheel(0,-600);
  await page.waitForFunction(h=>Math.abs(window.terrainQA.viewer.camera.positionCartographic.height-h)>10,initial[2],{timeout:12000});
  await waitLoaded();const zoomed=await camera();
  if(Math.abs(initial[2]-zoomed[2])<10)throw Error("Wheel zoom did not change camera");
  await page.mouse.move(screen.x+screen.width*.52,screen.y+screen.height*.5);
  await page.mouse.down();await page.mouse.move(screen.x+screen.width*.62,screen.y+screen.height*.54,{steps:15});await page.mouse.up();
  await page.waitForFunction(v=>{const c=window.terrainQA.viewer.camera.positionCartographic;return Math.hypot(v[0]-c.longitude,v[1]-c.latitude)>1e-6},zoomed,{timeout:12000});
  await waitLoaded();const panned=await camera();
  if(Math.hypot(zoomed[0]-panned[0],zoomed[1]-panned[1])<1e-6)throw Error("Drag pan did not change camera");
  const pitchBefore=await page.evaluate(()=>window.terrainQA.viewer.camera.pitch);
  await page.mouse.move(screen.x+screen.width*.5,screen.y+screen.height*.5);
  await page.mouse.down({button:"middle"});await page.mouse.move(screen.x+screen.width*.5,screen.y+screen.height*.57,{steps:12});await page.mouse.up({button:"middle"});
  await page.waitForFunction(p=>Math.abs(window.terrainQA.viewer.camera.pitch-p)>1e-4,pitchBefore,{timeout:12000});
  await waitLoaded();const pitchAfter=await page.evaluate(()=>window.terrainQA.viewer.camera.pitch);
  if(Math.abs(pitchAfter-pitchBefore)<1e-4)throw Error("Middle-drag tilt did not change pitch");
  const interaction={initial,zoomed,panned,pitchBefore,pitchAfter};
  await page.locator("#exaggeration").selectOption("2");
  await waitLoaded();
  const factor2=await page.evaluate(()=>window.terrainQA.viewer.scene.verticalExaggeration);
  const ramp2=await page.evaluate(()=>[window.terrainQA.viewer.scene.globe.material.uniforms.minimumHeight,window.terrainQA.viewer.scene.globe.material.uniforms.maximumHeight]);
  if(ramp2[0]!==-22000||ramp2[1]!==18000)throw Error("2x physical color range scaling failed");
  const cameraHeight2=await page.evaluate(()=>window.terrainQA.viewer.camera.positionCartographic.height);
  if(cameraHeight2<19499)throw Error("2x camera below safe floor");
  await page.screenshot({path:"reports/browser-qa/accepted4/09-exaggeration.png"});
  await page.locator("#exaggeration").selectOption("3");await waitLoaded();
  const ramp3=await page.evaluate(()=>[window.terrainQA.viewer.scene.globe.material.uniforms.minimumHeight,window.terrainQA.viewer.scene.globe.material.uniforms.maximumHeight]);
  if(ramp3[0]!==-33000||ramp3[1]!==27000)throw Error("3x physical color range scaling failed");
  const cameraHeight3=await page.evaluate(()=>window.terrainQA.viewer.camera.positionCartographic.height);
  if(cameraHeight3<28499)throw Error("3x camera below safe floor");
  await page.screenshot({path:"reports/browser-qa/accepted4/10-exaggeration3.png"});
  await page.getByRole("button",{name:/^珠峰区域/}).click();await waitLoaded();
  await page.screenshot({path:"reports/browser-qa/accepted4/11-exaggerated-overview.png"});
  await page.locator("#exaggeration").selectOption("1");
  await page.locator("#lighting").uncheck();
  const lightingOff=await page.evaluate(()=>window.terrainQA.viewer.scene.globe.enableLighting);
  await page.locator("#lighting").check();
  await page.getByRole("button",{name:/^珠峰区域/}).click();
  await waitLoaded();
  const performance=await page.evaluate(async()=>{
    const v=window.terrainQA.viewer,s=v.scene,old=s.requestRenderMode;
    s.requestRenderMode=false;let count=0;
    const off=s.postRender.addEventListener(()=>count++);
    const start=performanceNow();
    function performanceNow(){return window.performance.now();}
    await new Promise(r=>setTimeout(r,8000));
    off();s.requestRenderMode=old;s.requestRender();
    const ms=performanceNow()-start,gl=s.context._gl,e=gl.getExtension("WEBGL_debug_renderer_info");
    return {frames:count,ms,fps:count*1000/ms,renderer:e?gl.getParameter(e.UNMASKED_RENDERER_WEBGL):gl.getParameter(gl.RENDERER),jsHeapBytes:window.performance.memory?.usedJSHeapSize??null,canvas:[s.canvas.width,s.canvas.height]};
  });
  const responses=requestLog.filter(r=>r.type==="response");
  return {firstLoadMs:firstLoad,legend,views,interaction,factor2,cameraHeight2,cameraHeight3,ramp2,ramp3,lightingOff,performance,external,errors,failures,requests:requestLog.filter(r=>r.type==="request").length,responseCount:responses.length,statusCounts:Object.fromEntries([...new Set(responses.map(r=>r.status))].map(s=>[s,responses.filter(r=>r.status===s).length])),terrainResponses:responses.filter(r=>r.url.includes(".terrain")).length};
}
