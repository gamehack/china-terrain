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
