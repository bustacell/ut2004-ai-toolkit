---
name: map-atlas
description: Make top-down floor plans (PNG + SVG) of Unreal Tournament 2004 maps with the UT2004 AI Toolkit - floors from BSP, static meshes and terrain, levels, items, weapon lockers, spawns, flags, Onslaught cores/nodes/links/vehicles, Bombing Run, Double Domination and Assault objectives, lifts and bot paths - for one map, a list, or every map of an install, plus website data (catalog.json, per-map JSON, SVGs). Use when the user asks for UT2004 map overviews, floor plans, map stats or the map atlas website data.
---

# Map atlas (UT2004 AI Toolkit)

Read `CLAUDE.md` and `README.md` first. Everything only reads the game install.

- One or more maps: `python tools\atlas\map_atlas.py DM-Rankin ONS-Torlan --paths`
- Every playable map: `python tools\atlas\map_atlas.py --all` (menu, intro, tutorial and demo maps are left out; a
  failing map does not stop the batch; results in `output\atlas\_batch.json`). Run it in the background, about
  20 minutes for the stock maps.
- Website data in the UT99 Map Atlas layout: `python tools\atlas\site_export.py output\atlas output\site\map-atlas-ut2004`

Look at the PNGs before you report: floors that are scenery (roofs, beams) or missing floors show at a glance.
Notes about parts that could not be read are in each atlas JSON (`notes`).

What the reader leaves out on purpose (each mover left out is a line in `notes`):
- lava and magma floors (material name), which are hazards, not floors (CTF-Magma);
- movers wider than 6000 uu (rotating sky and cloud rings) and movers without position keyframes that nobody stands
  near, from their bottom to a jump above their top (ships turning high above CTF-Maul, debris in space on DM-Phobos2);
- terrain nobody can walk to: a terrain quad stays only if walkable terrain (no cliff steeper than 45 degrees, no
  hole) joins it to a quad where some item or path node stands. Hills outside the arena that only a raised sniper
  perch looks at (DM-TokaraForest) drop out; long slopes between items (AS-Glacier) stay.
