# Shared file of the UT AI toolkits: one copy serves several games. Change it in the toolkit core, then sync.
# Generate, build and check a forge map in one go: forge.py -> Build-Map.ps1 (UnrealEd) -> map atlas with bot
# paths -> path_check.py -> Shoot-Map.ps1 (camera tour, optional bot match) -> contact sheet.
#   .\tools\mapgen\Forge-Map.ps1 -Map DM-Forge-Name [-Seed 7] [-Rooms 7] [-Theme foundry] [-Spec spec.json]
#                                [-Bots 6 -BotSeconds 45] [-NoShots]
# UnrealEd and then the game open windows for a few minutes; both close by themselves.
param([Parameter(Mandatory)][string]$Map, [int]$Seed = 1, [int]$Rooms = 7, [string]$Theme = 'foundry',
      [string]$Spec, [string]$Title, [int]$Bots = 0, [int]$BotSeconds = 40, [switch]$NoShots)
$ErrorActionPreference = 'Stop'
$repo = Split-Path (Split-Path $PSScriptRoot)
Push-Location $repo
try {
    $args_ = @('tools\mapgen\forge.py', $Map, '--seed', $Seed, '--rooms', $Rooms, '--theme', $Theme)
    if ($Spec) { $args_ += @('--spec', $Spec) }
    if ($Title) { $args_ += @('--title', $Title) }
    python @args_
    if ($LASTEXITCODE) { throw 'forge.py failed' }
    & (Join-Path $PSScriptRoot 'Build-Map.ps1') -T3D "output\mapgen\$Map.t3d" -Map $Map
    python tools\atlas\map_atlas.py $Map --paths | Select-Object -Last 2
    python tools\mapgen\path_check.py "output\atlas\$Map\$Map.atlas.json" | Select-Object -First 8
    if (-not $NoShots) {
        $shoot = @{ Map = $Map }
        if ($Bots -gt 0) { $shoot.Bots = $Bots; $shoot.BotSeconds = $BotSeconds }
        & (Join-Path $PSScriptRoot 'Shoot-Map.ps1') @shoot | Select-Object -Last 2
        python tools\mapgen\shot_sheet.py "output\mapgen\shots\$Map" "output\mapgen\shots\$Map-sheet.png"
        "contact sheet: output\mapgen\shots\$Map-sheet.png"
    }
} finally { Pop-Location }
