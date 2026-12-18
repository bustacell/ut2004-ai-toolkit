# Shared file of the UT AI toolkits: one copy serves several games. Change it in the toolkit core, then sync.
"""Highlight reel from bot-match takes (Film-Map.ps1): find the director's hard cuts, score every shot frame by frame
and cut the best window of the best shots into one reel.

    python tools/mapgen/film_pick.py out_reel.mp4 take1.mp4 [take2.mp4 ...] [--seconds 70] [--clip 4.5]

Shots: the director's log (<take>.cuts.txt, game seconds) is matched to the hard cuts seen in the video (game time
runs 1.1x faster than real time in UT2003 and UT2004, the offset is found by search); without a log, detected cuts are used.
Score per frame (on a 320x180 copy): detail (edge density) + action (bright saturated pixels: muzzle flashes, shock
beams, explosions, blood) + motion inside the shot, minus "wall": the share of the frame that is blurry (low
Laplacian), which is what a wall or pillar right in front of the camera looks like. Windows where a wall fills much
of the frame are dropped.
Writes the reel (1920x1080, 60 fps, short fades) and <reel>_sheet.png with the middle frame of every clip.
No sound: the takes have none.
"""
import argparse
import json
import os
import subprocess
import sys

import cv2
import numpy as np


def analyse(path):
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 60
    prev = None
    rows = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        small = cv2.resize(frame, (320, 180), interpolation=cv2.INTER_AREA)
        g = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
        edges = cv2.Canny(g, 60, 140)
        detail = edges.mean() / 255
        action = ((hsv[..., 1] > 150) & (hsv[..., 2] > 150)).mean()
        # blurry cells (6x8 grid): a wall close to the camera is magnified texture with little fine detail
        lap = np.abs(cv2.Laplacian(g, cv2.CV_16S, ksize=3)).astype(np.float32)
        cells = lap.reshape(6, 30, 8, 40).mean(axis=(1, 3))
        wall = float((cells < 10).mean())
        diff = float(np.abs(g.astype(np.int16) - prev).mean()) if prev is not None else 0.0
        prev = g.astype(np.int16)
        rows.append((detail, action, diff, wall))
    cap.release()
    return fps, np.array(rows)


def shots(diffs, fps, cut=28.0):
    """Frame indices where a hard cut happens (big frame difference)."""
    idx = [i for i in range(1, len(diffs)) if diffs[i] > cut and diffs[i] > 2.5 * np.median(diffs[max(0, i - 30):i] + 1)]
    bounds = []
    last = None
    for i in idx:
        if last is None or i - last > fps * 0.5:
            bounds.append(i)
            last = i
    return bounds


def log_cuts(take, diff, fps):
    """Shot starts (frame indices) from the director's log, aligned to the video; None without a usable log."""
    path = os.path.splitext(take)[0] + '.cuts.txt'
    if not os.path.exists(path):
        return None
    times = []
    for line in open(path, encoding='utf-8', errors='replace'):
        if 'ForgeFilm cut ' in line:
            try:
                times.append(float(line.split('ForgeFilm cut ')[1].split()[0]))
            except ValueError:
                pass
    if len(times) < 3:
        return None
    hard = np.flatnonzero(diff > 20) / fps
    best = (0, 0, 0)
    for dil in (1.0, 1.05, 1.1, 1.15):
        for off in np.arange(0, 40, 1 / fps):
            real = np.array(times) / dil + off
            k = np.clip(np.searchsorted(hard, real), 1, max(1, hard.size - 1))
            near = np.minimum(np.abs(hard[k - 1] - real), np.abs(hard[np.minimum(k, hard.size - 1)] - real))
            hits = int((near < 1.5 / fps).sum()) if hard.size else 0
            if hits > best[0]:
                best = (hits, dil, off)
    hits, dil, off = best
    print(f'  log: {len(times)} cuts, {hits} matched (time x1/{dil}, offset {off:.2f} s)')
    if hits < len(times) * 0.5:
        return None
    return [int(round((t / dil + off) * fps)) for t in times]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('out')
    ap.add_argument('takes', nargs='+')
    ap.add_argument('--seconds', type=float, default=70)
    ap.add_argument('--clip', type=float, default=4.5)
    ap.add_argument('--maxwall', type=float, default=0.20)
    a = ap.parse_args()

    cands = []
    for t in a.takes:
        fps, m = analyse(t)
        detail, action, diff, wall = m.T
        motion = np.where(diff > 28, 0, diff)          # motion inside a shot, not the cut itself
        score = 4 * detail + 25 * action + 0.08 * motion - 3.0 * wall
        b = log_cuts(t, diff, fps) or shots(diff, fps)
        b = [x for x in b if 0 <= x < len(m)]
        if not b:
            continue
        b = b + [len(m)]
        for s0, s1 in zip(b[:-1], b[1:]):
            s0 += int(0.25 * fps)                         # skip the first instant after a cut
            s1 -= int(0.25 * fps)
            n = int(a.clip * fps)
            if s1 - s0 < int(2.2 * fps):
                continue
            n = min(n, s1 - s0)
            cs = np.convolve(score[s0:s1], np.ones(n) / n, mode='valid')
            k = int(cs.argmax())
            w = wall[s0 + k:s0 + k + n]
            if (w > 0.4).mean() > a.maxwall:
                continue
            cands.append((float(cs[k]), t, (s0 + k) / fps, n / fps, float(w.mean())))
        print(f'{os.path.basename(t)}: {len(b) - 1} shots')
    cands.sort(reverse=True)
    pick, total = [], 0.0
    for c in cands:
        if total >= a.seconds:
            break
        pick.append(c)
        total += c[3]
    order = {t: i for i, t in enumerate(a.takes)}
    pick.sort(key=lambda c: (order[c[1]], c[2]))
    print(f'{len(pick)} clips, {total:.1f} s of {len(cands)} candidate shots')
    for sc, t, st, du, wl in pick:
        print(f'  {os.path.basename(t)} {st:7.2f} +{du:.2f}  score {sc:.3f} wall {wl:.2f}')

    # render: trim, scale to 1080p, concat, short fades at both ends
    # the game's sound comes along when every take has a sound track (Film-Map.ps1 -Sound)
    def has_audio(t):
        r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'a', '-show_entries', 'stream=index',
                            '-of', 'csv=p=0', t], capture_output=True, text=True)
        return bool(r.stdout.strip())
    sound = all(has_audio(t) for t in {c[1] for c in pick})
    inputs, parts = [], []
    for i, (sc, t, st, du, wl) in enumerate(pick):
        inputs += ['-ss', f'{st:.3f}', '-t', f'{du:.3f}', '-i', t]
        parts.append(f'[{i}:v]scale=1920:1080:flags=lanczos,fps=60,setsar=1,setpts=PTS-STARTPTS[v{i}]')
        if sound:   # 20 ms fades: no clicks at the cuts
            parts.append(f'[{i}:a]aresample=48000,atrim=0:{du:.3f},asetpts=PTS-STARTPTS,'
                         f'afade=t=in:d=0.02,afade=t=out:st={max(0, du - 0.02):.3f}:d=0.02[a{i}]')
    seq = ''.join(f'[v{i}][a{i}]' if sound else f'[v{i}]' for i in range(len(pick)))
    chain = ';'.join(parts) + ';' + seq + f'concat=n={len(pick)}:v=1:a={int(sound)}' + \
        ('[cv][ca];[cv]' if sound else ',') + \
        f'fade=t=in:d=0.4,fade=t=out:st={total - 0.6:.2f}:d=0.6[out]'
    maps = ['-map', '[out]'] + (['-map', '[ca]', '-c:a', 'aac', '-b:a', '256k'] if sound else [])
    cmd = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y'] + inputs + \
          ['-filter_complex', chain] + maps + ['-c:v', 'libx264', '-preset', 'slow', '-crf', '17',
           '-pix_fmt', 'yuv420p', '-movflags', '+faststart', a.out]
    subprocess.run(cmd, check=True)

    # contact sheet: middle frame of each clip
    thumbs = []
    for sc, t, st, du, wl in pick:
        cap = cv2.VideoCapture(t)
        cap.set(cv2.CAP_PROP_POS_MSEC, (st + du / 2) * 1000)
        ok, f = cap.read()
        cap.release()
        if ok:
            thumbs.append(cv2.resize(f, (384, 216)))
    if thumbs:
        cols = 5
        while len(thumbs) % cols:
            thumbs.append(np.zeros_like(thumbs[0]))
        sheet = np.vstack([np.hstack(thumbs[r:r + cols]) for r in range(0, len(thumbs), cols)])
        cv2.imwrite(os.path.splitext(a.out)[0] + '_sheet.png', sheet)
    # clip list: where each clip starts in the reel and where it came from
    clips, at = [], 0.0
    for sc, t, st, du, wl in pick:
        clips.append({'reel_start': round(at, 3), 'seconds': round(du, 3), 'take': os.path.basename(t),
                      'take_start': round(st, 3), 'score': round(sc, 4)})
        at += du
    with open(os.path.splitext(a.out)[0] + '.clips.json', 'w') as fh:
        json.dump({'sound': sound, 'clips': clips}, fh, indent=1)
    print('reel ->', a.out, '(with game sound)' if sound else '(no sound)')


if __name__ == '__main__':
    sys.exit(main())
