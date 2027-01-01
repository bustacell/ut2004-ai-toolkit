# UT2004 AI Toolkit

Sister project of the UT99 AI Toolkit, for Unreal Tournament 2004 (Unreal Engine 2, package version 127/128).
Never mix UT99 code or data into this repo, and never point it at the UT99 repos.

- Game install: `config.json` `ut2004Root` (gitignored). The atlas only reads game files. Map generation writes new
  maps into `Maps\` and nothing else; never change stock files or `UT2004.ini`.
- `output\` is a junction to the private data folder; never `git clean -x`.
- Privacy: `.githooks\pre-commit` runs `tools\check_private.py` (enable with `git config core.hooksPath .githooks`).
  Nothing personal in Git; never bypass the hook.
- Map atlas: `tools\atlas\` (README.md). Binary layouts are in the `ue2geo.py` docstring; when a layout is unsure,
  verify it with a cross-check (surface normal == node plane, index counts == section triangles) before trusting it.
- Trap: `r.p += 4 * r.idx()` reads `r.p` before `idx()` moves it. Read the count into a variable first.
- Static mesh triangles are stored clockwise: the cross product of (a, b, c) points into the mesh; use (a, c, b).
- Map generation: `tools\mapgen\` and the `/map-gen` skill. UnrealEd is driven through its command bar
  (`UedWin.ps1`); use `PATHS DEFINE`, never `PATHS BUILD` (it can loop forever).
- Bot footage: the `/bot-film` skill (director in ForgeCam `?ForgeFilm`, `Film-Map.ps1` records, `film_pick.py`
  cuts a reel; `Film-4K.ps1` films one planned shot in 3840x2160). Check every take for anything but the game before use: the recorder grabs a screen area.
- Public edition: `tools\export_public.py <public clone> --commit` (see its docstring); `public\manifest.txt` and
  `public\overlay\` decide what goes out. Run `tools\check_private.py --dir` on the tree before every push.
