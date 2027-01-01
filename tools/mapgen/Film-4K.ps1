# A camera move filmed in the running game in 3840x2160, whatever screen you have: for every picture of the film the
# world stands still while the game window draws it in four pieces, and tile_shot.py joins them. Every picture is there,
# evenly spaced, also on a slow PC. Needs ForgeCam.u (Build-ForgeCam.ps1), FFmpeg and Python with opencv-python.
#   python tools\shotfile.py smooth views.txt move.shot.json --seconds 8 --map DM-Name      (a few viewpoints -> a move)
#   .\tools\mapgen\Film-4K.ps1 -Shot move.shot.json [-Map DM-Name] [-Bots 6 -Skill 7] [-Settle 8] [-Speed 1]
# -Settle: seconds of play before the film starts. -Speed 0.5: the world moves at half speed, the camera as planned.
# -Grid 3: nine pieces, sharper edges, about twice the time. -Fps 60: other picture rate than the shot has.
# -Mutators 'Pkg.Class,Pkg.Class': your own mutators, for example one that places actors. -Options '?Key=Value': more URL options.
# -Pictures: PNG files instead of an MP4. -NoWiden: for old patches whose view does not get wider on wide screens.
# No sound: the game does not run at its normal speed. The window stays in front (a covered one is slowed down), and
# the PC can't be used for anything else on that screen.
# UT2004.ini, User.ini and your own screenshots stay untouched: the game runs from output\mapgen\run, a folder of links
# to the real one with its own ScreenShots folder, with copies of the .ini files.
# Output: output\mapgen\film\<Map>\<shot>-<time>.mp4, with .log.txt (the level time of every picture, warnings).
param([Parameter(Mandatory)][string]$Shot, [string]$Map, [int]$Bots = 0, [ValidateRange(0, 7)][int]$Skill = 6,
      [ValidateRange(1, 600)][int]$Settle = 8, [ValidateRange(0.05, 1)][double]$Speed = 1, [ValidateRange(1, 4)][int]$Grid = 2,
      [string]$Size = '3840x2160', [int]$Fps = 0, [int]$Width = 1920, [int]$Height = 1080, [int]$Crf = 14,
      [string]$Game = 'XGame.xDeathMatch', [string]$Mutators = '', [string]$Options = '', [string]$OutDir, [string]$Root,
      [switch]$Pictures, [switch]$NoWiden)
$ErrorActionPreference = 'Stop'
$repo = Split-Path (Split-Path $PSScriptRoot)
if (-not $Root) { $Root = (Get-Content -LiteralPath (Join-Path $repo 'config.json') -Raw | ConvertFrom-Json).ut2004Root }
$Root = (Get-Item -LiteralPath $Root).FullName.TrimEnd('\')
$sys = Join-Path $Root 'System'
if (Get-Process UT2004 -ErrorAction SilentlyContinue) { throw 'UT2004 is already running: close it first.' }
$package = Join-Path $sys 'ForgeCam.u'
if (-not (Test-Path -LiteralPath $package) -or -not ([Text.Encoding]::ASCII.GetString([IO.File]::ReadAllBytes($package))).Contains('ForgeTiles')) {
    throw 'ForgeCam.u is missing or older than this script: run Build-ForgeCam.ps1'
}
foreach ($c in 'python', 'ffmpeg') { if (-not (Get-Command $c -ErrorAction SilentlyContinue)) { throw "$c not found on PATH" } }
$shotFile = (Get-Item -LiteralPath $Shot).FullName
if (-not $Map) { $Map = (Get-Content -LiteralPath $shotFile -Raw | ConvertFrom-Json).map }
if (-not $Map) { throw 'The shot names no map: add -Map DM-Name' }
if (-not (Test-Path -LiteralPath (Join-Path $Root "Maps\$Map.ut2"))) { throw "no map $Map in $Root\Maps" }

# the picture plan and the .ini copies
$iniDir = Join-Path $repo 'output\mapgen\ini'
New-Item -ItemType Directory -Force $iniDir | Out-Null
$plan = Join-Path $iniDir 'Forge4K.plan.json'; $lines = Join-Path $iniDir 'Forge4K.lines.txt'
$ini = Join-Path $iniDir 'Forge4K.ini'; $userIni = Join-Path $iniDir 'Forge4KUser.ini'
$tool = Join-Path $PSScriptRoot 'tile_shot.py'
$arg = @($tool, 'prepare', $shotFile, $plan, '--ini', $lines, '--size', $Size, '--grid', $Grid)
if ($Fps -gt 0) { $arg += '--fps', $Fps }
python @arg
if ($LASTEXITCODE) { throw 'the shot could not be prepared' }
$rate = [int](Get-Content -LiteralPath $plan -Raw | ConvertFrom-Json).fps
$out = foreach ($l in (Get-Content -LiteralPath (Join-Path $sys 'UT2004.ini'))) {
    if ($l -match '^WindowedViewportX=') { "WindowedViewportX=$Width" }
    elseif ($l -match '^WindowedViewportY=') { "WindowedViewportY=$Height" }
    elseif ($l -match '^StartupFullscreen=') { 'StartupFullscreen=False' }
    elseif ($l -match '^LocalMap=') { 'LocalMap=NoIntro.ut2' }
    else { $l }
}
Set-Content -LiteralPath $ini -Encoding Ascii -Value ($out + '' + (Get-Content -LiteralPath $lines))
Copy-Item -Force -LiteralPath (Join-Path $sys 'User.ini') $userIni

# the game folder made of links; only ScreenShots is a real folder in it
$run = Join-Path $repo 'output\mapgen\run'
$pics = Join-Path $run 'ScreenShots'
New-Item -ItemType Directory -Force $pics | Out-Null
if ((Get-Item -LiteralPath $pics).LinkType) { throw "$pics is a link: it must be a folder of its own" }
foreach ($d in Get-ChildItem -LiteralPath $Root -Directory | Where-Object Name -ne 'ScreenShots') {
    $link = Join-Path $run $d.Name
    $old = Get-Item -LiteralPath $link -ErrorAction SilentlyContinue
    if ($old -and $old.LinkType -and @($old.Target)[0].TrimEnd('\') -ne $d.FullName) { [IO.Directory]::Delete($link, $false); $old = $null }   # the link only
    if (-not $old) { New-Item -ItemType Junction -Path $link -Target $d.FullName | Out-Null }
}
Get-ChildItem -LiteralPath $pics -File -Filter 'Shot*' | Where-Object Extension -in '.png', '.bmp' | Remove-Item -Force

if (-not $OutDir) { $OutDir = Join-Path $repo "output\mapgen\film\$Map" }
New-Item -ItemType Directory -Force $OutDir | Out-Null
$name = ((Split-Path $shotFile -Leaf) -replace '(\.shot)?\.json$', '') + '-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
$target = Join-Path $OutDir ($name + $(if ($Pictures) { '' } else { '.mp4' }))
$inv = [Globalization.CultureInfo]::InvariantCulture
$url = "${Map}?Game=${Game}?SpectatorOnly=1?Mutator=$((@('ForgeCam.ForgeTiles') + @($Mutators -split ',' | Where-Object { $_ })) -join ',')" +
       "?ForgeSettle=${Settle}?NumBots=${Bots}?Difficulty=${Skill}?GoalScore=0?TimeLimit=0"
if ($NoWiden) { $url += '?ForgeWiden=0' }
$url += $Options
$bin = Join-Path $run 'System'
$want = 1.1 * $Speed / $rate      # seconds of the world per picture; a UT2004 match runs 1.1 times as fast as the clock
Write-Host "Starting UT2004 on $Map (its window stays in front until the film is done)..."
$p = Start-Process -FilePath (Join-Path $bin 'UT2004.exe') -WorkingDirectory $bin -PassThru -ArgumentList @(
    $url, '-windowed', '-nosound', '-FlushLog', "FIXEDFPS=$((1 / $want).ToString('0.0000', $inv))", "-ini=`"$ini`"", "-userini=`"$userIni`"")
Add-Type -Namespace Forge -Name Top -MemberDefinition @'
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern bool SetWindowPos(System.IntPtr h, System.IntPtr a, int x, int y, int w, int hh, uint f);
'@
try {
    $deadline = (Get-Date).AddSeconds(60); $front = 0
    while ((Get-Date) -lt $deadline -and $front -lt 12 -and -not $p.HasExited) {     # the window is made anew while it starts
        Start-Sleep -Milliseconds 250; $p.Refresh()
        if ($p.MainWindowHandle -ne 0) { [void][Forge.Top]::SetWindowPos($p.MainWindowHandle, [IntPtr](-1), 0, 0, 0, 0, 0x13); $front++ }
    }
    if (-not $front) { throw 'UT2004 window did not appear' }
    python $tool join $plan $pics $target --pid $p.Id --crf $Crf
    $code = $LASTEXITCODE
}
finally {
    if (-not $p.HasExited) {
        [void]$p.CloseMainWindow()
        if (-not $p.WaitForExit(8000)) { Stop-Process -Id $p.Id -Force; [void]$p.WaitForExit(5000) }
    }
    $log = @(Get-Content -LiteralPath (Join-Path $sys 'UT2004.log') -ErrorAction SilentlyContinue)
    $log | Where-Object { $_ -match 'ForgeTiles|Warning|Critical|Error' } | Set-Content -Encoding UTF8 -LiteralPath (Join-Path $OutDir "$name.log.txt")
    Get-ChildItem -LiteralPath $pics -File -Filter 'Shot*' | Where-Object Extension -in '.png', '.bmp' | Remove-Item -Force
}
if ($code) { throw "not every picture was joined (exit code $code); see $name.log.txt in $OutDir" }
# one step of the world per picture? The level time says so
$t = @($log | ForEach-Object { if ($_ -match 'ForgeTiles (\d+) (\d+)') { [double]$Matches[2] / 10000 } })
$step = @(for ($i = 1; $i -lt $t.Count; $i++) { $t[$i] - $t[$i - 1] })
$odd = @($step | Where-Object { [Math]::Abs($_ - $want) -gt $want * .05 + .0003 })
if ($odd.Count) { Write-Warning "$($odd.Count) uneven steps of the world (see $name.log.txt)" }
"$($t.Count) pictures, film -> $target"
"Now look for faults: python tools\frame_check.py `"$target`""
