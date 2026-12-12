# Bot-match footage of a map: the ForgeCam director (?ForgeFilm) follows the bots in behind view and cuts to the
# bot that is fighting; ffmpeg records the game window live (real speed). Needs ForgeCam.u (Build-ForgeCam.ps1) and
# ffmpeg on PATH. The game opens a window and owns the screen for the take; it quits by itself.
#   .\tools\mapgen\Film-Map.ps1 -Map DM-Name [-Seconds 120 -Bots 6 -Skill 6 -Width 1600 -Height 900 -Dist 7]
# -Sound: record the game's sound too (loopback of the speakers, loop_rec.py; needs pip install soundcard). Every
#   sound the computer plays is recorded: mute notifications and other programs for the take.
# -Fly <uu/s>: a camera flight through the map's ForgeFly Notes instead of the director (ForgeCam ?ForgeFly).
# UT2004.ini and User.ini stay untouched (copies in output\mapgen\ini). No game sound is recorded. ddagrab records
# the SCREEN area of the window: keep other windows and notifications off it, and check takes before use.
# Output: output\mapgen\film\<Map>\take-<time>.mp4 and .cuts.txt (the director's cuts: seconds since rolling, bot).
param([Parameter(Mandatory)][string]$Map, [int]$Seconds = 120, [int]$Bots = 6, [int]$Skill = 6,
      [int]$Width = 1600, [int]$Height = 900, [int]$Fps = 60, [double]$Dist = 0, [double]$Pov = 0.6, [double]$Fly = 0, [switch]$Sound,
      [string]$Game = 'XGame.xDeathMatch', [string]$Root)
$ErrorActionPreference = 'Stop'
$repo = Split-Path (Split-Path $PSScriptRoot)
if (-not $Root) { $Root = (Get-Content -LiteralPath (Join-Path $repo 'config.json') -Raw | ConvertFrom-Json).ut2004Root }
$sys = Join-Path $Root 'System'
if (Get-Process UT2004 -ErrorAction SilentlyContinue) { throw 'UT2004 is already running: close it first.' }
if (-not (Test-Path -LiteralPath (Join-Path $sys 'ForgeCam.u'))) { throw 'ForgeCam.u missing: run Build-ForgeCam.ps1' }
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) { throw 'ffmpeg not found on PATH' }
$iniDir = Join-Path $repo 'output\mapgen\ini'
New-Item -ItemType Directory -Force $iniDir | Out-Null
$ini = Join-Path $iniDir 'ForgeFilm.ini'
$userIni = Join-Path $iniDir 'ForgeFilmUser.ini'
$out = foreach ($l in (Get-Content -LiteralPath (Join-Path $sys 'UT2004.ini'))) {
    if ($l -match '^WindowedViewportX=') { "WindowedViewportX=$Width" }
    elseif ($l -match '^WindowedViewportY=') { "WindowedViewportY=$Height" }
    elseif ($l -match '^StartupFullscreen=') { 'StartupFullscreen=False' }
    elseif ($l -match '^LocalMap=') { 'LocalMap=NoIntro.ut2' }
    else { $l }
}
Set-Content -LiteralPath $ini -Value $out -Encoding Ascii
Copy-Item -Force -LiteralPath (Join-Path $sys 'User.ini') $userIni
$dest = Join-Path $repo "output\mapgen\film\$Map"
New-Item -ItemType Directory -Force $dest | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$mp4 = Join-Path $dest "take-$stamp.mp4"
$mkv = Join-Path $dest "take-$stamp.mkv"   # recorded as MKV (survives a hard stop), remuxed to MP4 at the end
$settle = 8
$url = "${Map}?Game=${Game}?SpectatorOnly=1?Mutator=ForgeCam.ForgeCamMut?ForgeSettle=${settle}?ForgeFilm=${Seconds}" +
       "?NumBots=${Bots}?Difficulty=${Skill}?GoalScore=0?TimeLimit=0"
if ($Fly -gt 0) { $url = $url -replace '\?ForgeFilm=\d+', "?ForgeFly=$Fly" }
if ($Dist -gt 0) { $url += "?ForgeDist=$Dist" }
$url += "?ForgePov=$($Pov.ToString([Globalization.CultureInfo]::InvariantCulture))"
Write-Host "Starting UT2004: $Bots bots on $Map, about $($Seconds + 20) s (its window takes the screen, it quits by itself)..."
$gameArgs = @($url, '-windowed', "-ini=$ini", "-userini=$userIni")
if (-not $Sound) { $gameArgs += '-nosound' }
$p = Start-Process -FilePath (Join-Path $sys 'UT2004.exe') -ArgumentList $gameArgs -WorkingDirectory $sys -PassThru
# wait for the window, then record its client area until the game quits
$deadline = (Get-Date).AddSeconds(60)
while ((Get-Date) -lt $deadline -and -not (Get-Process -Id $p.Id -ErrorAction SilentlyContinue).MainWindowTitle) {
    Start-Sleep -Milliseconds 300
}
$title = (Get-Process -Id $p.Id).MainWindowTitle
if (-not $title) { Stop-Process -Id $p.Id -Force; throw 'UT2004 window did not appear' }
# Desktop Duplication (ddagrab) keeps 60 fps where gdigrab drops to ~40: grab the window's client area on screen
Add-Type -Namespace Forge -Name Win -MemberDefinition @'
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern bool GetClientRect(System.IntPtr h, out RECT r);
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern bool ClientToScreen(System.IntPtr h, ref POINT p);
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern bool GetWindowRect(System.IntPtr h, out RECT r);
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern bool MoveWindow(System.IntPtr h, int x, int y, int w, int hh, bool repaint);
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern bool SetForegroundWindow(System.IntPtr h);
public struct RECT { public int L, T, R, B; }
public struct POINT { public int X, Y; }
'@
Start-Sleep -Seconds 2   # the window settles at its final size
$h = (Get-Process -Id $p.Id).MainWindowHandle
# pin the window to the top edge so its client area clears the taskbar (ddagrab grabs the screen, not the window)
$wr = New-Object Forge.Win+RECT
[Forge.Win]::GetWindowRect($h, [ref]$wr) | Out-Null
[Forge.Win]::MoveWindow($h, 40, 0, $wr.R - $wr.L, $wr.B - $wr.T, $true) | Out-Null
[Forge.Win]::SetForegroundWindow($h) | Out-Null
Start-Sleep -Milliseconds 800
$r = New-Object Forge.Win+RECT
$pt = New-Object Forge.Win+POINT
[Forge.Win]::GetClientRect($h, [ref]$r) | Out-Null
[Forge.Win]::ClientToScreen($h, [ref]$pt) | Out-Null
$w = ($r.R - $r.L) - ($r.R - $r.L) % 2; $hh = ($r.B - $r.T) - ($r.B - $r.T) % 2
$src = "ddagrab=output_idx=0:draw_mouse=0:framerate=${Fps}:offset_x=$($pt.X):offset_y=$($pt.Y):video_size=${w}x${hh}"
Write-Host "recording ${w}x${hh} at $($pt.X),$($pt.Y), $Fps fps"
# ffmpeg gets 'q' on stdin the moment the game quits, so the take ends with the game, not on the desktop
$psi = New-Object Diagnostics.ProcessStartInfo 'ffmpeg'
# wallclock timestamps + constant frame rate: if capture drops frames under load the take still runs at game speed
$psi.Arguments = "-hide_banner -loglevel error -y -use_wallclock_as_timestamps 1 -f lavfi -i `"$src`" " +
                 "-vf hwdownload,format=bgra $(if ($Sound) { '-fps_mode passthrough -copyts' } else { "-fps_mode cfr -r $Fps" }) -c:v libx264 -preset superfast -crf 16 " +
                 "-pix_fmt yuv420p `"$mkv`""
$psi.UseShellExecute = $false
$psi.RedirectStandardInput = $true
$wav = Join-Path $dest "take-$stamp.wav"
$stop = Join-Path $dest "take-$stamp.stop"
if ($Sound) {
    $rec = Start-Process -FilePath python -ArgumentList (Join-Path $PSScriptRoot 'loop_rec.py'), "`"$wav`"", "`"$stop`"" -PassThru -WindowStyle Hidden
}
$ff = [Diagnostics.Process]::Start($psi)
$recStart = Get-Date
$p.WaitForExit(($Seconds + 120) * 1000) | Out-Null
try { $ff.StandardInput.Write('q'); $ff.StandardInput.Flush() } catch { Write-Warning 'ffmpeg had already stopped (screen capture lost): the take is short' }
$recWall = ((Get-Date) - $recStart).TotalSeconds
if ($Sound) { Set-Content -LiteralPath $stop -Value 'stop'; $rec.WaitForExit(60000) | Out-Null; Remove-Item -LiteralPath $stop }
if (-not $p.HasExited) { Stop-Process -Id $p.Id -Force; Write-Warning 'UT2004 did not quit in time (stopped).' }
if (-not $ff.WaitForExit(90000)) { Stop-Process -Id $ff.Id -Force }
if (-not (Test-Path -LiteralPath $mkv)) {
    throw "ffmpeg wrote no video (ddagrab fails while the screen is locked or another fullscreen app owns it); exit code $($ff.ExitCode)"
}
# drop the last second (the window closing) when remuxing
$dur = [double](ffprobe -v error -show_entries format=duration -of csv=p=0 $mkv)
if ($Sound) {   # real (wall-clock) timestamps: the duration counts from the epoch start
    $dur -= [double](ffprobe -v error -show_entries format=start_time -of csv=p=0 $mkv)
}
if ($Sound -and (Test-Path -LiteralPath "$wav.json")) {
    # both carry wall-clock times: the video's first frame (stream start_time) and the sound's first sample
    $v0 = [double](ffprobe -v error -select_streams v:0 -show_entries stream=start_time -of csv=p=0 $mkv)
    $a0 = (Get-Content -LiteralPath "$wav.json" -Raw | ConvertFrom-Json).start_epoch
    $off = $a0 - $v0
    Write-Host ("sound starts {0:N3} s after the first frame" -f $off)
    # the MKV kept the real frame times (variable rate): made steady here, at the take's frame rate
    ffmpeg -hide_banner -loglevel error -y -i $mkv -itsoffset $off.ToString([Globalization.CultureInfo]::InvariantCulture) -i $wav `
        -map 0:v -map 1:a -t ([math]::Max(1, $dur - 1.0)) -fps_mode cfr -r $Fps -c:v libx264 -preset veryfast -crf 16 `
        -pix_fmt yuv420p -c:a aac -b:a 256k -movflags +faststart $mp4
    if (Test-Path -LiteralPath $mp4) { Remove-Item -LiteralPath $wav, "$wav.json", $mkv }
} else {
    ffmpeg -hide_banner -loglevel error -y -i $mkv -t ([math]::Max(1, $dur - 1.0)) -c copy -movflags +faststart $mp4
}
if ((Test-Path -LiteralPath $mp4) -and (Test-Path -LiteralPath $mkv)) { Remove-Item -LiteralPath $mkv }
$log = Get-Content -LiteralPath (Join-Path $sys 'UT2004.log') -ErrorAction SilentlyContinue
$cuts = @($log | Select-String -Pattern 'ForgeFilm' | ForEach-Object Line)
$cuts | Set-Content -LiteralPath ([IO.Path]::ChangeExtension($mp4, '.cuts.txt'))
"recorded {0:N1} s wall clock, video {1:N1} s; $($cuts.Count) log lines; take -> $mp4" -f $recWall, $dur
