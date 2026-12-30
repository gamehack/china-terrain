$ErrorActionPreference='Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
function State($s,$d){
 @{status=$s;detail=$d;pid=$PID;checked=(Get-Date).ToString('o')}|ConvertTo-Json|Set-Content reports/preprocess-state.json -Encoding utf8
}
try{
 State 'waiting-source' 'Wait for verified actual NOAA data, no duplicate downloads'
 while($true){
  if(Test-Path reports/download-state.json){$s=Get-Content reports/download-state.json -Raw -Encoding utf8|ConvertFrom-Json;if($s.status -eq 'interrupted'){throw "Source interrupted: $($s.detail)"};if($s.status -eq 'verified'){break}}
  Start-Sleep -Seconds 15
 }
 State 'waiting-resource' 'Wait for enough memory; no competing Minecraft client'
 while((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory -lt 2621440 -or (Get-Process javaw -EA SilentlyContinue)){Start-Sleep -Seconds 20}
 $env:GDAL_CACHEMAX='128'
 State 'preprocessing' 'Verify source then GDAL crop; independent dimension and coordinates'
 & uv run --no-project --python 3.12 python -m pipeline.dem preprocess
 if($LASTEXITCODE -ne 0 -or -not(Test-Path manifests/dem.json)){throw 'Preprocess failed; preserve output'}
 State 'verified' 'GDAL crop produced and geometric validation passed; sample and data audit still needed'
}catch{State 'interrupted' $_.Exception.Message;throw}
