# China Terrain 900m V0.1 Implementation Plan

> Execute task-by-task, test-first, verify actual artifacts for each milestone.
**Goal:** reproducible offline national terrain map with real ETOPO data.
**Architecture:** raw -> GDAL cropped DEM -> multi-LOD geographic Quantized Mesh -> static same-origin CesiumJS. Terrain and viewer decoupled, native Windows fallback for resource efficiency.
**Tech stack:** Python 3.12, GDAL, pinned CTB or verified equivalent, Node LTS/TypeScript/Vite/CesiumJS, local static service, Playwright.
**Spec:** docs/approved-spec.md.

## Global constraints
- 70–140 E, 5–55 N, 30 arc-second ETOPO 2022 surface, preserve negative heights and provenance, 8400×6000 crop.
- Offline after build, no ion/CDN; no public deployment or external paid dependency.
- Cache only when validated, resumable partials, actual automatic CLI. No raw/processed/tiles/runtime reports/secrets in Git.
- Do not interfere with other HPX projects; native existing GDAL until resources allow CTB, verify actual format, choose documented fallback if needed.
## Review focus
- Partial/corrupt or wrong raster and mislabeled vertical datum; verify headers and full hash.
- Quantized Mesh root coverage (EPSG:4326 two roots), available ranges, edges at mixed levels, signed heights, indices, normals, encoding headers.
- Browser never reaches internet or ion; distinguish original orthometric elevation from rendered ellipsoidal estimate.
- Lock/copy/partial outputs recover without overwriting valid artifacts.
- Actual national/representative regional visual and performance checks; do not equate passing mathematical validation with browser acceptance.

## Tasks
- [ ] M0: environment doctor, existing tool versions and official source probe. Verify actual GDAL and free disk; pin dependencies without installing duplicates.
- [ ] M1: download CLI with resume; test valid existing cache vs truncated/stale data and wrong content type/header. Expected official byte length 1,585,813,987 as observed; record digest, URL, timestamp, source metadata. Retain raw.
- [ ] M2: preprocess CLI with GDAL crop, independently assert dimensions, affine bounds, no missing samples, negatives, source vs sample; tests for shifted grid and error.
- [ ] M3: CTB --help/compatible small real tile and layer.json; verify actual sample decode and edge. Generate levels 0–9 with limited resources; fallback only to tested Quantized Mesh tool. Verify files, available ranges, parent/child and border samples, gzipped tile decoding and normals. No false flat terrain substituted for missing region. Report root outside scope.
- [ ] M4: frontend Vite build and local HTTP server with correct gzip only for gzipped terrain, same origin; offline asset packaging and request inspection.
- [ ] M5–M7: camera region presets, default vertical factor 1, elevation gradient and lighting, picked coordinates/elevation, target local Chinese-friendly controls. Test real map in browser with ground views in eight representative areas, sign and height comparisons, rendering sanity.
- [ ] M8: unified CLI / Makefile, repeatability via manifests+checksums; test interrupted/duplicate, clean only explicit regenerable temp; publish source only to specified repo, private artifacts.
- [ ] Final: real 8 region screenshots, network trace no external request/errors, actual first load/FPS/memory and request success, documentation of limitation and current state, private files, user acceptance.
