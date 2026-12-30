async (page) => {
  const references=/*INDEPENDENT_REFERENCE*/null;
  if(!Array.isArray(references)||references.length!==10)throw Error('Generate independent native/mesh references first');
  const high='http://127.0.0.1:8125',control='http://127.0.0.1:8120',dir='reports/browser-qa90/';
  let origin=high,phase='90m';const requests=[],responses=[],external=[],errors=[],failures=[];
  page.on('request',r=>requests.push({phase,url:r.url()}));page.on('response',r=>responses.push({phase,url:r.url(),status:r.status()}));page.on('requestfailed',r=>failures.push({phase,url:r.url(),error:r.failure()?.errorText}));page.on('pageerror',e=>errors.push({phase,error:String(e)}));page.on('console',m=>{if(['error','warning'].includes(m.type()))errors.push({phase,error:m.type()+': '+m.text()})});
  await page.route('**/*',r=>{const u=r.request().url();if(u.startsWith(origin+'/')||u.startsWith('blob:')||u.startsWith('data:'))return r.continue();external.push({phase,url:u});return r.abort()});
  const cdp=await page.context().newCDPSession(page);await cdp.send('Network.enable');await cdp.send('Network.setCacheDisabled',{cacheDisabled:true});
  await page.goto('about:blank');await page.setViewportSize({width:1440,height:900});
  const controlChecks=[];
  const waitLoaded=async()=>{
    // V0.1 is a frozen comparison, not the implementation under test. Its
    // legacy moveStart/moveEnd loader can reset for floating point motion.
    // Independently verify actual renderer queue AND true camera stability.
    // Never change its UI, and report legacy overlay status rather than hide it.
    if(phase==='900m-control'){
      await page.waitForFunction(()=>window.terrainQA?.viewer.scene.globe.tilesLoaded,{},{timeout:120000});
      const result=await page.evaluate(async()=>{
        const q=window.terrainQA,v=q.viewer,s=v.scene;let previous,stableStart=0,events=0,frames=0,uiLoadedFrames=0;const stop=v.camera.moveStart.addEventListener(()=>events++);
        const started=performance.now();
        try{
          while(performance.now()-started<30000){
            s.requestRender();await new Promise(r=>requestAnimationFrame(r));
            const now=performance.now(),p=v.camera.positionWC,d=v.camera.directionWC,pose=[p.x,p.y,p.z,d.x,d.y,d.z];
            const realMove=!previous||Math.hypot(...pose.slice(0,3).map((x,i)=>x-previous[i]))>.05||Math.hypot(...pose.slice(3).map((x,i)=>x-previous[i+3]))>1e-7;
            if(realMove||!s.globe.tilesLoaded)stableStart=0;else if(!stableStart)stableStart=now;
            previous=pose;frames++;if(q.loaded())uiLoadedFrames++;
            if(stableStart&&now-stableStart>=1800){
              return {stableMs:now-stableStart,events,frames,uiLoadedFrames,uiLoaded:q.loaded(),overlayHidden:document.querySelector('#loading').hidden,tilesLoaded:s.globe.tilesLoaded};
            }
          }throw Error('Frozen control actual queue/pose not stable');
        }finally{stop()}
      });
      controlChecks.push(result);return;
    }
    const deadline=Date.now()+180000;
    while(Date.now()<deadline){
      await page.waitForFunction(()=>window.terrainQA?.viewer.scene.globe.tilesLoaded&&window.terrainQA.loaded(),{},{timeout:180000});
      if(await page.evaluate(async()=>{const t=performance.now();while(performance.now()-t<500){window.terrainQA.viewer.scene.requestRender();await new Promise(r=>requestAnimationFrame(r));if(!window.terrainQA.loaded()||!window.terrainQA.viewer.scene.globe.tilesLoaded)return false}return true}))return;
    }throw Error('Tile queue not stable in '+phase+' at '+page.url());
  };
  const validateLayer=async(expected)=>{const actual=await page.evaluate(async()=>({url:location.origin,layer:await(await fetch('/terrain/layer.json')).json()}));if(actual.url!==origin||actual.layer.maxzoom!==expected)throw Error('Wrong origin or LOD: '+JSON.stringify({url:actual.url,max:actual.layer.maxzoom}));if(expected===12&&!actual.layer.attribution.includes('Copernicus WorldDEM'))throw Error('Missing adapted-data notice');return {url:actual.url,max:actual.layer.maxzoom,attribution:actual.layer.attribution}};
  const start=Date.now();await page.goto(high+'/',{waitUntil:'domcontentloaded'});const highLayer=await validateLayer(12);await waitLoaded();const firstLoadMs=Date.now()-start;
  // Fail before any capture if a native inland location cannot be independently proven.
  const proof=references.find(r=>r.name==='everest');
  const preflight=await page.evaluate(async({lon,lat})=>{const q=await window.terrainQA.query(lon,lat);const p=window.Cesium.Cartographic.fromDegrees(lon,lat);const a=window.terrainQA.viewer.terrainProvider.availability;return {q,available:a.computeMaximumLevelAtPosition(p)}},proof);
  if(preflight.available!==12||preflight.q.source!=='Copernicus GLO-90'||Math.abs(preflight.q.orthometric-proof.source.orthometric)>1e-6)throw Error('Native Copernicus L12 proof failed '+JSON.stringify(preflight));
  await page.screenshot({path:dir+'00-90m-china.png'});
  const views=[];
  const setView=async(lon,lat,range,pitch)=>{await page.evaluate(({lon,lat,range,pitch})=>{const C=window.Cesium,v=window.terrainQA.viewer;v.scene.verticalExaggeration=1;v.scene.globe.enableLighting=true;v.scene.globe.maximumScreenSpaceError=1.5;v.camera.lookAt(C.Cartesian3.fromDegrees(lon,lat,0),new C.HeadingPitchRange(0,C.Math.toRadians(pitch),range));v.camera.lookAtTransform(C.Matrix4.IDENTITY);v.scene.requestRender()},{lon,lat,range,pitch});await waitLoaded()};
  for(const ref of references){
    const t=Date.now();if(ref.name==='offshore')await setView(ref.lon,ref.lat,110000,-80);else{await page.locator(`button[data-preset="${ref.name}"]`).click();await waitLoaded()}
    const state=await page.evaluate(async({lon,lat})=>{const C=window.Cesium,v=window.terrainQA.viewer,q=await window.terrainQA.query(lon,lat),p=C.Cartographic.fromDegrees(lon,lat),mesh=await C.sampleTerrainMostDetailed(v.terrainProvider,[p],true);return {q,meshHeight:mesh[0].height,available:v.terrainProvider.availability.computeMaximumLevelAtPosition(p),camera:[C.Math.toDegrees(v.camera.positionCartographic.longitude),C.Math.toDegrees(v.camera.positionCartographic.latitude),v.camera.positionCartographic.height]}},ref);
    if(state.available!==12||state.q.source!==ref.source.source||Math.abs(state.q.orthometric-ref.source.orthometric)>1e-6||Math.abs(state.q.geoid-ref.source.geoid)>1e-6||Math.abs(state.meshHeight-ref.meshHeight)>.1)throw Error('Independent source/mesh mismatch '+JSON.stringify({ref,state}));
    const box=await page.locator('#map').boundingBox();const [clickResponse]=await Promise.all([page.waitForResponse(r=>r.url().startsWith(high+'/api/elevation?')&&r.status()===200,{timeout:25000}),page.mouse.click(box.x+box.width/2,box.y+box.height/2)]);const clicked=await clickResponse.json();if(!clicked||!Number.isFinite(clicked.orthometric))throw Error('Actual map click returned no elevation');
    await page.waitForFunction(q=>document.querySelector('#height')?.textContent===q.orthometric.toLocaleString('zh-CN',{minimumFractionDigits:1,maximumFractionDigits:1})+' m'&&document.querySelector('#sample-detail')?.textContent?.startsWith(q.source),clicked,{timeout:20000});const ui=await page.locator('#sample-detail').textContent();if(ref.name==='offshore'&&!ui.includes('NOAA ETOPO 2022 fallback'))throw Error('Offshore fallback UI not marked');
    await waitLoaded();await page.screenshot({path:dir+'90m-'+ref.name+'.png'});views.push({name:ref.name,seconds:(Date.now()-t)/1000,source:state.q,meshHeight:state.meshHeight,meshDelta:Math.abs(state.meshHeight-ref.meshHeight),available:state.available,clicked,ui:ui.split(' · ')[0],camera:state.camera});
  }
  // Close actual same-view 1x comparisons, cold dynamic tile time measured separately.
  const matched=[['everest',86.925,27.988,24000,-55],['qinling',108.5,34.,18000,-62],['northeast',124.25,51.25,18000,-62]];
  let close=[];for(const [name,lon,lat,range,pitch] of matched){const t=Date.now();await setView(lon,lat,range,pitch);await page.screenshot({path:dir+'comparison-90m-'+name+'.png'});close.push({name,seconds:(Date.now()-t)/1000,range,pitch})}
  await page.locator('button[data-preset="everest"]').click();await waitLoaded();const screen=await page.locator('#map').boundingBox(),camera=()=>page.evaluate(()=>{const c=window.terrainQA.viewer.camera.positionCartographic;return [c.longitude,c.latitude,c.height]});const initial=await camera();await page.mouse.move(screen.x+screen.width*.5,screen.y+screen.height*.5);await page.mouse.wheel(0,-400);await page.waitForFunction(h=>Math.abs(window.terrainQA.viewer.camera.positionCartographic.height-h)>10,initial[2],{timeout:20000});await waitLoaded();const zoomed=await camera();await page.mouse.move(screen.x+screen.width*.52,screen.y+screen.height*.5);await page.mouse.down();await page.mouse.move(screen.x+screen.width*.62,screen.y+screen.height*.54,{steps:15});await page.mouse.up();await page.waitForFunction(v=>{const c=window.terrainQA.viewer.camera.positionCartographic;return Math.hypot(v[0]-c.longitude,v[1]-c.latitude)>1e-6},zoomed,{timeout:20000});await waitLoaded();const panned=await camera();
  const pitchBefore=await page.evaluate(()=>window.terrainQA.viewer.camera.pitch);await page.mouse.move(screen.x+screen.width*.5,screen.y+screen.height*.5);await page.mouse.down({button:'middle'});await page.mouse.move(screen.x+screen.width*.5,screen.y+screen.height*.57,{steps:12});await page.mouse.up({button:'middle'});await page.waitForFunction(p=>Math.abs(window.terrainQA.viewer.camera.pitch-p)>1e-4,pitchBefore,{timeout:20000});await waitLoaded();const pitchAfter=await page.evaluate(()=>window.terrainQA.viewer.camera.pitch);
  const scales=[];for(const factor of ['2','3']){await page.locator('#exaggeration').selectOption(factor);await waitLoaded();const v=await page.evaluate(()=>({factor:window.terrainQA.viewer.scene.verticalExaggeration,range:[window.terrainQA.viewer.scene.globe.material.uniforms.minimumHeight,window.terrainQA.viewer.scene.globe.material.uniforms.maximumHeight]}));if(v.factor!==Number(factor)||v.range[0]!==-11000*Number(factor)||v.range[1]!==9000*Number(factor))throw Error('Exaggeration changed physical color legend');scales.push(v);await page.screenshot({path:dir+'90m-exaggeration-'+factor+'.png'})}
  await page.locator('#exaggeration').selectOption('1');await page.locator('#lighting').uncheck();const lightingOff=await page.evaluate(()=>window.terrainQA.viewer.scene.globe.enableLighting);if(lightingOff!==false)throw Error('Lighting switch failed');await page.locator('#lighting').check();await page.locator('button[data-preset="everest"]').click();await waitLoaded();
  console.log('90m actual views, position, interaction and scale checks reached performance');
  const performance=await page.evaluate(async()=>{const s=window.terrainQA.viewer.scene,old=s.requestRenderMode;s.requestRenderMode=false;let frames=0;const off=s.postRender.addEventListener(()=>frames++);const t=window.performance.now();await new Promise(r=>setTimeout(r,8000));off();s.requestRenderMode=old;s.requestRender();const ms=window.performance.now()-t,gl=s.context._gl,e=gl.getExtension('WEBGL_debug_renderer_info');return {frames,ms,fps:frames*1000/ms,renderer:e?gl.getParameter(e.UNMASKED_RENDERER_WEBGL):gl.getParameter(gl.RENDERER),jsHeapBytes:window.performance.memory?.usedJSHeapSize??null,canvas:[s.canvas.width,s.canvas.height]}});
  // Warm-repeat timing on a fresh browser scene with browser HTTP cache still disabled.
  await page.goto(high+'/',{waitUntil:'domcontentloaded'});await validateLayer(12);await waitLoaded();const warmStart=Date.now();await page.locator('button[data-preset="everest"]').click();await waitLoaded();const warmEverestMs=Date.now()-warmStart;
  // Preserve old viewer only as explicit control. Same source-independent camera/lighting/SSE.
  console.log('90m all data and interaction checks passed; compare frozen 900m control');
  origin=control;phase='900m-control';await page.goto(control+'/',{waitUntil:'domcontentloaded'});const controlLayer=await validateLayer(9);await waitLoaded();for(const [name,lon,lat,range,pitch] of matched){await setView(lon,lat,range,pitch);await page.screenshot({path:dir+'comparison-900m-'+name+'.png'})}
  const highResponses=responses.filter(r=>r.phase==='90m'),l12=highResponses.filter(r=>/\/terrain\/12\/\d+\/\d+\.terrain/.test(r.url));if(!l12.length)throw Error('No actual L12 responses');
  const result={highLayer,controlLayer,controlChecks,preflight,firstLoadMs,warmEverestMs,views,close,interaction:{initial,zoomed,panned,pitchBefore,pitchAfter},scales,lightingOff,performance,external,errors,failures,requests:requests.length,responses:responses.length,l12Responses:l12.length,statusCounts:Object.fromEntries([...new Set(responses.map(r=>r.status))].map(s=>[s,responses.filter(r=>r.status===s).length]))};
  return result;
}
