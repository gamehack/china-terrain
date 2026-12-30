param([ValidateSet('surface','geoid')][string]$Kind='surface')
$ErrorActionPreference='Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$cfg=Get-Content config/terrain-900m.yaml -Raw -Encoding utf8|ConvertFrom-Json
if($Kind -eq 'geoid'){
 $src=$cfg.geoid; $dest=Join-Path (Get-Location) 'data/raw/etopo-2022-30s-geoid.tif'
 $manifest='manifests/geoid.json'; $state='reports/geoid-download-state.json'
}else{
 $src=$cfg.source; $dest=Join-Path (Get-Location) 'data/raw/etopo-2022-30s.tif'
 $manifest='manifests/source.json'; $state='reports/download-state.json'
}
$partial="$dest.part"
function Write-State($status,$detail){@{status=$status;detail=$detail;pid=$PID;checked=(Get-Date).ToString('o');partial_bytes=if(Test-Path -LiteralPath $partial){(Get-Item -LiteralPath $partial).Length}else{0}}|ConvertTo-Json|Set-Content $state -Encoding utf8}
try {
 if(Test-Path -LiteralPath $dest){
  if(-not(Test-Path $manifest)){throw 'Existing source without manifest; inspect before reuse'}
  $m=Get-Content $manifest -Raw|ConvertFrom-Json
  if((Get-Item $dest).Length -ne $src.expected_bytes -or (Get-FileHash $dest).Hash.ToLowerInvariant() -ne $m.sha256){throw 'Existing source verification failed'}
  Write-State 'verified' 'Existing source and hash verified';exit 0
 }
 $argsCurl=@('--fail','--location','--retry','3','--connect-timeout','15','--continue-at','-','--output',$partial,'--silent','--show-error')
 if($env:CHINA_TERRAIN_HTTP_PROXY){$argsCurl+=@('--proxy',$env:CHINA_TERRAIN_HTTP_PROXY)}
 $argsCurl+=$src.url
 Write-State 'downloading' 'NOAA official GeoTIFF (resumable)'
 & curl.exe @argsCurl
 if($LASTEXITCODE -ne 0){throw "curl exit $LASTEXITCODE; partial preserved"}
 if((Get-Item -LiteralPath $partial).Length -ne $src.expected_bytes){throw 'Unexpected size, partial preserved'}
 $stream=[IO.File]::OpenRead($partial);try{$header=[byte[]]::new(4);[void]$stream.Read($header,0,4)}finally{$stream.Dispose()}
 $hex=[Convert]::ToHexString($header)
 if($hex -notin @('49492A00','4D4D002A','49492B00','4D4D002B')){throw "Not TIFF $hex"}
 $sha=(Get-FileHash -LiteralPath $partial -Algorithm SHA256).Hash.ToLowerInvariant()
 Move-Item -LiteralPath $partial -Destination $dest
 @{source=$src;sha256=$sha;bytes=(Get-Item -LiteralPath $dest).Length;received=(Get-Date).ToString('o');header=$hex;validation='size, TIFF magic, SHA256; GDAL structure/extent verification next'}|ConvertTo-Json -Depth 5|Set-Content $manifest -Encoding utf8
 Write-State 'verified' 'Source copy verified'
}catch{Write-State 'interrupted' $_.Exception.Message;throw}
