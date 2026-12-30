# V0.2 native 90m-class upgrade

**This branch adds Copernicus GLO-90 native geographic terrain. See [V0.2 implementation and offline instructions](docs/v0.2-90m.md).** The original V0.1 documentation is retained below for data dependencies and the old viewer.

# China Terrain · 中国地理地形沙盘（V0.1.0）

A reproducible, offline CesiumJS terrain pipeline for the modern regional rectangle 70°–140°E / 5°–55°N. This is a terrain study, not an administrative-boundary, historic, navigation or imagery product. Elevation colors are not land cover or a precise shoreline.

## Data and accuracy

- NOAA NCEI [ETOPO 2022 v1](https://www.ncei.noaa.gov/products/etopo-global-relief-model), [DOI](https://doi.org/10.25921/fd45-gt74), 30 arc-second surface and companion geoid; metadata and verified checksums are kept in generated manifests. 8,400 × 6,000 source cells, 50.4 million total. Longitudinal sample spacing varies with latitude; about 927 m at the equator (around 750 m east-west at 36°N), not 900 m uniformly.
- EGM2008 orthometric source H (EPSG:3855) and geoid N are retained individually. Rendering on WGS84 uses H+N, preserving negative source elevation. A click returns the nearest source **cell**, not a surveyed summit, water depth measurement, or interpolated rendered vertex.
- Geographic TMS quantized-mesh levels 0–9, real global coarse levels 0–4, region-intersecting finer tiles, nested 65×65 vertex lattices. The Windows-native Python encoder (`quantized-mesh-encoder==0.5.0` plus explicit quantization, checked HOP, topology and oct-normal implementation) is the chosen working CTB alternative; CTB was not used.
- All 39,065 terrain tiles decode and pass availability structure checks. Independent sampled source quantization, same-level edge, parent-child and coarse-fine results are reported by `pipeline.validate`; these compare engineering encoding, not survey accuracy. Cesium highest-level mesh interpolation is checked using `pipeline.mesh_sample` and browser QA; raw cell and mesh are not interchangeable.
- No paid APIs, no Cesium ion, no external textures/CDN, no public server. The offline UI includes nine camera presets, drag/pan/zoom/orbit, original cell query, 1.0 default vertical exaggeration, optional scaling and lighting. The initial loader requires continuous stable tiles rather than a transient zero queue.

## Reproduce on Windows

PowerShell 7.5+ (commands use `ConvertFrom-Json -DateKind String`), uv/Python 3.12, GDAL command-line utilities (QGIS or equivalent), Node 24 and npm. Install these dependencies separately if unavailable. Set optional `CHINA_TERRAIN_GDAL_BIN` for a nonstandard GDAL location, and optional `CHINA_TERRAIN_HTTP_PROXY` for an existing authorized network route. No proxy is required unless your connection cannot reach NOAA.

```powershell
./china-terrain.ps1 doctor
./china-terrain.ps1 download
./china-terrain.ps1 preprocess
./china-terrain.ps1 terrain
./china-terrain.ps1 validate
./china-terrain.ps1 build-web
./china-terrain.ps1 test
./china-terrain.ps1 start
# Open http://127.0.0.1:8120/
./china-terrain.ps1 report
./china-terrain.ps1 stop
./china-terrain.ps1 clean-temp       # dry-run
```

Downloads use official source URL, expected size, TIFF magic, SHA256, and resumable partials. Generation is resumable only when source+encoder signatures agree. Preserve mismatching files for diagnosis rather than overwrite. `clean-temp -Apply` is restricted to byte-identical duplicate partials with a complete counterpart; incomplete downloads are retained. The local server binds only 127.0.0.1, never overwrites occupied ports, and stops only CLI-owned matching processes. For an alternate port pass `-Port 8121` to start or stop.

## Restore supplied offline data

Download all archive parts, manifest and `join_archive_parts.py` into one directory, run the join script with Python 3.12, verify the complete archive SHA, then extract into a fresh project checkout. It contains the verified processed DEM, prebuilt runtime terrain/elevation blocks, configuration, source manifests and data audit. The two official global TIFF files are not duplicated in this archive: retrieve with `download` for a full rebuild. To start with the prebuilt archive, install npm dependencies/build web, then start; no new DEM processing or Internet is required for the viewer after its assets are installed.

## Source vs generated artifacts

Only source/config/tests/technical docs are tracked in Git. Data, outputs, credentials, local logs and browser captures stay out of version control. See [approved scope](docs/approved-spec.md) and [implementation plan](docs/superpowers/plans/2026-12-30-china-terrain.md). The reproducible browser QA scenario (run with the Playwright CLI and a GPU-capable browser) is tests/browser-qa.js; reports include actual screenshots, memory, latency, network and rendering results. Browser QA is separate from the unit test command. No public deployment.


For a browser re-check, from repository root with the loopback service running and Playwright CLI available, create reports/browser-qa/accepted4, then open a headless session and run the scenario via

    npx --yes --package @playwright/cli playwright-cli -s=china-terrain-qa open about:blank
    npx --yes --package @playwright/cli playwright-cli -s=china-terrain-qa run-code --filename tests/browser-qa.js
    npx --yes --package @playwright/cli playwright-cli -s=china-terrain-qa close
