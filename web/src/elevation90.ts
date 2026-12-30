export type Elevation90={orthometric:number;geoid:number;ellipsoidal:number;centerLon:number;centerLat:number;source:string;spacing_lat_arcsec:number;spacing_lon_arcsec:number;geoid_interpolated:boolean;datum:string;render_coastal_source?:string;render_coastal_orthometric?:number;cell:{col:number;row:number;tile?:string}};
export async function queryElevation(lon:number,lat:number):Promise<Elevation90|null>{
 if(!Number.isFinite(lon)||!Number.isFinite(lat)||lon<70||lon>=140||lat<=5||lat>55)return null;
 const r=await fetch(`/api/elevation?lon=${encodeURIComponent(lon)}&lat=${encodeURIComponent(lat)}`);
 if(!r.ok)throw Error(`Elevation API HTTP ${r.status}`);
 const v=await r.json() as Elevation90|null;
 if(v===null)return null;
 if(![v.orthometric,v.geoid,v.ellipsoidal,v.centerLon,v.centerLat,v.spacing_lat_arcsec,v.spacing_lon_arcsec].every(Number.isFinite)||Math.abs(v.ellipsoidal-v.orthometric-v.geoid)>1e-6)throw Error('Invalid elevation response');
 return v;
}
