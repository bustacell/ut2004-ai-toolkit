---
name: map-gen
description: 'Build a playable Unreal Tournament 2004 map from code with the UT2004 AI Toolkit - write the layout as a Python program that emits brushes, lights, items, player starts and path nodes as .t3d, build it through UnrealEd (CSG, BSP, bot paths, lighting) without touching the mouse, then check it with the map atlas floor plan and a short game run with bots. Use when the user wants to make or change a UT2004 map from code, or asks for a generated UT2004 map.'
---

# map-gen (Codex entry point)

The workflow is maintained once for every agent, in `.claude/skills/map-gen/SKILL.md` at the repository root.
**Read that file completely now and follow it step by step.** Everything in it applies to you; where it says
"Claude", read "you", and where it names a slash command such as `/map-gen`, it means
the skill of that name (`$map-gen`).

Before you start, read `AGENTS.md` and `CLAUDE.md` (the project rules). Ask the user before every download and before
changing anything outside the toolkit folder and the game folders, exactly as the workflow says.
