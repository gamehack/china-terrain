import test from "node:test";
import assert from "node:assert/strict";
import { TileSettle } from "../src/tile-settle.ts";
test("camera change cannot inherit previous loaded state and needs stable frames",()=>{
 const t=new TileSettle(1000);
 t.reset();
 assert.equal(t.observe(0,true,100),false);
 assert.equal(t.observe(0,true,1100),true);
 t.reset();
 assert.equal(t.loaded,false);
 assert.equal(t.observe(0,true,1200),false);
 assert.equal(t.observe(3,false,1400),false);
 assert.equal(t.observe(0,true,1800),false);
 assert.equal(t.observe(0,true,2799),false);
 assert.equal(t.observe(0,true,2800),true);
 assert.equal(t.observe(1,true,2850),false);
});
