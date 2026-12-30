import test from "node:test";
import assert from "node:assert/strict";
import { ELEVATION_STOPS, RAMP_WIDTH, rampCSS } from "../src/elevation-ramp.ts";
test("altitude color ramp resolves low relief without a shoreline classification",()=>{
 assert.equal(ELEVATION_STOPS[0][0],-11000);
 assert.equal(ELEVATION_STOPS.at(-1)[0],9000);
 assert(ELEVATION_STOPS.some(s=>s[0]===-30));
 assert(ELEVATION_STOPS.some(s=>s[0]===30));
 assert(ELEVATION_STOPS.some(s=>s[0]===100));
 assert(RAMP_WIDTH>=2048);
 assert(ELEVATION_STOPS.every((s,i)=>i===0||s[0]>ELEVATION_STOPS[i-1][0]));
 assert(rampCSS().includes("linear-gradient"));
});
