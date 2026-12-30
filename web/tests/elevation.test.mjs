import test from "node:test";
import assert from "node:assert/strict";
import {cellAt,readBlock} from "../src/elevation.ts";
test("cell centers and boundaries",()=>{
 assert.deepEqual(cellAt(70,55),{col:0,row:0});
 assert.deepEqual(cellAt(86.925,27.988),{col:2031,row:3241});
 assert.equal(cellAt(140,20),null);
 assert.equal(cellAt(90,5),null);
});
test("original H + N at clicked cell",()=>{
 const bytes=new ArrayBuffer(8+2*2*8),d=new DataView(bytes);
 for (const [i,v] of [..."CTE1"].entries()) d.setUint8(i,v.charCodeAt(0));
 d.setUint16(4,2,true);d.setUint16(6,2,true);
 d.setFloat32(8+3*8,-128,true);d.setFloat32(12+3*8,-66,true);
 assert.deepEqual(readBlock(bytes,1,1),{orthometric:-128,geoid:-66,ellipsoidal:-194});
 assert.throws(()=>readBlock(bytes,2,1));
});
