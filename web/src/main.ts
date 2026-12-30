import type * as CesiumTypes from "cesium";
import "./style.css";
import {queryElevation} from "./elevation90.ts";
import {TileSettle,PoseChange} from "./tile-settle.ts";
import {ELEVATION_STOPS,RAMP_WIDTH,rampCSS} from "./elevation-ramp.ts";
import {safeHeightForExaggeration,rampBoundsForExaggeration} from "./exaggeration.ts";
declare global {interface Window{Cesium:typeof CesiumTypes; CESIUM_BASE_URL:string; terrainQA?:{viewer:CesiumTypes.Viewer;goTo:(name:string)=>void;query:typeof queryElevation;loaded:()=>boolean};}}
const C=window.Cesium;
const el=<T extends HTMLElement=HTMLElement>(id:string)=>document.getElementById(id) as T;
const presets=[
 {id:"china",label:"全国总览",code:"70–140°E",lon:105,lat:34,height:7800000,pitch:-90},
 {id:"everest",label:"珠峰区域",code:"86.93°E",lon:86.925,lat:27.988,height:24000,pitch:-55},
 {id:"tibet",label:"青藏高原",code:"90°E",lon:90,lat:32,height:1150000,pitch:-72},
 {id:"sichuan",label:"四川盆地",code:"104°E",lon:104,lat:30.7,height:520000,pitch:-70},
 {id:"qinling",label:"秦岭",code:"108.50°E",lon:108.5,lat:34,height:24000,pitch:-62},
 {id:"plain",label:"华北平原",code:"116°E",lon:116,lat:38,height:420000,pitch:-72},
 {id:"tarim",label:"塔里木盆地",code:"83.50°E",lon:83.5,lat:39.5,height:720000,pitch:-70},
 {id:"turpan",label:"吐鲁番盆地",code:"89.20°E",lon:89.2,lat:42.8,height:35000,pitch:-65},
 {id:"northeast",label:"大兴安岭",code:"124.25°E",lon:124.25,lat:51.25,height:22000,pitch:-62},
 {id:"yangtze",label:"长江口",code:"122°E",lon:122,lat:31.3,height:220000,pitch:-75}
];
function ramp(){const canvas=document.createElement("canvas");canvas.width=RAMP_WIDTH;canvas.height=1;const ctx=canvas.getContext("2d")!;const grad=ctx.createLinearGradient(0,0,RAMP_WIDTH,0);for(const [height,color] of ELEVATION_STOPS)grad.addColorStop((height+11000)/20000,color);ctx.fillStyle=grad;ctx.fillRect(0,0,RAMP_WIDTH,1);return canvas;}
const fmt=(n:number)=>`${n.toLocaleString("zh-CN",{maximumFractionDigits:1,minimumFractionDigits:1})} m`;
async function init(){
 if(!C)throw Error("本地 CesiumJS 资源未载入");
 C.Ion.defaultAccessToken="";
 el("height-ramp").style.background=rampCSS();
 el("low-ramp").style.background=rampCSS(-150,300);
 const provider=await C.CesiumTerrainProvider.fromUrl("/terrain/",{requestVertexNormals:true,requestWaterMask:false});
 const viewer=new C.Viewer("map",{terrainProvider:provider,baseLayer:false,baseLayerPicker:false,geocoder:false,homeButton:false,sceneModePicker:false,navigationHelpButton:false,animation:false,timeline:false,fullscreenButton:false,infoBox:false,selectionIndicator:false,scene3DOnly:true,requestRenderMode:true,maximumRenderTimeChange:Infinity,showRenderLoopErrors:false});
 viewer.scene.globe.baseColor=C.Color.fromCssColorString("#7c9690");
 const elevationMaterial=C.Material.fromType("ElevationRamp",{minimumHeight:-11000,maximumHeight:9000,image:ramp()});
 viewer.scene.globe.material=elevationMaterial;
 viewer.scene.globe.enableLighting=true;viewer.scene.globe.showGroundAtmosphere=false;viewer.scene.globe.maximumScreenSpaceError=1.5;
 viewer.scene.verticalExaggeration=1;viewer.scene.verticalExaggerationRelativeHeight=0;
 viewer.clock.currentTime=C.JulianDate.fromIso8601("2026-06-21T04:00:00Z");viewer.clock.shouldAnimate=false;
 viewer.scene.backgroundColor=C.Color.fromCssColorString("#0d1d26");
 viewer.scene.fog.enabled=false;
 if(viewer.scene.skyBox)viewer.scene.skyBox.show=false;
 viewer.scene.screenSpaceCameraController.minimumZoomDistance=300;
 viewer.scene.screenSpaceCameraController.maximumZoomDistance=18000000;
 const list=el("presets");
 const settle=new TileSettle(1000);
 const poseChange=new PoseChange();
 let pending=0,sequence=0;
 function markPending(){
  settle.reset();
  el("loading").hidden=false;
  el("status").textContent="正在加载地形";
  viewer.scene.requestRender();
 }
 function clearQuery(){
  ++sequence;
  el("coordinates").textContent="点击地图查看原始样本";
  for(const k of ["height","ellipsoid","geoid"])el(k).textContent="—";
  el("sample-detail").textContent="陆地原始 DSM 样点 · 3角秒级；海域单独标注";
 }
 function goTo(id:string){
  const p=presets.find(p=>p.id===id);if(!p)return;
  markPending();clearQuery();
  // Center the region, not the camera position, when the view is tilted.
  viewer.camera.lookAt(C.Cartesian3.fromDegrees(p.lon,p.lat,0),new C.HeadingPitchRange(0,C.Math.toRadians(p.pitch),p.height));
  viewer.camera.lookAtTransform(C.Matrix4.IDENTITY);
  updateCamera();
  el("region").textContent=p.label;
  for(const b of Array.from(list.querySelectorAll("button")))b.setAttribute("aria-pressed",String(b.dataset.preset===id));
  viewer.scene.requestRender();
 }
 for(const p of presets){const b=document.createElement("button");b.dataset.preset=p.id;b.setAttribute("aria-pressed","false");b.append(document.createTextNode(p.label));const s=document.createElement("small");s.textContent=p.code;b.append(s);b.addEventListener("click",()=>goTo(p.id));list.append(b);}
 el<HTMLSelectElement>("exaggeration").addEventListener("change",e=>{
  const f=Number((e.target as HTMLSelectElement).value);
  const cam=viewer.camera,c=cam.positionCartographic;
  const safe=safeHeightForExaggeration(c.height,viewer.scene.verticalExaggeration,f);
  markPending();
  if(safe>c.height){
   cam.setView({destination:C.Cartesian3.fromRadians(c.longitude,c.latitude,safe),
    orientation:{heading:cam.heading,pitch:cam.pitch,roll:cam.roll}});
  }
  viewer.scene.verticalExaggeration=f;
  const [min,max]=rampBoundsForExaggeration(f);elevationMaterial.uniforms.minimumHeight=min;elevationMaterial.uniforms.maximumHeight=max;
  el("factor").textContent=`${f.toFixed(1)}×`;
  updateCamera();viewer.scene.requestRender();
 });
 el<HTMLInputElement>("lighting").addEventListener("change",e=>{viewer.scene.globe.enableLighting=(e.target as HTMLInputElement).checked;viewer.scene.requestRender();});
 const handler=new C.ScreenSpaceEventHandler(viewer.scene.canvas);
 handler.setInputAction(async (e:{position:CesiumTypes.Cartesian2})=>{
  const ray=viewer.camera.getPickRay(e.position);if(!ray)return;
  const picked=viewer.scene.globe.pick(ray,viewer.scene);if(!picked)return;
  const c=C.Cartographic.fromCartesian(picked);const lon=C.Math.toDegrees(c.longitude),lat=C.Math.toDegrees(c.latitude),n=++sequence;
  el("coordinates").textContent=`${lon.toFixed(5)}°E，${lat.toFixed(5)}°N`;
  el("height").textContent="…";el("ellipsoid").textContent="…";el("geoid").textContent="…";
  try {
   const v=await queryElevation(lon,lat);if(n!==sequence)return;
   if(!v){el("height").textContent="—";el("ellipsoid").textContent="—";el("geoid").textContent="—";el("sample-detail").textContent="超出全国精细取样范围";return;}
   el("height").textContent=fmt(v.orthometric);el("ellipsoid").textContent=fmt(v.ellipsoidal);el("geoid").textContent=fmt(v.geoid);
   el("sample-detail").textContent=`${v.source} · ${v.spacing_lat_arcsec}″ × ${v.spacing_lon_arcsec}″ · ${v.centerLon.toFixed(6)}°E，${v.centerLat.toFixed(6)}°N；原始样点，地球椭球高由插值大地水准面计算。`;
   if(v.render_coastal_source)el("sample-detail").textContent+=" 海面原始值保留；渲染使用ETOPO 30″海底过渡。";
  }catch(err){if(n===sequence)el("sample-detail").textContent=String(err);}
 },C.ScreenSpaceEventType.LEFT_CLICK);
 function updateCamera(){const c=viewer.camera.positionCartographic;el("camera").textContent=`视点 ${C.Math.toDegrees(c.longitude).toFixed(2)}°E / ${C.Math.toDegrees(c.latitude).toFixed(2)}°N · ${Math.round(c.height/1000)} km`;}
 viewer.camera.moveStart.addEventListener(()=>viewer.scene.requestRender());
 viewer.camera.moveEnd.addEventListener(()=>{updateCamera();viewer.scene.requestRender();});
 viewer.scene.globe.tileLoadProgressEvent.addEventListener((remaining:number)=>{
  pending=remaining;
  if(pending>0){settle.reset();el("status").textContent=`正在加载 · ${pending} 瓦片`;}
  viewer.scene.requestRender();
 });
 viewer.scene.postRender.addEventListener(()=>{
  const cam=viewer.camera,p=cam.positionWC,d=cam.directionWC,u=cam.upWC;
  const moved=poseChange.changed([p.x,p.y,p.z,d.x,d.y,d.z,u.x,u.y,u.z]);
  if(moved)markPending();
  const was=settle.loaded;
  const ready=settle.observe(pending,viewer.scene.globe.tilesLoaded&&!moved,performance.now());
  if(ready&&!was){el("loading").hidden=true;el("status").textContent="地形已加载";updateCamera();}
  else if(!ready){el("loading").hidden=false;viewer.scene.requestRender();}
 });
 provider.errorEvent.addEventListener(e=>{console.error("terrain request error",e);el("status").textContent="地形请求异常";});
 viewer.scene.renderError.addEventListener((_s,error)=>{console.error("render failure",error);el("status").textContent="渲染异常";el("loading").textContent=String(error);});
 window.terrainQA={viewer,goTo,query:queryElevation,loaded:()=>settle.loaded};
 goTo("china");updateCamera();viewer.scene.requestRender();
}
init().catch(e=>{console.error(e);el("status").textContent="载入异常";el("loading").textContent=String(e);});
