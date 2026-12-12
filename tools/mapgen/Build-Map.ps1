# Build a .t3d into a playable UT2004 map (.ut2): CSG, BSP, bot paths and lighting, then save.
#   .\Build-Map.ps1 -T3D output\mapgen\DM-AIFoundry.t3d -Map DM-AIFoundry
# UT2004's ucc has no command that builds maps, and its editor engine only works inside UnrealEd. So this script
# starts UnrealEd, puts "EXEC <command file>" into the command bar at the bottom of its window with window messages
# (no mouse or keyboard input, the window may stay in the background), waits for the saved map and closes UnrealEd.
# The command file runs MAP IMPORT, MAP REBUILD, BSP REBUILD, PATHS DEFINE, LIGHT APPLY and MAP SAVE.
# An UnrealEd that is already open stops the script: the import would replace whatever level is open there.
param([Parameter(Mandatory)][string]$T3D, [Parameter(Mandatory)][string]$Map, [string]$Root,
      [int]$TimeoutSec = 600, [string]$Pre)
# -Pre <file>: UnrealEd commands run before the import (photo_scene.py writes one that imports its paint textures
# into a package and saves it to Textures\, so the map can use them)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'UedWin.ps1')
$repo = Split-Path (Split-Path $PSScriptRoot)
if (-not $Root) {
    $cfg = Get-Content -LiteralPath (Join-Path $repo 'config.json') -Raw | ConvertFrom-Json
    $Root = $cfg.ut2004Root
}
$sys = Join-Path $Root 'System'
$ued = Join-Path $sys 'UnrealEd.exe'
if (-not (Test-Path -LiteralPath $ued)) { throw "UnrealEd.exe not found in $sys (config.json ut2004Root)" }
if (Get-Process UnrealEd -ErrorAction SilentlyContinue) {
    throw 'UnrealEd is open. Save your work and close it first: the build would replace the open level.'
}
if ($Map -notmatch '^[A-Za-z0-9_-]+$') { throw "Map name '$Map': letters, digits, - and _ only" }
$t3dFull = (Resolve-Path -LiteralPath $T3D).Path
if ($t3dFull -match '\s') { throw "The .t3d path must not contain spaces (UnrealEd's FILE= stops at the first one): $t3dFull" }
$out = Join-Path $Root "Maps\$Map.ut2"
if ($out -match '\s') { throw "The UT2004 folder must not contain spaces for this script: $Root" }

$work = Join-Path $repo 'output\mapgen'
New-Item -ItemType Directory -Force $work | Out-Null
$cmdFile = Join-Path $work "$Map.build.txt"
$preLines = if ($Pre) { @(Get-Content -LiteralPath $Pre) } else { @() }
Set-Content -LiteralPath $cmdFile -Encoding Ascii -Value @($preLines + @(
    "MAP IMPORT FILE=$t3dFull",
    'MAP REBUILD',
    'BSP REBUILD',
    'PATHS DEFINE',   # reachspecs between the placed nodes; PATHS BUILD would also place nodes itself and can loop
    'LIGHT APPLY',
    "MAP SAVE FILE=$out"))
if ($cmdFile -match '\s') { throw "The repository path must not contain spaces for this script: $cmdFile" }

$start = Get-Date
$logFile = Join-Path $sys 'UnrealEd.log'
Write-Host "Starting UnrealEd (its window opens for the build and closes again)..."
$p = Start-Process -FilePath $ued -WorkingDirectory $sys -PassThru
try {
    # wait for the editor frame and the command bar (the editable combo box in the bottom bar)
    $edit = $null
    $deadline = (Get-Date).AddSeconds(120)
    while (-not $edit -and (Get-Date) -lt $deadline) {
        Start-Sleep 2
        $c = @(Get-UedControls $p.Id)
        $bar = $c | Where-Object { $_.Class -eq 'UnrealEdUnrealWComboBox' -and
                                   [UedWin]::Cls([IntPtr]$_.Parent) -eq 'UnrealEdUnrealWBottomBarStandard' }
        foreach ($b in $bar) {
            $e = $c | Where-Object { $_.Parent -eq $b.H -and $_.Class -eq 'Edit' } | Select-Object -First 1
            if ($e) { $edit = [IntPtr]$e.H; break }
        }
    }
    if (-not $edit) { throw 'UnrealEd command bar not found (did the editor start?)' }
    Start-Sleep 3
    # the startup "Tip of the Day" box: press Close (it would not block the command, but keep the screen clean)
    foreach ($tip in (Get-UedControls $p.Id | Where-Object { $_.Class -eq '#32770' -and $_.Text -eq 'Tip of the Day' })) {
        $close = Get-UedControls $p.Id | Where-Object { $_.Parent -eq $tip.H -and $_.Text -eq 'Close' } | Select-Object -First 1
        if ($close) { [void][UedWin]::SendMessage([IntPtr]$close.H, 0xF5, [IntPtr]::Zero, [IntPtr]::Zero) }
    }
    [void][UedWin]::SendMessage($edit, 0x000C, [IntPtr]::Zero, "EXEC $cmdFile")      # WM_SETTEXT
    [void][UedWin]::PostMessage($edit, 0x0100, [IntPtr]0x0D, [IntPtr]0x001C0001)     # Enter: WM_KEYDOWN,
    [void][UedWin]::PostMessage($edit, 0x0102, [IntPtr]0x0D, [IntPtr]0x001C0001)     # WM_CHAR,
    [void][UedWin]::PostMessage($edit, 0x0101, [IntPtr]0x0D, [IntPtr]0xC01C0001)     # WM_KEYUP
    Write-Host "Building $Map (CSG, BSP, paths, lighting)..."
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    $done = $false
    while (-not $done -and (Get-Date) -lt $deadline) {
        Start-Sleep 2
        if ($p.HasExited) { throw "UnrealEd exited during the build (crash?), see $logFile" }
        if ((Test-Path -LiteralPath $out) -and (Get-Item -LiteralPath $out).LastWriteTime -gt $start) {
            $n1 = (Get-Item -LiteralPath $out).Length; Start-Sleep 2; $done = $n1 -eq (Get-Item -LiteralPath $out).Length
        }
    }
    if (-not $done) { throw "No saved map after $TimeoutSec s; UnrealEd left open for a look. Log: $logFile" }
} finally {
    if ($done) {
        [void]$p.CloseMainWindow()
        if (-not $p.WaitForExit(20000)) { Stop-Process -Id $p.Id -Force }
    }
}
$log = Get-Content -LiteralPath $logFile -ErrorAction SilentlyContinue
$log | Select-String -Pattern 'Built Paths|Rebuilding Bsp|Warning|Error|Critical' | Select-Object -Last 12 | ForEach-Object Line
"saved $out ($([math]::Round((Get-Item -LiteralPath $out).Length / 1KB)) KB)"
