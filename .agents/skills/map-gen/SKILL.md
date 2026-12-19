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

## Capture the flag, sculpture, weak fill light

- `flag_base(team, x, y, floor)` and `start(x, y, floor, yaw, team=0|1)` make a CTF map; every start needs its team.
  Name it `CTF-...`, pass `game='xGame.xCTFGame'` to the level, test with `-Game XGame.xCTFGame`.
- `mesh('Package.Group.Mesh', loc, rot, scale)` places stock sculpture. UnrealEd must load the package before the
  import: write `meshes_pre(<game folder>)` to a file and pass it to `Build-Map.ps1 -Pre`, or the mesh stays empty.
- `ambient(12)` lifts corners no light reaches. Without it a closed hall has black faces; with many strong lights
  instead, the bright stone burns out.
- A film camera's `fov=NN` is the horizontal angle of a 4:3 frame: 73.7 gives 90 degrees on a 16:9 window.

## Forge maps and camera checks

- `Forge-Map.ps1` runs the whole chain for a generated map (forge.py, build, atlas, path_check, screenshots).
- `Shoot-Map.ps1` joins as a spectator with the ForgeCam mutator (`Build-ForgeCam.ps1` copies it into the UT2004
  `System` folder, a new file, nothing stock changed) and screenshots every Note with `Tag=ForgeCam`. A Note's Text
  may carry `fov=NN` (horizontal degrees of a 4:3 frame) and `clean` (hide pickups for that shot). Without `-Bots`
  it adds `?NumBots=0?MinPlayers=0`, else the game may fill the match with bots.
- `Build-Map.ps1 -Pre <file>` runs UnrealEd commands before the import, e.g. `TEXTURE IMPORT ... PACKAGE=X` and
  `OBJ SAVEPACKAGE PACKAGE=X FILE=...\Textures\X.utx` for textures drawn by code. The .utx ships with the map.

## Photo to map (`photo_scene.py`)

Rebuild the scene of one photo so an in-game shot from the same spot matches it.
1. **Camera.** Find the two horizontal vanishing points from straight lines (OpenCV LSD, group by where they cross
   the horizon). Level camera if verticals are vertical; the horizon row is the lens shift. f from
   `(c - uA)(uB - c) = f^2`, yaw from the angle of one vanishing point. Eye height from something of known size
   counted against the horizon (stair risers work well).
2. **Scene file** (keep it next to the photo, not in Git if the photo is private): `CAMERA`, `build(s)` with boxes,
   prisms, bars (sloped stringers, rails, pipes), meshes, lights, in metres of the room frame. Fit each object's
   box to its outline in the photo by least squares on the projected bounding box (`Camera.project`).
3. `photo_scene.py scene.py overlay photo.png out.png` draws the scene on the photo; iterate until it lines up.
4. `photo_scene.py scene.py t3d out.t3d` writes the map, the hero Note and the paint textures' `-Pre` file; build,
   shoot at `shot_size` (or the same aspect), then `compare photo.png shot.png out.png` for side by side, blend
   and edge overlay.

Traps:
- The game's FOV is horizontal for 4:3 and wider windows see more (Hor+): set
  `2*atan(tan(hfov/2) * (4/3) / aspect)` or the shot comes out ~12 % too small.
- Generated photos are not perfectly consistent in perspective: fit per object, do not expect one model to explain
  every pixel.
- `bHidden` does not hide everything a weapon base spawns (its sparkle effect stays): keep weapon bases out of the
  hero frustum.
- Stock textures have almost no clean paint colours (yellow floor lines, olive, red): draw them as small textures.
- Sky textures (SkyRenders) are clamped, and the engine samples BSP texels at `-((P - Origin) . U)`: point the
  vectors against the image axes with the origin at the min corner. Keep the sky cube outside the map's x/y
  footprint (BSP cuts split its faces and smear them) and place Sunlight inside the open room, not outside the
  world.
