# Screenshots of a generated map from its ForgeCam viewpoints (Note actors with Tag=ForgeCam), optionally followed by
# a bot match and shots from bot views. Needs ForgeCam.u (Build-ForgeCam.ps1). The game opens a window and owns the
# screen for about a minute; it quits by itself after the last shot.
#   .\tools\mapgen\Shoot-Map.ps1 -Map DM-Name [-Bots 4 -BotSeconds 40] [-Width 1920 -Height 1080]
# UT2004.ini and User.ini stay untouched: the run uses copies in output\mapgen\ini with the window size set.
# Output: output\mapgen\shots\<Map>\NN-label.png (+ bot-N.png) and the ForgeCam lines of the log.
param([Parameter(Mandatory)][string]$Map, [int]$Bots = 0, [int]$BotSeconds = 0, [int]$Width = 1920,
      [int]$Height = 1080, [string]$Game = 'XGame.xDeathMatch', [string]$Root, [int]$TimeoutSec = 300)
$ErrorActionPreference = 'Stop'
$repo = Split-Path (Split-Path $PSScriptRoot)
if (-not $Root) { $Root = (Get-Content -LiteralPath (Join-Path $repo 'config.json') -Raw | ConvertFrom-Json).ut2004Root }
$sys = Join-Path $Root 'System'
if (Get-Process UT2004 -ErrorAction SilentlyContinue) { throw 'UT2004 is already running: close it first.' }
if (-not (Test-Path -LiteralPath (Join-Path $sys 'ForgeCam.u'))) { throw 'ForgeCam.u missing: run Build-ForgeCam.ps1' }
$iniDir = Join-Path $repo 'output\mapgen\ini'
New-Item -ItemType Directory -Force $iniDir | Out-Null
$ini = Join-Path $iniDir 'ForgeShoot.ini'
$userIni = Join-Path $iniDir 'ForgeShootUser.ini'
$out = foreach ($l in (Get-Content -LiteralPath (Join-Path $sys 'UT2004.ini'))) {
    if ($l -match '^WindowedViewportX=') { "WindowedViewportX=$Width" }
    elseif ($l -match '^WindowedViewportY=') { "WindowedViewportY=$Height" }
    elseif ($l -match '^StartupFullscreen=') { 'StartupFullscreen=False' }
    elseif ($l -match '^LocalMap=') { 'LocalMap=NoIntro.ut2' }
    else { $l }
}
Set-Content -LiteralPath $ini -Value $out -Encoding Ascii
Copy-Item -Force -LiteralPath (Join-Path $sys 'User.ini') $userIni
$shotDir = Join-Path $Root 'ScreenShots'
$start = Get-Date
# ${...}: PowerShell variable names may contain '?', so "$Map?Game" would be one (empty) variable
$url = "${Map}?Game=${Game}?SpectatorOnly=1?Mutator=ForgeCam.ForgeCamMut?ForgeSettle=6"
if ($Bots -gt 0) { $url += "?NumBots=${Bots}?ForgeBots=$([math]::Max(5, $BotSeconds))" }
else { $url += '?NumBots=0?MinPlayers=0' }   # without this the game may fill the match with bots
Write-Host "Starting UT2004 for the camera tour of $Map (its window takes the screen, it quits by itself)..."
$p = Start-Process -FilePath (Join-Path $sys 'UT2004.exe') -ArgumentList $url, '-windowed', "-ini=$ini",
    "-userini=$userIni", '-nosound' -WorkingDirectory $sys -PassThru
if (-not $p.WaitForExit($TimeoutSec * 1000)) {
    Stop-Process -Id $p.Id -Force
    Write-Warning "UT2004 did not quit within $TimeoutSec s (stopped)."
}
$log = Get-Content -LiteralPath (Join-Path $sys 'UT2004.log') -ErrorAction SilentlyContinue
$lines = @($log | Select-String -Pattern 'ForgeCam' | ForEach-Object Line)
$lines | Select-Object -Last 40
$log | Select-String -Pattern 'Critical|Error:|Warning: Failed' | Select-Object -Last 10 | ForEach-Object Line
$labels = @($lines | ForEach-Object { if ($_ -match 'ForgeCam (bot )?shot (\S+)\s*(.*)$') { if ($matches[1]) { "bot-$($matches[2])" } else { '{0:D2}-{1}' -f [int]$matches[2], $matches[3].Trim() } } })
# OldUnreal's patch saves PNG, the original game BMP
$shots = @(Get-ChildItem -LiteralPath $shotDir -File -ErrorAction SilentlyContinue |
           Where-Object { $_.Name -match '^Shot\d+\.(png|bmp)$' -and $_.LastWriteTime -gt $start } | Sort-Object LastWriteTime)
$dest = Join-Path $repo "output\mapgen\shots\$Map"
New-Item -ItemType Directory -Force $dest | Out-Null
Get-ChildItem -LiteralPath $dest -Filter '*.png' | Remove-Item
$py = @"
import sys
from PIL import Image
for src, dst in zip(sys.argv[1::2], sys.argv[2::2]):
    try:
        Image.open(src).convert('RGB').save(dst)
    except OSError:                     # the game quit while it still wrote the last picture
        print('skipped an unfinished picture:', dst)
"@
$pairs = @()
for ($i = 0; $i -lt $shots.Count; $i++) {
    $name = if ($i -lt $labels.Count) { $labels[$i] -replace '[^A-Za-z0-9_-]', '_' } else { "extra-$i" }
    $pairs += $shots[$i].FullName, (Join-Path $dest "$name.png")
}
if ($pairs) { python -c $py @pairs; $shots | Remove-Item }
"$($shots.Count) screenshots -> $dest"
