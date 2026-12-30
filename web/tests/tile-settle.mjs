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
import { PoseChange } from "../src/tile-settle.ts";
test("stationary floating-point camera jitter cannot keep reloading",()=>{
 const p=new PoseChange();
 const pose=(x,dx=0)=>[x,6400000,0,dx,0,-1,0,1,0];
 assert.equal(p.changed(pose(1234)),true);
 for(const d of [1e-8,1e-6,0.001,0.01])assert.equal(p.changed(pose(1234+d,1e-10)),false);
 assert.equal(p.changed(pose(1234.06)),true);
 assert.equal(p.changed(pose(1234.06,2e-7)),true);
 assert.equal(p.changed(pose(1234.06,2e-7)),false);
});
