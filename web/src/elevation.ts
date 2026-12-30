export type Cell = {col:number;row:number};
export type Elevation = {orthometric:number;geoid:number;ellipsoidal:number};
export function cellAt(lon:number,lat:number):Cell|null {
 if(!Number.isFinite(lon)||!Number.isFinite(lat)||lon<70||lon>=140||lat<=5||lat>55)return null;
 return {col:Math.floor((lon-70)*120+1e-8),row:Math.floor((55-lat)*120+1e-8)};
}
export function readBlock(bytes:ArrayBuffer,col:number,row:number):Elevation {
 const d=new DataView(bytes);
 if(bytes.byteLength<8||String.fromCharCode(d.getUint8(0),d.getUint8(1),d.getUint8(2),d.getUint8(3))!=="CTE1")throw Error("无效高程块");
 const w=d.getUint16(4,true),h=d.getUint16(6,true);
 if(w<1||w>256||h<1||h>256||bytes.byteLength!==8+w*h*8||col<0||col>=w||row<0||row>=h||!Number.isInteger(col)||!Number.isInteger(row))throw Error("高程块超出范围");
 const offset=8+(row*w+col)*8;
 const orthometric=d.getFloat32(offset,true),geoid=d.getFloat32(offset+4,true);
 if(!Number.isFinite(orthometric)||!Number.isFinite(geoid))throw Error("无效高程值");
 return {orthometric,geoid,ellipsoidal:orthometric+geoid};
}
const cache=new Map<string,ArrayBuffer>();
export async function queryElevation(lon:number,lat:number){
 const cell=cellAt(lon,lat);if(!cell)return null;
 const bx=Math.floor(cell.col/256),by=Math.floor(cell.row/256);
 const path=`/elevation/${bx}/${by}.bin`;
 let b=cache.get(path);
 if(!b){const r=await fetch(path);if(!r.ok)throw Error(`高程块 HTTP ${r.status}`);b=await r.arrayBuffer();if(cache.size>=12)cache.delete(cache.keys().next().value!);cache.set(path,b);}
 return {...readBlock(b,cell.col%256,cell.row%256),cell,centerLon:70+(cell.col+.5)/120,centerLat:55-(cell.row+.5)/120};
}
