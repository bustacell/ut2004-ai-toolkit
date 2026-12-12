---
name: map-gen
description: Build a playable Unreal Tournament 2004 map from code with the UT2004 AI Toolkit - write the layout as a Python program that emits brushes, lights, items, player starts and path nodes as .t3d, build it through UnrealEd (CSG, BSP, bot paths, lighting) without touching the mouse, then check it with the map atlas floor plan and a short game run with bots. Use when the user wants to make or change a UT2004 map from code, or asks for a generated UT2004 map.
---

# Map generation (UT2004 AI Toolkit)

You write a UT2004 map as a Python program in `tools/mapgen/`, turn it into `.t3d` text, build it into a `.ut2` and
check it. Read `CLAUDE.md` first. Talk to the user in plain words.

Start from `tools/mapgen/arena.py` (DM-AIFoundry: a two-level hall with a centre platform, balconies, ramps,
pillars, weapons, chargers and a path-node grid). `t3d.py` is the library under it (convex brushes, wedges, prisms,
stairs, lights, actors, world-aligned `Tex`). Materials use their full name, e.g.
`HumanoidArchitecture.Floors.flr02HA`; most stock textures are 1024 texels, so `Tex(..., scale=0.5)` tiles every
512 uu.

## Steps

1. **Layout.** Write or change the generator. Keep track of solid footprints so path nodes land on free floor.
   Heights above the floor as in the stock maps: player starts 47, weapon bases and chargers 4, ammo 16, health
   vials 24, path nodes 48. Ramps up to about 30 degrees.
2. **T3D.** `python tools\mapgen\arena.py output\mapgen\DM-Name.t3d`
3. **Build.** `.\tools\mapgen\Build-Map.ps1 -T3D output\mapgen\DM-Name.t3d -Map DM-Name`. UnrealEd must be
   closed (the import replaces the open level). Its window opens for a minute and closes again; tell the user.
   The script puts `EXEC <command file>` into UnrealEd's command bar with window messages; the file runs
   MAP IMPORT, MAP REBUILD, BSP REBUILD, PATHS DEFINE, LIGHT APPLY, MAP SAVE.
4. **Floor plan.** `python tools\atlas\map_atlas.py DM-Name --paths` and look at the PNG: every floor reached,
   items where planned, the bot path network connecting all levels (no islands).
5. **Game run.** Start `UT2004.exe "DM-Name?Game=xGame.xDeathMatch?NumBots=3" -windowed` from `System\` (the game
   takes the screen; say so), look at the screenshot and the end of `System\UT2004.log`.

## Traps

- `PATHS BUILD` is not "Build Paths": it also places nodes itself and can loop forever ("Creating intermediate
  paths"). Use `PATHS DEFINE`.
- `ucc` cannot build maps: script commandlets get no editor engine (`MAP` commands crash), and
  `ucc editor.rebuild` skips .ut2 files. That is why the build goes through UnrealEd's command bar.
- Paths with spaces break `FILE=`; the build script refuses them.
- "Node side limit reached" warnings during the build are harmless.
