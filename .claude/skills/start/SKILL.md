---
name: start
description: First steps with the UT2004 AI Toolkit for a newcomer. Check Python, packages and the UT2004 folder, write config.json, draw a first floor plan of a stock map, then suggest prompts to try. Use when someone opens the toolkit for the first time, asks how to begin, or says it does not work yet.
---

# Getting started with the UT2004 AI Toolkit

The person may never have used a coding agent, a terminal or Python. Speak plainly, one step at a time, and say
what each command does before you run it. No jargon without a one-line explanation. Keep every reply short.

## 1. Say what this is

In two or three sentences: this toolkit lets an AI agent draw floor plans of any Unreal Tournament 2004 map (items,
spawns, vehicles, bot paths), build new maps from a description, and film bot matches on them. It needs the
person's own UT2004 install. The atlas only reads it; a generated map is written into its `Maps` folder.

## 2. Check the computer

Run `python tools/start.py` and read its output to the person in plain words.

- `python` not found, or the Microsoft Store opens: Python is missing. Install it for them; they should not have to
  type anything. Say what it is and that it is free, ask once for Python and the packages together, then run
  `winget install -e --id Python.Python.3.12 --source winget --scope user --accept-package-agreements --accept-source-agreements`
  (only for this Windows user, no admin rights; the two last options accept the package's terms, so say that too).
  This session does not see the new PATH yet. Don't make them restart now: use the full path
  `%LOCALAPPDATA%\Programs\Python\Python312\python.exe` wherever a guide says `python`, and say at the end that plain
  `python` works once they reopen the agent. If winget is missing or fails, open https://www.python.org/downloads/ with
  them and have them tick "Add python.exe to PATH" in the installer.
- Missing packages: ask, then run `python -m pip install -r requirements.txt`.
- `[found]`: show the path and ask whether it is their UT2004, then run the `--game` line it printed.
- `[not found]`: ask where UT2004 is installed (the folder with `System`, `Maps` and `Textures`). Never download
  the game for them and never search their whole disk.

Run the check again until every line says `[ok]`.

## 3. First result in a minute

Run `python tools/atlas/map_atlas.py DM-Rankin --paths` (about 15 seconds, reads only). Show
`output/atlas/DM-Rankin/DM-Rankin.png` and explain in one sentence what the colours and lines are (floors by
height, items, spawns, the bots' paths). Offer one map they name themselves next.

## 4. Before anything writes to the game

Map generation and bot films start UnrealEd or the game and write a new map into `Maps`. Before the first such
step, say in one line that a separate copy of UT2004 (or a backup of `Maps` and `System`) keeps their install clean,
and that UnrealEd must be closed during a build.

## 5. Hand over

Offer three or four prompts they can type next, adapted to what worked:

- "/map-atlas Draw ONS-Torlan and tell me where the vehicles and power nodes are."
- "/map-gen Build a small two-level deathmatch map in a flooded factory with a shock rifle on a bridge."
- "/bot-film Let eight bots play my new map and cut the best 30 seconds."
- "/map-atlas Draw CTF-BridgeOfFate and CTF-FaceClassic and compare their routes to the flags."

Point them to START-HERE.md for the full list and the README for the details. Finish with one line on what is now
set up and what is still missing.
