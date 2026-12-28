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
   Output: `output\mapgen\film\<Map>\take-<time>.mp4` + `.cuts.txt` (every cut: game seconds, bot, shot type;
   every kill: `ForgeFilm kill <seconds> <killer|victim|off> <killer> > <victim>`, where the third word says whether
   the bot on camera made the kill, died, or the kill happened elsewhere).
   `-KeepRaw` keeps the raw MKV/WAV too. They always stay when a take went wrong; `Complete-Take.ps1` finishes them.
3. **Check the takes** before anything else: pull a frame every few seconds into a contact sheet and look at it
   (start, middle, the last seconds). A take must show only the game.
4. **Reel.** `python tools\mapgen\film_pick.py reel.mp4 take1.mp4 take2.mp4 --seconds 60 --clip 4.5`
   Writes the reel (1920x1080, 60 fps, fades) and `reel_sheet.png` (middle frame of every clip). Look at the sheet;
   rerun with other takes or settings if clips show walls or nothing happening. Kills on camera raise a clip's score
   (`--kill 0.6`; 0 = judge by the picture only), so fights and double kills come first.
5. **Before a film goes out** (a reel, or anything cut from it), check the finished file:
   `python tools\flash_check.py reel.mp4` (too many flashes can trigger seizures) and, if it has sound,
   `python tools\av_sync.py reel.mp4`. Exit code 1 = fix it first; 2 from `av_sync.py` = **not measured, not passed**.
   What to do then, and tips for longer films: `docs/FINISH-A-FILM.md`.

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

- After an update of the toolkit, rebuild ForgeCam (`Build-ForgeCam.ps1`): an old `ForgeCam.u` logs no kills.
- The game's process can live on for ten seconds and more after its window closed. The recorder therefore stops when the
  WINDOW goes, not the process; otherwise the take ends with the desktop.
- ffmpeg exits with 0 even when its input breaks off early. `Complete-Take.ps1` compares length, size and sound with the
  raw recording and decodes the MP4 before it deletes anything.
- The picker says "not certain" when it cannot match the log to the video (very short takes, few cuts): it then uses the
  cuts it sees and ignores the kills. Takes of two minutes and more match reliably.
- UT2004 game time runs 1.1x faster than real time (TimeDilation): 180 game seconds are about 164 s of video. The
  recorder uses wall-clock timestamps and a constant 60 fps, so takes play at true speed; the picker matches the log
  to the video with that factor.
- The recorder is gfxcapture (ffmpeg 8 or newer): it records the game's own window, so a pop-up or another window on
  the desktop never lands in a take. A locked screen or a minimized game gives no video (the script stops with an
  error). Record with nothing else running: a render or an editor in the background costs half the frames.
- **Smooth takes on a slow PC:** `-Speed 0.25` runs the game at a quarter of its speed while it is recorded, so no picture
  is missed. Then `ffmpeg -i take.mp4 -vf "setpts=0.25*PTS,fps=60" -an smooth.mp4`, or keep it as slow motion. A live
  flight at full speed had a third of its pictures twice. `-Skill 7` is Godlike.
- The whole window must be on the screen: what hangs over the edge is recorded as an old, frozen picture. On a 1920x1080
  screen use at most `-Width 1824 -Height 1026`.
- Game sound: add `-Sound` (needs `pip install soundcard`). `loop_rec.py` records what the default output device
  plays (WASAPI loopback) and the script lines it up with the video by wall clock. The loopback hears the output
  AFTER volume and mute: a muted or turned-down device records silence or mush, so the game must really play (a
  headset keeps the room quiet). Ask the user before unmuting anything, and say that everything the computer plays
  lands in the take (mute notifications). A headset microphone can share the output's name: the recorder picks the
  device by id. The picker keeps the sound when every take has it and writes `reel.clips.json` (clip starts).
- UnrealScript has no exponent literals: `1e9` compiles silently as 1.
- The stock chase camera in tight rooms ends up pressed into the bot or a wall; that is why pov and drone exist and
  why the picker drops windows whose frame is mostly blur (a wall right in front of the camera).
