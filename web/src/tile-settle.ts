/** Treat zero queued tiles as provisional until it remains true across frames. */
export class TileSettle {
 private since: number | null=null;
 loaded=false;
 private readonly stableMs:number;
 constructor(stableMs=1000){this.stableMs=stableMs;}
 reset(){this.since=null;this.loaded=false;}
 observe(pending:number,tilesLoaded:boolean,now:number){
  if(pending!==0||!tilesLoaded){this.reset();return false;}
  if(this.since===null)this.since=now;
  this.loaded=now-this.since>=this.stableMs;
  return this.loaded;
 }
}

/** Cesium may emit moveStart/moveEnd repeatedly for sub-millimeter changes.
 * Compare actual camera pose with the last meaningful pose instead. */
export class PoseChange {
 private last:number[]|null=null;
 changed(pose:number[]):boolean {
  if(pose.length!==9||pose.some(v=>!Number.isFinite(v)))return true;
  const old=this.last;
  const meaningful=!old||Math.hypot(...pose.slice(0,3).map((v,i)=>v-old[i]))>0.05||
   Math.hypot(...pose.slice(3).map((v,i)=>v-old[i+3]))>1e-7;
  if(meaningful)this.last=pose.slice();
  return meaningful;
 }
}
