param(
 [Parameter(Mandatory=$true,Position=0)]
 [ValidateSet('doctor','download','preprocess','terrain','validate','build-web','start','stop','test','report','clean-temp')][string]$Command,
 [ValidateRange(1024,65535)][int]$Port=8120,
 [switch]$Apply
)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$root=(Get-Location).Path
foreach($d in @('reports','logs','manifests','data/raw','data/processed')){New-Item -ItemType Directory -Force $d|Out-Null}
$deps=@('--python','3.12','--with','numpy==2.6.0','--with','rasterio==1.5.2','--with','quantized-mesh-encoder==0.5.0')
function RunPy([string[]]$args2,[switch]$Test){
 $uvargs=@('run','--no-project')+$deps
 if($Test){$uvargs+=@('--with','pytest')}
 & uv @uvargs python @args2
 if($LASTEXITCODE-ne0){throw "Python command failed: $($args2 -join ' ')"}
}
function RunNpm([string[]]$args2){
 Push-Location web
 try{& npm @args2;if($LASTEXITCODE-ne0){throw "npm command failed: $($args2 -join ' ')"}}
 finally{Pop-Location}
}
function Listener{
 @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
}
$instance=Join-Path $root "reports/server-$Port.json"
switch($Command){
 'doctor' {
  & uv --version; & node --version; & npm --version
  RunPy @('-m','pipeline.dem','doctor')
 }
 'download' {
  foreach($kind in @('surface','geoid')){
   & pwsh -NoProfile -File pipeline/download.ps1 -Kind $kind
   if($LASTEXITCODE-ne0){throw "Download failed for $kind; resumable partial retained"}
  }
 }
 'preprocess' {RunPy @('-m','pipeline.dem','preprocess');RunPy @('-m','pipeline.elevation')}
 'terrain' {RunPy @('-m','pipeline.terrain','terrain','--maxzoom','9')}
 'validate' {RunPy @('-m','pipeline.validate');RunPy @('-m','pipeline.mesh_sample')}
 'build-web' {
  if(-not(Test-Path web/node_modules/cesium/package.json)){RunNpm @('ci')}
  RunNpm @('run','build')
 }
 'test' {RunPy @('-m','pytest','-q') -Test;RunNpm @('test');RunNpm @('run','check')}
 'start' {
  if(-not(Test-Path web/dist/index.html) -or -not(Test-Path data/terrain/layer.json)){throw 'Run preprocess, terrain, and build-web first'}
  $existing=Listener
  if($existing.Count){throw "Port $Port is already listening; leaving existing process untouched"}
  $python=(& uv python find 3.12 | Select-Object -Last 1).Trim()
  if(-not(Test-Path -LiteralPath $python)){throw 'Python 3.12 unavailable'}
  $p=Start-Process -FilePath $python -ArgumentList @('-m','pipeline.serve','--port',"$Port") -WorkingDirectory $root -WindowStyle Hidden -RedirectStandardOutput "logs/server-$Port.out.log" -RedirectStandardError "logs/server-$Port.err.log" -PassThru
  $limit=(Get-Date).AddSeconds(20)
  while(-not(Listener|Where-Object OwningProcess -eq $p.Id)){
   if($p.HasExited -or (Get-Date)-gt$limit){throw "Server start failed (see logs/server-$Port.err.log)"}
   Start-Sleep -Milliseconds 250
  }
  $actual=Get-CimInstance Win32_Process -Filter "ProcessId=$($p.Id)"
  @{pid=$p.Id;created=$actual.CreationDate.ToString('o');command=$actual.CommandLine;port=$Port}|ConvertTo-Json|Set-Content $instance -Encoding utf8
  $res=Invoke-WebRequest "http://127.0.0.1:$Port/terrain/layer.json" -UseBasicParsing
  if($res.StatusCode-ne200){throw 'Server did not expose terrain'}
  Write-Output "http://127.0.0.1:$Port/"
 }
 'stop' {
  if(-not(Test-Path $instance)){throw 'No CLI-owned instance record; leaving other processes untouched'}
  $m=Get-Content $instance -Raw|ConvertFrom-Json -DateKind String
  $p=Get-CimInstance Win32_Process -Filter "ProcessId=$($m.pid)"
  if(-not $p){Write-Output 'Server already stopped';break}
  if($p.CreationDate.ToString('o') -ne $m.created -or $p.CommandLine-ne$m.command -or $m.port-ne$Port -or -not(Listener|Where-Object OwningProcess -eq $m.pid)){throw 'Instance identity mismatch; leaving process untouched'}
  Stop-Process -Id $m.pid -ErrorAction Stop
  $limit=(Get-Date).AddSeconds(10)
  while(Listener|Where-Object OwningProcess -eq $m.pid){if((Get-Date)-gt$limit){throw 'Server still listening'};Start-Sleep -Milliseconds 250}
  Write-Output 'CLI-owned server stopped'
 }
 'report' {
  $r=[ordered]@{version='0.1.0';generated=(Get-Date).ToString('o');source=@{};reports=@{}}
  foreach($name in @('source','geoid','dem')){if(Test-Path "manifests/$name.json"){$r.source[$name]=Get-Content "manifests/$name.json" -Raw|ConvertFrom-Json -AsHashtable}}
  foreach($name in @('terrain-audit','terrain-progress','browser-qa/stable-qa-state')){if(Test-Path "reports/$name.json"){$r.reports[$name]=Get-Content "reports/$name.json" -Raw|ConvertFrom-Json -AsHashtable}}
  $r|ConvertTo-Json -Depth 20|Set-Content reports/cli-report.json -Encoding utf8
  Write-Output 'reports/cli-report.json (machine-local results)'
 }
 'clean-temp' {
  # Only byte-identical duplicate partials with a completed counterpart may be deleted.
  # Preserve incomplete downloads, progress files, and all successful data.
  $data=(Resolve-Path data).Path
  $rows=@()
  foreach($f in (Get-ChildItem -LiteralPath $data -Recurse -File|Where-Object {$_.Name -match '\.(part|partial|tmp)$'})){
   $final=$f.FullName -replace '\.(part|partial|tmp)$',''
   $safe=$false
   if(Test-Path -LiteralPath $final -PathType Leaf){
    $dest=Get-Item -LiteralPath $final
    if($dest.Length -eq $f.Length){$safe=(Get-FileHash -LiteralPath $f.FullName).Hash -eq (Get-FileHash -LiteralPath $dest.FullName).Hash}
   }
   $removed=$false
   if($Apply-and$safe){
    $actual=(Resolve-Path -LiteralPath $f.FullName).Path
    if(-not $actual.StartsWith($data+[IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)){throw 'Unexpected cleanup path'}
    Remove-Item -LiteralPath $actual -ErrorAction Stop
    $removed=$true
   }
   $rows+=@{name=$f.FullName.Substring($data.Length+1);bytes=$f.Length;safe_duplicate=$safe;removed=$removed}
  }
  @{dry_run=(-not$Apply);candidates=$rows}|ConvertTo-Json -Depth 4
 }
}
