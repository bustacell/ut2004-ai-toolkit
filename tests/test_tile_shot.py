"""tools/mapgen/tile_shot.py: a made-up world is drawn piece by piece and joined again."""
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools', 'mapgen'))
import tile_shot as T                                                                              # noqa: E402

SIZE, WINDOW = (640, 360), (400, 222)
VIEWS = [dict(p=[0, 0, 0], at=[10, 3, 1], fov=90), dict(p=[0, 0, 0], at=[-5, 9, -6], fov=100, roll=12), dict(p=[0, 0, 0], at=[3, -8, 7], fov=35, roll=-30)]


def world(d):
    """colour of a direction: soft waves all around"""
    d = d / np.linalg.norm(d, axis=-1, keepdims=True)
    return np.stack([127 + 110 * np.sin(9 * d[..., i] + 7 * d[..., (i + 1) % 3]) for i in range(3)], -1)


def draw(axes, half, size):
    w, h = size
    x, y = np.meshgrid((np.arange(w) + .5) / w * 2 - 1, 1 - (np.arange(h) + .5) / h * 2)
    d = axes[0] + x[..., None] * half * axes[1] + y[..., None] * half * h / w * axes[2]
    return np.clip(world(d), 0, 255).round().astype(np.uint8)


def shots(plan, i, narrow=False):
    f = plan['frames'][i]
    return [draw(T.axes(*r), T.half_width(f, *WINDOW, narrow), WINDOW) for r in f['turn']]


def whole(plan, i):
    f = plan['frames'][i]
    return draw(np.array(f['axes']), math.tan(math.radians(f['fov']) / 2), SIZE)


def plan(grid=2, n=3):
    return T.prepare({'fps': 30, 'frames': (VIEWS * n)[:n]}, SIZE, grid)


class Geometry(unittest.TestCase):
    def test_rotator_and_axes_agree(self):
        for v in ((100, 200, 300), (-9000, 30000, -12000), (12000, -20000, 5000)):
            a = T.axes(*v)
            self.assertTrue(np.allclose(a @ a.T, np.eye(3)))
            self.assertEqual(T.rotator(a[0], a[2]), list(v))

    def test_roll_turns_the_picture_clockwise(self):
        a = T.camera(dict(p=[0, 0, 0], at=[1, 0, 0], roll=30))
        up = np.array([0, 0, 1.0])
        self.assertGreater(up @ a[1], 0)                         # what was above the middle is now right of it
        self.assertGreater(up @ a[2], 0)
        level = T.camera(dict(p=[1, 2, 3], at=[1, 12, 3]))
        self.assertTrue(np.allclose(level, [[0, 1, 0], [-1, 0, 0], [0, 0, 1]]))

    def test_looking_straight_down(self):
        a = T.camera(dict(p=[0, 0, 0], at=[0, 0, -5]))
        self.assertTrue(np.allclose(a @ a.T, np.eye(3)))

    def test_ramps_add_up_to_one(self):
        for n in (1, 2, 3):
            k = np.zeros(640)
            for a, b in T.split(n, 640, 8):
                k[a:b] += T.ramp(a, b, 640, 8)
            self.assertTrue(np.allclose(k, 1))

    def test_pieces_join_to_the_whole_picture(self):
        for grid in (1, 2, 3):
            p = plan(grid)
            for i in range(3):
                got, seam = T.join(p, p['frames'][i], shots(p, i))
                off = cv2.absdiff(got, whole(p, i))
                self.assertLess(off.mean(), .6)
                self.assertLessEqual(off.max(), 6)
                self.assertLess(seam, 1)

    def test_game_that_does_not_widen(self):
        p = plan()
        s = shots(p, 0, narrow=True)
        self.assertLess(T.join(p, p['frames'][0], s, True)[1], .6 * T.join(p, p['frames'][0], s)[1])

    def test_piece_that_is_too_small(self):
        p = plan()
        p['frames'][0]['wide'] *= .8
        p['frames'][0]['high'] *= .8
        self.assertRaises(ValueError, T.join, p, p['frames'][0], shots(p, 0))


class Files(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix='tiles-test-')
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.src, self.out = os.path.join(self.dir, 'src'), os.path.join(self.dir, 'out')
        os.mkdir(self.src)

    def save(self, p, count, end='.png', pause=0.0):
        k = 0
        for i in range(len(p['frames'])):
            for s in shots(p, i):
                if k < count:
                    cv2.imwrite(os.path.join(self.src, f'Shot{k:05d}{end}'), s)
                    time.sleep(pause)
                k += 1

    def test_prepare(self):
        shot, plan_file, ini = (os.path.join(self.dir, n) for n in ('a.shot.json', 'plan.json', 'lines.txt'))
        T.shotfile.save(T.shotfile.new(VIEWS, 30, map='DM-Test'), shot)
        self.assertEqual(T.main(['prepare', shot, plan_file, '--ini', ini, '--fps', '60']), 0)
        with open(ini) as f:
            rows = f.read().split('\n')
        self.assertEqual(rows[0], '[ForgeCam.ForgeTiles]')
        v = rows[3][5:].split(',')
        self.assertEqual((len([r for r in rows if r.startswith('Shot=')]), v[0], len(v)), (5, '2', 6 + 12))
        with open(plan_file) as f:
            p = json.load(f)
        self.assertEqual((p['fps'], p['size'], p['map']), (60, [3840, 2160], 'DM-Test'))
        for bad in (['--size', '4k'], ['--size', '3841x2160'], ['--fps', '23.976']):
            self.assertRaises(SystemExit, T.main, ['prepare', shot, plan_file, '--ini', ini, *bad])

    def test_join_while_the_game_still_writes(self):
        p = plan(n=12)
        t = threading.Thread(target=self.save, args=(p, 99), kwargs={'pause': .01})
        t.start()
        self.assertEqual(T.run(p, self.src, self.out, wait=5), 0)
        t.join()
        self.assertEqual(len(os.listdir(self.out)), 12)
        self.assertEqual(os.listdir(self.src), [])               # used screenshots are gone
        self.assertLess(cv2.absdiff(cv2.imread(os.path.join(self.out, '00010.png')), whole(p, 10)).mean(), .6)

    def test_bmp_keep_and_missing_picture(self):
        p = plan()
        self.save(p, 10, '.bmp')
        self.assertEqual(T.run(p, self.src, self.out, keep=True, wait=.5), 1)
        self.assertEqual((len(os.listdir(self.out)), len(os.listdir(self.src))), (2, 10))

    def test_narrow_game_stops_at_once(self):
        p = plan()
        for k, s in enumerate(shots(p, 0, narrow=True)):
            cv2.imwrite(os.path.join(self.src, f'Shot{k:05d}.png'), s)
        self.assertEqual(T.run(p, self.src, self.out, wait=.5), 3)

    def test_half_written_screenshot_waits(self):
        whole_file = os.path.join(self.src, 'Shot00000.png')
        cv2.imwrite(whole_file, np.zeros((50, 50, 3), np.uint8))
        self.assertIsNotNone(T.complete(whole_file[:-4]))
        with open(whole_file, 'r+b') as f:
            f.truncate(os.path.getsize(whole_file) - 6)
        self.assertIsNone(T.complete(whole_file[:-4]))

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'needs FFmpeg')
    def test_film(self):
        p, out = plan(n=6), os.path.join(self.dir, 'film.mp4')
        self.save(p, 99)
        self.assertEqual(T.run(p, self.src, out), 0)
        raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', out, '-f', 'rawvideo', '-vf', 'scale=in_color_matrix=bt709', '-pix_fmt', 'bgr24', '-'],
                             capture_output=True, check=True).stdout
        got = np.frombuffer(raw, np.uint8).reshape(-1, 360, 640, 3)
        self.assertEqual(len(got), 6)
        self.assertLess(cv2.absdiff(got[4], whole(p, 4)).mean(), 3)


if __name__ == '__main__':
    unittest.main()
