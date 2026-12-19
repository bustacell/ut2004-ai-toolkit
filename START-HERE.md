# Start here

New to AI coding agents? This page takes you from nothing to your first UT2004 floor plan in about 15 minutes, and
then to maps of your own. You type ideas in plain English; the agent runs the tools.

## What you need

- A Windows 10 or 11 PC with **your own install of Unreal Tournament 2004**.
- An AI coding agent: **Claude Code** (needs a paid Claude plan or an API account) or **Codex** (OpenAI). The
  steps below use Claude Code; Codex works the same way.

The floor plans only read your install. A generated map is written into your `Maps` folder. If you want to keep your
install untouched, use a separate copy of UT2004 for map building.

## 1. Get the toolkit

Download the ZIP from the [latest release](../../releases/latest) and unzip it to a short path without spaces, for
example `C:\UT2004Toolkit`.

## 2. Install Claude Code

Get the Claude desktop app and use its **Code** tab, or install the command-line version: open **PowerShell**
(press Start, type `powershell`, press Enter) and run:

```powershell
irm https://claude.ai/install.ps1 | iex
```

Sign in when it asks. The [Claude Code page](https://claude.com/claude-code) has the details.

Using **Codex** instead? Install it as OpenAI describes and open the toolkit folder in it; it reads `AGENTS.md`
and the skills in `.agents/skills/`.

## 3. Open the toolkit and type /start

In the desktop app, pick the toolkit folder as the project. On the command line:

```powershell
cd C:\UT2004Toolkit
claude
```

Then type:

```
/start
```

The agent checks your PC, installs Python and its packages if they are missing, finds your UT2004 folder (or asks you for it) and draws a floor plan of
DM-Rankin with its items, spawns and bot paths. It asks before it installs anything.
In Codex, type `$start` instead.

## 4. Try more

Some prompts to copy:

- `/map-atlas Draw ONS-Torlan and tell me where the vehicles and power nodes are.`
- `/map-atlas Draw CTF-BridgeOfFate and CTF-FaceClassic and compare their routes to the flags.`
- `/map-gen Build a small two-level deathmatch map in a flooded factory with a shock rifle on a bridge.`
- `/bot-film Let eight bots play my new map and cut the best 30 seconds.`
- `Something went wrong. Read the last error and fix it.`

Map building opens UnrealEd for about a minute and closes it again. Keep UnrealEd closed while it runs, and do not
use the PC while a bot film records: it films the screen.

## Without an agent

Every step also runs by hand. Install Python first (`winget install Python.Python.3.12` in PowerShell, then open a new
PowerShell window). `python tools/start.py` checks your setup and prints the next commands. The
[README](README.md) lists them all.

## When something goes wrong

| Problem | Fix |
| --- | --- |
| `python` opens the Microsoft Store or is "not recognized" | Type `/start`: the agent installs Python for you. Just installed? Close and reopen the agent or PowerShell once. |
| "does not look like a UT2004 folder" | Give the folder that contains `System`, `Maps` and `Textures`, not `System` itself. |
| A map build hangs | Close UnrealEd and run it again. Only one UnrealEd may be open. |
| The agent did something you did not want | Say so. It is your PC: ask it to undo, or to explain first and wait. |

## Words you will see

- **Agent**: an AI that can read files and run commands on your PC, with your permission.
- **Skill**: a written recipe the agent follows, started with `/name` (`/start`, `/map-atlas`, `/map-gen`, `/bot-film`),
  or `$name` in Codex.
- **T3D**: the text format of Unreal maps. The generator writes one, and UnrealEd builds it into a `.ut2` map.
- **config.json**: your local settings (where UT2004 is installed). It stays on your PC.
