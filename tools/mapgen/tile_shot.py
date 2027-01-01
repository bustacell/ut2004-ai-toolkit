r"""The picture side of Film-4K.ps1: cuts every picture of a camera move into pieces the game window can draw, and joins
the screenshots of the pieces again.

  python tools\mapgen\tile_shot.py prepare SHOT.shot.json PLAN.json --ini LINES.txt [--size 3840x2160] [--grid 2]
  python tools\mapgen\tile_shot.py join PLAN.json SCREENSHOT_DIR OUT.mp4|OUT_DIR [--pid GAME] [--crf 14] [--keep]

prepare: for every picture the place, the direction of every piece and the smallest view that covers them all. --grid 2
makes four pieces, --grid 3 nine: sharper edges, twice the time. LINES.txt goes into the .ini of the game.
join: turns every piece into the plane of the whole picture (the same place, only another direction, so this is exact),
blends the narrow overlaps and writes the film, or PNG pictures into a folder. It works while the game still records and
deletes the screenshots it has used (--keep: not). With --pid it holds the game when too many of them are waiting.
Exit code 0: all pictures joined. 1: pictures missing or the pieces do not fit. 3: this game does not widen its view
(record again with Film-4K.ps1 -NoWiden). Needs opencv-python and numpy, FFmpeg for films.
"""
import argparse
import ctypes
import json
import math
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import shotfile                                                                                    # noqa: E402

FEATHER = .012                                   # half the width of a blended overlap, as a share of the picture width
SPARE = 1.008                                    # the view of a piece is this much larger than needed
TURN = 32768 / math.pi                           # rotation units per radian


def axes(pitch, yaw, roll):
    """forward, right and up of a game rotation (in rotation units), as rows"""
    p, y, r = pitch / TURN, yaw / TURN, roll / TURN
    sp, cp, sy, cy, sr, cr = math.sin(p), math.cos(p), math.sin(y), math.cos(y), math.sin(r), math.cos(r)
    return np.array([[cp * cy, cp * sy, sp],
                     [sr * sp * cy - cr * sy, sr * sp * sy + cr * cy, -sr * cp],
                     [-(cr * sp * cy + sr * sy), cy * sr - cr * sp * sy, cr * cp]])


def rotator(forward, up):
    """the game rotation (whole units) that looks forward with up at the top"""
    f = forward / np.linalg.norm(forward)
    pitch, yaw = math.asin(max(-1.0, min(1.0, f[2]))), math.atan2(f[1], f[0])
    _, right, top = axes(pitch * TURN, yaw * TURN, 0)
    roll = math.atan2(up @ right, up @ top)
    return [round(v * TURN) for v in (pitch, yaw, roll)]


def camera(f):
    """axes of a picture of the shot; roll turns the picture clockwise, as in the shot format"""
    d = np.subtract(f['at'], f['p'])
    a = axes(*rotator(d, np.array([0, 0, 1.0]))[:2], 0)
    a[0] = d / np.linalg.norm(d)                                 # not rounded: only the pieces have whole units
    side = np.cross([0, 0, 1.0], a[0])
    if np.linalg.norm(side) > 1e-6:
        a[1] = side / np.linalg.norm(side)
    a[2] = np.cross(a[0], a[1])
    r = math.radians(f.get('roll', 0.0))
    return np.array([a[0], a[1] * math.cos(r) + a[2] * math.sin(r), a[2] * math.cos(r) - a[1] * math.sin(r)])


def split(n, size, feather):
    """[(first, last + 1)] of n overlapping pieces of size pixels"""
    return [(max(0, round(size * i / n) - feather), min(size, round(size * (i + 1) / n) + feather)) for i in range(n)]


def boxes(size, grid):
    w, h = size
    m = max(2, round(w * FEATHER))
    return [(x, y) for y in split(grid, h, m) for x in split(grid, w, m)]


def pieces(f, size, grid):
    """-> (rotations, half width, half height) for one picture of the shot"""
    w, h = size
    a, t = camera(f), math.tan(math.radians(f.get('fov', 90.0)) / 2)
    at = lambda x, y: np.array([1, (x / w * 2 - 1) * t, (1 - y / h * 2) * t * h / w]) @ a          # noqa: E731
    turn, wide, high = [], 0.0, 0.0
    for (x0, x1), (y0, y1) in boxes(size, grid):
        r = rotator(at((x0 + x1) / 2, (y0 + y1) / 2), a[2])
        turn.append(r)
        b = axes(*r)
        for x in (x0, (x0 + x1) / 2, x1):
            for y in (y0, (y0 + y1) / 2, y1):
                d = b @ at(x, y)
                wide, high = max(wide, abs(d[1] / d[0])), max(high, abs(d[2] / d[0]))
    return turn, wide * SPARE, high * SPARE


def prepare(shot, size, grid):
    out = []
    for f in shot['frames']:
        turn, wide, high = pieces(f, size, grid)
        out.append({'p': f['p'], 'axes': camera(f).tolist(), 'fov': f.get('fov', 90.0), 'turn': turn, 'wide': round(wide, 6), 'high': round(high, 6)})
    return {'size': list(size), 'grid': grid, 'fps': shot['fps'], 'map': shot.get('map'), 'name': shot.get('name'), 'frames': out}


def ini_lines(plan):
    rows = ['[ForgeCam.ForgeTiles]']
    for i, f in enumerate(plan['frames']):
        v = [i, *(f'{x:.3f}' for x in f['p']), f'{f["wide"]:.6f}', f'{f["high"]:.6f}', *(x for r in f['turn'] for x in r)]
        rows.append('Shot=' + ','.join(map(str, v)))
    return rows


# ---------- joining ----------

def half_width(f, w, h, narrow=False):
    """tangent of half the view of a screenshot of w x h; narrow: the game did not widen it"""
    v = max(f['wide'], f['high'] * w / h)
    return v / (w / h * .75) if narrow else v


def lens(t, w, h):
    """(forward, right, up) -> pixel, for a picture of w x h whose half width has the tangent t; pixel centres are whole"""
    k = w / 2 / t
    return np.array([[w / 2 - .5, k, 0], [h / 2 - .5, 0, -k], [1, 0, 0]])


def ramp(a, b, size, m):
    """weight along one side of a piece a..b: 1 inside, falling to 0 over the overlap"""
    n = b - a
    k = np.ones(n, np.float32)
    up = (np.arange(2 * m, dtype=np.float32) + .5) / (2 * m)
    if a > 0:
        k[:2 * m] = up
    if b < size:
        k[-2 * m:] = up[::-1]
    return k


def join(plan, f, shots, narrow=False):
    """-> (picture, mean difference of the pieces where they overlap)"""
    w, h = plan['size']
    m = max(2, round(w * FEATHER))
    whole = np.linalg.inv(lens(math.tan(math.radians(f['fov']) / 2), w, h) @ np.array(f['axes']))
    out, seams, done = np.zeros((h, w, 3), np.float32), [], []
    for ((x0, x1), (y0, y1)), r, s in zip(boxes((w, h), plan['grid']), f['turn'], shots):
        sh, sw = s.shape[:2]
        to = lens(half_width(f, sw, sh, narrow), sw, sh) @ axes(*r) @ whole
        corners = to @ np.array([[x0, x1 - 1, x0, x1 - 1], [y0, y0, y1 - 1, y1 - 1], [1, 1, 1, 1]], float)
        u, v = corners[:2] / corners[2]
        if not narrow and (min(u.min(), v.min()) < -.5 or u.max() > sw - .5 or v.max() > sh - .5):
            raise ValueError('a piece does not cover its part of the picture')
        part = cv2.warpPerspective(s, to @ np.array([[1, 0, x0], [0, 1, y0], [0, 0, 1.0]]), (x1 - x0, y1 - y0),
                                   flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
        for (a0, a1, b0, b1), q in done:                         # how well does it agree with its neighbours?
            c0, c1, d0, d1 = max(a0, x0), min(a1, x1), max(b0, y0), min(b1, y1)
            if c1 - c0 > 0 and d1 - d0 > 0 and max(c1 - c0, d1 - d0) > 3 * m:
                seams.append(float(cv2.absdiff(part[d0 - y0:d1 - y0, c0 - x0:c1 - x0], q[d0 - b0:d1 - b0, c0 - a0:c1 - a0]).mean()))
        done.append(((x0, x1, y0, y1), part))
        k = ramp(y0, y1, h, m)[:, None] * ramp(x0, x1, w, m)[None]
        out[y0:y1, x0:x1] += part * k[..., None]
    return cv2.convertScaleAbs(out), (float(np.mean(seams)) if seams else 0.0)


def complete(path):
    """the screenshot, if the game has finished writing it"""
    for end in ('.png', '.bmp'):
        try:
            with open(path + end, 'rb') as f:
                b = f.read()
        except OSError:
            continue
        if (b[-8:-4] == b'IEND') if end == '.png' else (len(b) > 54 and len(b) >= int.from_bytes(b[2:6], 'little')):
            return cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_COLOR)
    return None


class Game:
    """holds the game while its pictures wait, so the disk does not fill up"""

    def __init__(self, pid):
        self.h, self.held, self.times = None, False, 0
        if pid:
            k = ctypes.WinDLL('kernel32', use_last_error=True)
            k.OpenProcess.restype = ctypes.c_void_p
            self.k, self.nt = k, ctypes.WinDLL('ntdll')
            self.h = ctypes.c_void_p(k.OpenProcess(0x100000 | 0x800, False, pid))        # SYNCHRONIZE | SUSPEND_RESUME
            if not self.h.value:
                raise SystemExit(f'cannot open the game (process {pid})')

    def hold(self, on):
        if self.h and on != self.held:
            (self.nt.NtSuspendProcess if on else self.nt.NtResumeProcess)(self.h)
            self.held, self.times = on, self.times + on

    def gone(self):
        return bool(self.h) and self.k.WaitForSingleObject(self.h, 0) == 0


class Film:
    """writes an .mp4/.mkv with FFmpeg, or numbered PNG files into a folder"""

    def __init__(self, out, size, fps, crf):
        self.out, self.n, self.p = out, 0, None
        if out.lower().endswith(('.mp4', '.mkv', '.mov')):
            os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
            self.p = subprocess.Popen(
                ['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{size[0]}x{size[1]}', '-r', f'{fps:g}', '-i', '-',
                 '-vf', 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p', '-c:v', 'libx264', '-preset', 'fast', '-crf', str(crf),
                 '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-movflags', '+faststart', out], stdin=subprocess.PIPE)
        else:
            os.makedirs(out, exist_ok=True)

    def add(self, a):
        if self.p:
            self.p.stdin.write(a.tobytes())
        elif not cv2.imwrite(os.path.join(self.out, f'{self.n:05d}.png'), a, [cv2.IMWRITE_PNG_COMPRESSION, 1]):
            raise SystemExit(f'cannot write into {self.out}')
        self.n += 1

    def close(self):
        if self.p:
            self.p.stdin.close()
            if self.p.wait():
                raise SystemExit('FFmpeg could not write the film')


def run(plan, src, out, pid=None, crf=14, keep=False, wait=60, waiting=240, workers=5):
    """joins while the game records; -> exit code"""
    n, frames = plan['grid'] ** 2, plan['frames']
    name = lambda i, k: os.path.join(src, f'Shot{i * n + k:05d}')                                  # noqa: E731
    exists = lambda i: i < len(frames) and any(os.path.exists(name(i, n - 1) + e) for e in ('.png', '.bmp'))  # noqa: E731
    game, film = Game(pid), Film(out, plan['size'], plan['fps'], crf)
    start, seams, last, made, jobs = time.time(), [], time.time(), 0, {}

    def work(i, shots):
        r = join(plan, frames[i], shots)
        for k in range(n if not keep else 0):
            for e in ('.png', '.bmp'):
                for _ in range(20):
                    try:
                        os.remove(name(i, k) + e)
                    except FileNotFoundError:
                        pass
                    except OSError:                              # a virus scanner can still be reading it
                        time.sleep(.1)
                        continue
                    break
        return r

    try:
        with ThreadPoolExecutor(workers) as ex:
            todo, have = 0, []                                   # have: pieces of picture `todo` read so far
            while made < len(frames):
                moved = False
                while todo < len(frames) and len(jobs) < workers + 2:
                    while len(have) < n and (a := complete(name(todo, len(have)))) is not None:
                        have.append(a)
                    if len(have) < n:
                        break
                    if todo == 0:
                        good, bad = join(plan, frames[0], have)[1], join(plan, frames[0], have, True)[1]
                        print(f'pieces of {have[0].shape[1]}x{have[0].shape[0]}, difference at the seams {good:.2f}', flush=True)
                        if bad < good * .6:
                            print('this game does not widen its view on a wide screen: record again with -NoWiden')
                            return 3
                    jobs[todo] = ex.submit(work, todo, have)
                    todo, have, moved, last = todo + 1, [], True, time.time()
                while made in jobs and (jobs[made].done() or len(jobs) > workers + 1):
                    a, s = jobs.pop(made).result()
                    film.add(a)
                    seams.append(s)
                    made, moved, last = made + 1, True, time.time()
                    if made % 100 == 0:
                        print(f'{made} of {len(frames)} pictures, {time.time() - start:.0f} s', flush=True)
                # hold the game only while finished pictures are in store, or a half-written one would be waited for
                game.hold(exists(todo + 8) and sum(x.startswith('Shot') for x in os.listdir(src)) > waiting if not game.held else exists(todo + 4))
                if not moved:
                    if time.time() - last > (5 if game.gone() else wait) and not jobs:
                        print(f'picture {todo} did not come: the game has ' + ('ended' if game.gone() else f'sent nothing for {wait} s'))
                        break
                    time.sleep(.03)
    finally:
        game.hold(False)
        film.close()
    worst = int(np.argmax(seams)) if seams else 0
    print(f'{made} of {len(frames)} pictures joined in {time.time() - start:.0f} s, game held {game.times} times')
    if seams:
        print(f'difference at the seams: {np.mean(seams):.2f} on average, {seams[worst]:.2f} at most (picture {worst})')
    return 0 if made == len(frames) else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description='Cuts a camera move into pieces for the game window and joins the screenshots.')
    sp = ap.add_subparsers(dest='cmd', required=True)
    p = sp.add_parser('prepare')
    p.add_argument('shot')
    p.add_argument('plan')
    p.add_argument('--ini', required=True, help='writes the lines for the .ini of the game')
    p.add_argument('--size', default='3840x2160')
    p.add_argument('--grid', type=int, default=2, choices=(1, 2, 3, 4))
    p.add_argument('--fps', type=float, help='other picture rate than the shot has')
    p = sp.add_parser('join')
    p.add_argument('plan')
    p.add_argument('shots')
    p.add_argument('out')
    p.add_argument('--pid', type=int)
    p.add_argument('--crf', type=int, default=14)
    p.add_argument('--keep', action='store_true', help='keep the screenshots')
    a = ap.parse_args(argv)
    if a.cmd == 'join':
        with open(a.plan, encoding='utf-8') as f:
            return run(json.load(f), a.shots, a.out, a.pid, a.crf, a.keep)
    try:
        size = tuple(int(v) for v in a.size.lower().split('x'))
        if len(size) != 2 or any(v < 64 or v % 2 for v in size):
            raise ValueError('--size needs two even numbers, for example 3840x2160')
        shot = shotfile.load(a.shot)
        if a.fps:
            shot = shotfile.resample(shot, a.fps)
        if shot['fps'] != round(shot['fps']):
            raise ValueError(f'the shot has {shot["fps"]:g} pictures per second; the game needs a whole number, use --fps')
    except (OSError, ValueError) as e:
        raise SystemExit(str(e))
    plan = prepare(shot, size, a.grid)
    with open(a.plan, 'w', encoding='utf-8') as f:
        json.dump(plan, f)
    with open(a.ini, 'w', encoding='ascii', newline='\r\n') as f:
        f.write('\n'.join(ini_lines(plan)) + '\n')
    print(f'{len(plan["frames"])} pictures at {plan["fps"]:g} per second, {a.grid ** 2} pieces each')
    return 0


if __name__ == '__main__':
    sys.exit(main())
