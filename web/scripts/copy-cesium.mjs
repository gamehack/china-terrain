import {cp,mkdir} from "node:fs/promises";
import {resolve} from "node:path";
const source=resolve("node_modules/cesium/Build/Cesium");
const dest=resolve("dist/cesium");
await mkdir(dest,{recursive:true});
for(const name of ["Cesium.js","Assets","Workers","ThirdParty","Widgets"]){
 await cp(resolve(source,name),resolve(dest,name),{recursive:true});
}
