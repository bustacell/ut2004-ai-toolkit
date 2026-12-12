# Compile the ForgeCam mutator (camera tour for generated maps) into <UT2004>\System\ForgeCam.u.
#   .\tools\mapgen\Build-ForgeCam.ps1
# ucc make compiles every EditPackages entry that has no .u yet. UT2004.ini stays untouched: the build uses a copy
# (output\mapgen\ini\ForgeMake.ini) with ForgeCam added. The source goes to <UT2004>\ForgeCam\Classes, where ucc
# looks for it. The game must not run (it would hold ForgeCam.u open).
param([string]$Root)
$ErrorActionPreference = 'Stop'
$repo = Split-Path (Split-Path $PSScriptRoot)
if (-not $Root) { $Root = (Get-Content -LiteralPath (Join-Path $repo 'config.json') -Raw | ConvertFrom-Json).ut2004Root }
$sys = Join-Path $Root 'System'
if (Get-Process UT2004 -ErrorAction SilentlyContinue) { throw 'UT2004 is running: close it first.' }
$src = Join-Path $Root 'ForgeCam\Classes'
New-Item -ItemType Directory -Force $src | Out-Null
Copy-Item -Force (Join-Path $PSScriptRoot 'ForgeCam\Classes\*.uc') $src
$iniDir = Join-Path $repo 'output\mapgen\ini'
New-Item -ItemType Directory -Force $iniDir | Out-Null
$ini = Join-Path $iniDir 'ForgeMake.ini'
$lines = Get-Content -LiteralPath (Join-Path $sys 'UT2004.ini')
$out = foreach ($l in $lines) { $l; if ($l -eq 'EditPackages=AssaultBP') { 'EditPackages=ForgeCam' } }
if (-not ($out -contains 'EditPackages=ForgeCam')) { throw 'EditPackages=AssaultBP not found in UT2004.ini' }
Set-Content -LiteralPath $ini -Value $out -Encoding Ascii
$u = Join-Path $sys 'ForgeCam.u'
if (Test-Path -LiteralPath $u) { Remove-Item -LiteralPath $u }
Push-Location $sys
try { & .\ucc.exe make "-ini=$ini" 2>&1 | Select-String -Pattern 'ForgeCam|Error|Warning|Success|Failure' | ForEach-Object Line }
finally { Pop-Location }
if (-not (Test-Path -LiteralPath $u)) { throw "ForgeCam.u was not built (see $sys\ucc.log)" }
"built $u"
