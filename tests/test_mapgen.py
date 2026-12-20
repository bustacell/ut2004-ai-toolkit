# Shared file of the UT AI toolkits: one copy serves several games. Change it in the toolkit core, then sync.
"""Tests for the map generator (t3d.py, arena.py, forge_layout.py, path_check.py); no game files needed.

    python -m unittest discover -s tests -v
"""
import os
import re
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools', 'mapgen'))
import arena  # noqa: E402
import forge_layout  # noqa: E402
import path_check  # noqa: E402
import t3d  # noqa: E402


def written(write):
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, 'a.t3d')
        write(p)
        with open(p) as f:
            return f.read()


def vec(line):
    return [float(v) for v in line.split()[1].split(',')]


def brushes(text):
    """[(CsgOper, [(normal, vertex, ...)])] in build order, without the editor's builder brush."""
    out = []
    for b in re.findall(r'Begin Actor Class=Brush.*?End Actor', text, re.S):
        polys = [[vec(x) for x in re.findall(r'(?:Normal|Vertex) .*', p)]
                 for p in re.findall(r'Begin Polygon.*?End Polygon', b, re.S)]
        op = re.search(r'CsgOper=(\w+)', b).group(1)
        if op != 'CSG_Active':
            out.append((op, polys))
    return out


def actors(text):
    """[(class, location)] of everything but brushes."""
    out = []
    for cls, body in re.findall(r'Begin Actor Class=(\w+) Name=\w+(.*?)End Actor', text, re.S):
        m = re.search(r'^\s+Location=\(X=(\S+),Y=(\S+),Z=(\S+)\)', body, re.M)
        if cls != 'Brush' and m:
            out.append((cls, tuple(float(v) for v in m.groups())))
    return out


def is_open(brs, p):
    """The last brush around a point decides: subtracted = air, added (or none) = solid."""
    for op, polys in reversed(brs):
        if all(sum(n[i] * (p[i] - v[i]) for i in range(3)) <= 0.01 for n, v, *_ in polys):
            return op == 'CSG_Subtract'
    return False


class Library(unittest.TestCase):
    def test_normals_point_out_of_the_brush(self):
        m = t3d.Map('x', 'y')
        m.box('CSG_Add', (0, 0, 0), (100, 200, 50), 'A.B.C')
        m.wedge('CSG_Add', (0, 0, 0), (100, 200, 50), '+x', 'A.B.C')
        for _, polys in brushes(written(m.write)):
            for n, v, *_ in polys:
                self.assertGreater(sum(a * (b - c) for a, b, c in zip(n, v, (60, 100, 15))), 0)

    def test_wedge_rises_where_it_says(self):
        m = t3d.Map('x', 'y')
        m.box('CSG_Subtract', (-500, -500, 0), (500, 500, 500), 'A.B.C')
        m.wedge('CSG_Add', (0, 0, 0), (100, 100, 100), '+x', 'A.B.C')
        b = brushes(written(m.write))
        self.assertFalse(is_open(b, (90, 50, 50)))
        self.assertTrue(is_open(b, (10, 50, 50)))

    def test_faces_keep_to_16_corners(self):
        m = t3d.Map('x', 'y')
        m.prism('CSG_Add', (0, 0), 100, 0, 50, 24, 'A.B.C')
        polys = re.findall(r'Begin Polygon.*?End Polygon', written(m.write), re.S)
        self.assertGreater(len(polys), 26)
        self.assertLessEqual(max(p.count('Vertex') for p in polys), 16)

    def test_meshes_are_loaded_once_per_package(self):
        m = t3d.Map('x', 'y')
        m.mesh('Pack.Group.A', (0, 0, 0))
        m.mesh('Pack.Group.B', (0, 0, 0))
        self.assertEqual(m.meshes_pre('G:').count('OBJ LOAD'), 1)

    def test_ctf_teams(self):
        m = t3d.Map('x', 'y', game='xGame.xCTFGame')
        for team in (0, 1):
            m.flag_base(team, 0, 0, 0)
            m.start(0, 0, 0, team=team)
        s = written(m.write)
        for part in ('Class=xRedFlagBase', 'Class=xBlueFlagBase', 'TeamNumber=0', 'TeamNumber=1'):
            self.assertIn(part, s)


class Arena(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s = written(arena.build)
        cls.brushes, cls.actors = brushes(s), actors(s)

    def test_nothing_is_buried(self):
        for cls, at in self.actors:
            with self.subTest(cls=cls, at=at):
                self.assertTrue(is_open(self.brushes, at))

    def test_a_player_can_walk_onto_every_ramp(self):
        # free floor for a player (25 uu radius) in front of the foot of every ramp, across its whole width
        ramps = [p for op, polys in self.brushes if op == 'CSG_Add' for p in polys if 0.7 < p[0][2] < 0.99]
        self.assertEqual(len(ramps), 4)
        for (nx, ny, _), *corners in ramps:
            low = min(v[2] for v in corners)
            a, b = [v for v in corners if v[2] == low]
            run = (nx * nx + ny * ny) ** 0.5
            for t in (0.1, 0.5, 0.9):
                for d in range(5, 76, 10):      # the normal leans toward the foot
                    at = [a[i] + t * (b[i] - a[i]) + d * (nx, ny)[i] / run for i in (0, 1)] + [low + 20]
                    with self.subTest(at=at):
                        self.assertTrue(is_open(self.brushes, at))


class Forge(unittest.TestCase):
    def test_plans_have_no_overlaps_and_no_lost_rooms(self):
        for seed in (1, 2, 3):
            with self.subTest(seed=seed):
                p = forge_layout.Plan(seed, 7).generate()
                self.assertEqual(len(p.rooms), 7)
                rects = [(r.x0, r.y0, r.x1, r.y1) for r in p.rooms]
                for i, a in enumerate(rects):
                    for b in rects[i + 1:]:
                        self.assertFalse(forge_layout._overlap(a, b))
                seen, todo = set(), [p.rooms[0].id]
                while todo:
                    r = todo.pop()
                    if r not in seen:
                        seen.add(r)
                        todo += [c.rb if c.ra == r else c.ra for c in p.corridors if r in (c.ra, c.rb)]
                self.assertEqual(seen, {r.id for r in p.rooms})

    def test_a_seed_gives_the_same_plan_again(self):
        a, b = (forge_layout.Plan(5, 7).generate() for _ in range(2))
        self.assertEqual((a.rooms, a.corridors), (b.rooms, b.corridors))


class Paths(unittest.TestCase):
    def test_a_one_way_drop_is_its_own_network(self):
        nets = path_check.scc([1, 2, 3], {1: [2], 2: [1, 3], 3: []})
        self.assertEqual(sorted(sorted(n) for n in nets), [[1, 2], [3]])


if __name__ == '__main__':
    unittest.main()
