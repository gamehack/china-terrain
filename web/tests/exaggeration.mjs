import test from "node:test";
import assert from "node:assert/strict";
import { safeHeightForExaggeration } from "../src/exaggeration.ts";
test("increasing vertical scale cannot strand camera inside highest terrain",()=>{
 assert.equal(safeHeightForExaggeration(12000,1,2),19500);
 assert.equal(safeHeightForExaggeration(5000,1,3),28500);
 assert.equal(safeHeightForExaggeration(100000,1,2),100000);
 assert.equal(safeHeightForExaggeration(22000,3,1),22000);
});
