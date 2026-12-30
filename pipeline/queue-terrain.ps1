$ErrorActionPreference='Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$env:PYTHONUTF8='1'
$env:GDAL_CACHEMAX='160'
$env:OPENBLAS_NUM_THREADS='1'
$env:OMP_NUM_THREADS='1'
while((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory -lt 3145728 -or (Get-CimInstance Win32_Process -Filter "name='javaw.exe'" | Where-Object CommandLine -match 'net.minecraft.client.main.Main')){Start-Sleep 15}
& uv run --no-project --python 3.12 --with numpy==2.6.0 --with rasterio==1.5.2 --with quantized-mesh-encoder==0.5.0 python -m pipeline.terrain terrain --maxzoom 9
if($LASTEXITCODE -ne 0){throw 'Terrain generation failed; preserve outputs'}
