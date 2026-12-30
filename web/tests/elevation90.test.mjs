import test from 'node:test';
import assert from 'node:assert/strict';
import {queryElevation} from '../src/elevation90.ts';
const original=globalThis.fetch;
test('90m API returns original sample and labels native longitude spacing',async()=>{
 try{globalThis.fetch=async url=>{assert.ok(url.startsWith('/api/elevation?lon=124.25&lat=51.25'));return new Response(JSON.stringify({orthometric:639.68,geoid:4.98,ellipsoidal:644.66,centerLon:124.25,centerLat:51.25,source:'Copernicus GLO-90',spacing_lat_arcsec:3,spacing_lon_arcsec:4.5,geoid_interpolated:true,datum:'EGM2008',cell:{row:900,col:200,tile:'sample'}}));};const q=await queryElevation(124.25,51.25);assert.equal(q.spacing_lon_arcsec,4.5);assert.equal(q.source,'Copernicus GLO-90');}
 finally{globalThis.fetch=original;}
});
test('outside AOI is null, incorrect numeric result is rejected',async()=>{
 try{globalThis.fetch=async()=>new Response(JSON.stringify({orthometric:1,geoid:2,ellipsoidal:4,centerLon:100,centerLat:30,spacing_lat_arcsec:3,spacing_lon_arcsec:3}));assert.equal(await queryElevation(140,20),null);await assert.rejects(queryElevation(100,30));}
 finally{globalThis.fetch=original;}
});
