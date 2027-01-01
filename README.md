# UT2004 AI Toolkit

> **New here? Read [START-HERE.md](START-HERE.md)**: from zero to your first UT2004 floor plan in about 15 minutes,
> no coding needed.
>
> **Download:** the [latest release](../../releases/latest) has the whole toolkit as one ZIP (a new one is published
> with every update), or clone the repository.
>
> **Status: early public preview.** The UT2004 sister of the UT99 AI Toolkit, built with an AI coding agent
> (Claude Code). Expect rough edges.
>
> **No game content is included.** You need your own copy of Unreal Tournament 2004. Maps, static meshes and
> textures are read from *your* install at run time and never redistributed. Unreal Tournament 2004 is © Epic Games,
> Inc. This is an unofficial fan project, not affiliated with or endorsed by Epic Games. See [NOTICE.md](NOTICE.md).
>
> **Your install stays untouched** by the map atlas (it only reads). The map generator writes new maps into your
> `Maps` folder: use a separate copy of UT2004 if you want to keep yours clean.

Tools for Unreal Tournament 2004, built the same way as the UT99 AI Toolkit but kept apart from it (different engine
generation, different file formats). Three modules:

- **Map atlas**: top-down floor plans (PNG + SVG) and website data for every `.ut2` map, read straight from the
  binary packages.
- **Map generation**: maps written as Python programs, built into playable `.ut2` files through UnrealEd:
  a small example arena, deathmatch maps generated from a seed, or the scene of a photo.
- **Bot film**: a director mutator follows the bots and cuts to the fights; the recorder films the game window and
  a picker cuts the best moments into a reel.

Made for Claude Code: the skills `/start`, `/map-atlas`, `/map-gen` and `/bot-film` (`.claude/skills/`) walk an agent through them.
Also works with **Codex** ([AGENTS.md](AGENTS.md), skills in `.agents/skills/`): type `$start`.

**New to coding agents?** Follow [START-HERE.md](START-HERE.md): install Claude Code, open this folder
and type `/start`. The agent checks your setup and draws your first floor plan with you. `python tools/start.py`
runs the same check without an agent.

## Map atlas

```powershell
python -m pip install -r requirements.txt
python tools\start.py --game C:\Games\UT2004   # writes ut2004Root into config.json
python tools\atlas\atlas_read.py DM-Rankin output\atlas\DM-Rankin\DM-Rankin.atlas.json
python tools\atlas\atlas_draw.py output\atlas\DM-Rankin\DM-Rankin.atlas.json output\atlas\DM-Rankin --paths
python tools\atlas\map_atlas.py --all                 # every playable map of the install (about 20 minutes)
python tools\atlas\site_export.py output\atlas output\site\map-atlas-ut2004   # website data
```

The JSON has the same layout as the UT99 atlas (`map, bounds, levels, floors, walls, things, movers, nav`) plus
`game`, `info` (title, author, players from LevelInfo), `stats` and `notes`, so the UT99 drawing code and website
work on it.

## What is read

| Part | Source in the `.ut2` |
|---|---|
| Floors, walls | Level BSP (`Model`), every blocking `StaticMeshActor` (mesh from the map or `StaticMeshes\*.usx`), `TerrainInfo` heightmaps (G16 texture + quad visibility bitmap) |
| Items | `xWeaponBase` (weapon in `WeaponType`), `WeaponLocker` (its weapon list), health/shield chargers, mini health, ammo pickups, damage amp, adrenaline |
| Game modes | Onslaught power cores, nodes, node links (default link setup), vehicle factories, turrets; Bombing Run ball and goals; Double Domination points; Assault objectives (order, description, team) |
| Spawns, flags, teleporters, jump pads | `PlayerStart`, `xRedFlagBase`/`xBlueFlagBase`, `Teleporter`, `UTJumpPad` (`JumpVelocity`) |
| Lifts | `Mover` with a static mesh: outline from the mesh at `BasePos`, travel from `KeyPos` |
| Bot paths | every `ReachSpec` object (`Start`, `End`, `Distance`, `reachFlags`, `bPruned`) |

The binary layouts (BSP nodes and surfaces, static mesh streams, texture mips) are documented in
`tools\atlas\ue2geo.py`.

## Floor filter

Static meshes include ceiling beams, lamps and pipes whose tops point up. A mesh or terrain face counts as floor only
when a navigation point or item lies near it, from just below it to a jump above it (`standable` in
`atlas_read.py`); then floor islands without anything on them are dropped (`levels.playable_floors`).

## Website data

`site_export.py` writes the same layout as the UT99 Map Atlas website: `data/catalog.json` (one entry per map with
stats, weapon list, thumbnail outline), `data/maps/<id>.json` (levels with outlines, merged floor polygons, things,
lifts, bot paths, Onslaught links) and `svg/<id>/*.svg`.

## Map generation

```powershell
python tools\mapgen\arena.py output\mapgen\DM-AIFoundry.t3d
.\tools\mapgen\Build-Map.ps1 -T3D output\mapgen\DM-AIFoundry.t3d -Map DM-AIFoundry
python tools\atlas\map_atlas.py DM-AIFoundry --paths     # check the result as a floor plan
```

`t3d.py` writes convex CSG brushes with world-aligned textures, lights and actors. UT2004's `ucc` cannot build maps,
so `Build-Map.ps1` starts UnrealEd, sends `EXEC <command file>` to the command bar at the bottom of its window with
window messages (no mouse or keyboard), waits for the saved map and closes the editor. The command file imports
the `.t3d` and runs CSG, BSP, `PATHS DEFINE` and lighting. UnrealEd must be closed before a build.

Beyond the example arena:
- **Forge** makes a whole deathmatch map from a seed: rooms on several heights joined by corridors, stock static
  meshes, lights, items and bot paths. `.\tools\mapgen\Forge-Map.ps1 -Map DM-Forge-One -Seed 7` generates, builds, checks
  and photographs it.
- **Photo to map** (`photo_scene.py`) rebuilds the scene of one photo, so an in-game shot from the same spot matches it.
- Capture the flag: `flag_base()` and `start(team=...)` in `t3d.py`. Textures drawn by code go in through
  `Build-Map.ps1 -Pre`. The `/map-gen` skill has the steps and traps of all of these.

## Bot film

```powershell
.\tools\mapgen\Build-ForgeCam.ps1                         # once: compiles the director mutator (game closed)
.\tools\mapgen\Film-Map.ps1 -Map DM-Rankin -Seconds 180 -Bots 6 -Skill 7
python tools\mapgen\film_pick.py reel.mp4 take1.mp4 take2.mp4 --seconds 60
```

The game window takes the screen while it records (`-Sound` adds the game's own sound). `-Fly` films a camera flight
through the map instead. See the `/bot-film` skill for camera types and traps.

For a single planned shot in real 4K, whatever screen you have:

```powershell
python tools\shotfile.py smooth views.txt move.shot.json --seconds 8 --map DM-Rankin    # a few viewpoints -> a calm move
.\tools\mapgen\Film-4K.ps1 -Shot move.shot.json -Bots 8 -Skill 7
```

The world stands still for every picture while the game window draws it in four pieces, which are joined to 3840x2160.
No picture is missed or repeated, also on a slow PC; it takes up to a second per picture and has no sound.

## Characters and maps to Blender (glTF)

`tools\unrealizer.py` exports characters (with skeleton and every animation) and whole maps of your own UT2004 install
to glTF, which Blender and most 3D programs open. It runs [Unrealizer](https://github.com/urpackage-org/Unrealizer), a
separate GPL-3.0 program by other authors that is not part of this toolkit: download its Windows `.zip` from its
releases page, unpack it anywhere and set `"unrealizer"` in `config.json` to the path of `unrealizer.exe`.

```
python tools\unrealizer.py check
python tools\unrealizer.py list characters
python tools\unrealizer.py character MercMaleA --preview
python tools\unrealizer.py map DM-Rankin --preview
```

Files go to `output\unrealizer\`; `--preview` also renders a still with Blender (`"blender"` in `config.json`). The
exports are made from the game's own assets: keep them for your own projects, never commit or publish them.

## Tests

```powershell
python -m unittest discover -s tests      # made-up data, no game needed
```

## Not done yet

- Level split tuning for UT2004 maps (stacked rooms that are one level, terrain maps).
- Map generation: no terrain, and no helpers yet for Onslaught, Assault, Bombing Run or Double Domination maps.
- Forge has one theme so far (`foundry`).
