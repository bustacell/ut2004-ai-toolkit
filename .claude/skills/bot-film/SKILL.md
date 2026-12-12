---
name: bot-film
description: Film a bot match on a UT2004 map with the UT2004 AI Toolkit - a director mutator follows the bots and cuts to whoever is fighting (first person, chase camera, gliding drone camera, fixed room cameras), ffmpeg records the game window at 60 fps and real game speed, and a picker cuts the best moments of several takes into a highlight reel. Use when the user wants gameplay footage, a trailer clip or a highlight reel of a UT2004 map (stock or generated), or asks to "film the bots".
---

# Bot film (UT2004 AI Toolkit)

Three tools in `tools/mapgen/`, one chain: **director** (in the ForgeCam mutator) -> **recorder** (`Film-Map.ps1`)
-> **picker** (`film_pick.py`). Read `CLAUDE.md` first. Talk to the user in plain words.

Needs: `ForgeCam.u` in the UT2004 `System` folder (`.\tools\mapgen\Build-ForgeCam.ps1`, game closed), ffmpeg on
PATH, Python with `opencv-python` and `numpy`. UT2004.ini and User.ini stay untouched (the run uses copies).

## Steps

1. **Cameras (optional, recommended for indoor maps).** Fixed cameras are Note actors with `Tag=ForgeFilm`: put them
   in every room, about 0.5 m off the walls and a little above head height (not up in the corners: steep views make
   walls lean). Without them the director uses first person, chase and drone shots only.
2. **Record takes.** Each take is one bot match:
   `.\tools\mapgen\Film-Map.ps1 -Map DM-Name -Seconds 200 -Bots 6 -Skill 7 -Pov 0.55`
   The game window takes the screen for the whole take and quits by itself; tell the user, and that the screen must
   stay unlocked with nothing in front of the window (the recorder grabs that screen area). Record 2-3 takes.
   Add `-Sound` for the game's own sound (see Traps).
   Output: `output\mapgen\film\<Map>\take-<time>.mp4` + `.cuts.txt` (every cut: game seconds, bot, shot type).
3. **Check the takes** before anything else: pull a frame every few seconds into a contact sheet and look at it
   (start, middle, the last seconds). A take must show only the game.
4. **Reel.** `python tools\mapgen\film_pick.py reel.mp4 take1.mp4 take2.mp4 --seconds 60 --clip 4.5`
   Writes the reel (1920x1080, 60 fps, fades) and `reel_sheet.png` (middle frame of every clip). Look at the sheet;
   rerun with other takes or settings if clips show walls or nothing happening.

## Director (ForgeCam URL options)

`?ForgeFilm=<seconds>` switches the mutator from the screenshot tour to directing. Every few seconds (3.5-7 s) it
scores the bots (sees its enemy +5, firing +3, a little chance, the current bot less) and cuts to the best one;
after a death it stays 1.2 s on the body. Shot types:
- **pov** (share `?ForgePov=`, default 0.6): first person through the bot's eyes, weapon in view. Looks like a
  player's own demo and never gets stuck behind a wall: the best type in tight maps.
- **chase**: the stock behind view, only when there is room behind the bot.
- **drone**: when there is no room: scores 12 directions x 3 distances around the bot, takes a spot whose whole
  view cone to the bot is clear, glides there and frames the bot together with its enemy.
- **fixed**: about one cut in five, a `ForgeFilm` Note that sees the bot pans after it (pitch limited, FOV 68); it
  cuts away when it loses sight for 0.8 s.
`?ForgeDist=<n>` sets the chase distance. The HUD stays hidden.

## Camera flight (no director)

`-Fly <uu/s>` (ForgeCam `?ForgeFly=`) flies the camera through Note actors with `Tag=ForgeFly`, ordered by the number in
their Text (`"fly 0 fov=87.77"`, `"fly 1"`, ...), on a smooth curve, turning from each Note's rotation to the next. It
holds 3 s on the first Note, eases in and out, and quits at the end. Collision is off: put a Note in every doorway
and on both sides of a corner, or the curve cuts through walls. Start it on a photo-to-map hero viewpoint for a
"the photo comes alive" shot. Check the contact sheet for frames inside walls; trim the first seconds (spawn view).

## Traps

- UT2004 game time runs 1.1x faster than real time (TimeDilation): 180 game seconds are about 164 s of video. The
  recorder uses wall-clock timestamps and a constant 60 fps, so takes play at true speed; the picker matches the log
  to the video with that factor.
- gdigrab manages only ~40 fps on a 1600x900 game window; ddagrab (Desktop Duplication) holds 60. It records the
  SCREEN area, so the script moves the window to the top edge (the taskbar would cover its bottom) and stops ffmpeg
  the moment the game quits. A locked screen gives no video (the script stops with an error).
- Game sound: add `-Sound` (needs `pip install soundcard`). `loop_rec.py` records what the default output device
  plays (WASAPI loopback) and the script lines it up with the video by wall clock. The loopback hears the output
  AFTER volume and mute: a muted or turned-down device records silence or mush, so the game must really play (a
  headset keeps the room quiet). Ask the user before unmuting anything, and say that everything the computer plays
  lands in the take (mute notifications). A headset microphone can share the output's name: the recorder picks the
  device by id. The picker keeps the sound when every take has it and writes `reel.clips.json` (clip starts).
- UnrealScript has no exponent literals: `1e9` compiles silently as 1.
- The stock chase camera in tight rooms ends up pressed into the bot or a wall; that is why pov and drone exist and
  why the picker drops windows whose frame is mostly blur (a wall right in front of the camera).
