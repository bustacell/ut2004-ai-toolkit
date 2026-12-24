# Shared file of the UT AI toolkits: one copy serves several games. Change it in the toolkit core, then sync.
"""Tests for the atlas geometry (ue2geo.py, levels.py, atlas_read.py) on made-up shapes; no game files needed.

    python -m unittest discover -s tests -v
"""
import os
import struct
import sys
import unittest
from unittest import mock

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools')
sys.path[:0] = [os.path.join(TOOLS, 'atlas'), os.path.join(TOOLS, 'mapgen')]
import atlas_read  # noqa: E402
import kit_survey  # noqa: E402
import levels  # noqa: E402
import ue2geo  # noqa: E402


def square(x0, y0, x1, y1, z=0.0, src='bsp', **more):
    return dict(v=[[x0, y0, z], [x1, y0, z], [x1, y1, z], [x0, y1, z]], z=z, src=src, **more)


class Geometry(unittest.TestCase):
    def test_yaw_turns_x_into_y(self):
        p = ue2geo.transform(dict(Location=[10, 0, 0], Rotation=[0, 16384, 0], DrawScale=2.0))((1, 0, 0))
        for a, b in zip(p, (10, 2, 0)):
            self.assertAlmostEqual(a, b)

    def test_pivot_is_taken_off_first(self):
        p = ue2geo.transform(dict(PrePivot=[5, 0, 0], DrawScale3D=[1, 1, 3]))((5, 0, 2))
        self.assertEqual(tuple(p), (0, 0, 6))

    def test_mesh_triangles_are_stored_clockwise(self):
        verts, up = [(0, 0, 0), (100, 0, 0), (0, 100, 0)], (0, 2, 1)
        for tri, scale, n in ((up, [1, 1, 1], 1), (up[::-1], [1, 1, 1], 0), (up, [-1, 1, 1], 1)):
            floors = []
            atlas_read.mesh_faces((verts, [tri]), dict(DrawScale3D=scale), floors, [])
            self.assertEqual(len(floors), n)


class FakeMap:
    exports = [dict(name=n, cls=c, size=1, p=dict(Location=[250, 250, 50], **p)) for n, c, p in (
        ('Start0', 'PlayerStart', {}), ('Start1', 'PlayerStart', dict(bDeleteMe=True)),
        ('Start2', 'PlayerStart', dict(bDeleteMe=False)), ('Lamp0', 'Light', dict(LightBrightness=10)),
        ('Lamp1', 'Light', dict(LightBrightness=99, bDeleteMe=True)), ('Mover1', 'Mover', dict(bDeleteMe=True)))]
    class_name = staticmethod(lambda e: e['cls'])
    props = staticmethod(lambda e: (e['p'], None))
    exports_of = staticmethod(lambda *c: [])
    path_of = staticmethod(lambda ref: 'Pack.Floor')


class Deleted(unittest.TestCase):
    """What a mapper deleted can still be in the file, marked bDeleteMe. The game never shows it."""

    def read(self, how):
        floor = ([(0, 0, 0), (500, 0, 0), (500, 500, 0), (0, 500, 0)], (0, 0, 1), 0, 1)
        with mock.patch.object(ue2geo, 'read_model', lambda *a: [floor]), \
                mock.patch.object(ue2geo, 'level_model', lambda *a: None), \
                mock.patch.object(atlas_read.ue2pkg, 'Pkg', lambda path: FakeMap):
            return how()

    def test_the_atlas_leaves_them_out(self):
        got = self.read(lambda: atlas_read.read_map('DM-Test.ut2'))
        self.assertEqual([t['name'] for t in got['things']], ['Start0', 'Start2'])
        self.assertEqual(sorted(got['nav']['points']), ['Start0', 'Start2'])

    def test_the_survey_leaves_them_out(self):
        got = self.read(lambda: kit_survey.survey('DM-Test.ut2', None, {}))
        self.assertEqual((got['lights']['n'], got['lights']['bright']), (1, 10))
        self.assertEqual(got['classes'], dict(Light=1))


class Terrain(unittest.TestCase):
    """A 2 x 2 heightmap is one quad; heights in world units along X and Y of the grid."""
    def quad(self, scale, east, north):
        h = [32768 + v for v in (0, east, north, east + north)]
        pkg = mock.Mock(exports=['heightmap'])
        with mock.patch.object(ue2geo, 'read_texture_mip0', lambda *a: (2, 2, struct.pack('<4H', *h))), \
                mock.patch.object(ue2geo, 'read_terrain_visibility', lambda *a: None):
            floors = []
            atlas_read.terrain_faces(None, pkg, dict(name='T'), dict(TerrainMap=1, TerrainScale=[*scale, 256.0]), floors)
        return floors

    def test_stretched_grid_uses_each_axis_own_spacing(self):
        floor, = self.quad((64.0, 128.0), 16, 56)   # 0.25 and 0.4375; the span over 64 would be 1.125
        self.assertAlmostEqual(floor['slope'], 1 - 1 / (1 + 0.25 ** 2 + 0.4375 ** 2) ** 0.5, places=3)
        self.assertEqual(self.quad((64.0, 128.0), 72, 0), [])   # a real cliff along the narrow side
        self.assertEqual(len(self.quad((64.0, 128.0), 0, 72)), 1)   # the same step along the wide side

    def test_a_hill_across_the_grid_is_as_steep_as_one_along_it(self):
        self.assertEqual(len(self.quad((100.0, 100.0), 65, 65)), 1)   # 0.92
        self.assertEqual(self.quad((100.0, 100.0), 75, 75), [])       # 1.06

    def test_a_mirrored_grid_is_no_cliff(self):
        self.assertEqual(len(self.quad((-96.0, -136.0), 20, 20)), 1)


class Levels(unittest.TestCase):
    def test_union_retries_on_a_grid_when_geos_gives_up(self):
        import shapely
        from unittest import mock
        real, calls = shapely.union_all, []

        def fussy(geoms, grid_size=None):
            calls.append(grid_size)
            if grid_size is None:
                raise shapely.errors.GEOSException('TopologyException: Ring edge missing')
            return real(geoms, grid_size=grid_size)
        with mock.patch.object(shapely, 'union_all', fussy):
            lev = levels.split_levels([square(0, 0, 1000, 1000), square(0, 0, 1000, 1000, 512)])
        self.assertEqual(len(lev), 2)
        self.assertIn(0.01, calls)

    def test_stacked_floors_are_two_levels(self):
        lev = levels.split_levels([square(0, 0, 1000, 1000), square(0, 0, 1000, 1000, 512)])
        self.assertEqual(len(lev), 2)
        self.assertTrue(0 < lev[0]['z1'] < 512)

    def test_floors_side_by_side_are_one_level(self):
        self.assertEqual(len(levels.split_levels([square(0, 0, 1000, 1000), square(1000, 0, 2000, 1000, 512)])), 1)

    def test_floor_nobody_plays_on_is_dropped(self):
        room, sky = square(0, 0, 500, 500), square(5000, 5000, 5500, 5500)
        self.assertEqual(levels.playable_floors([room, sky], [(250, 250, 50)]), [room])

    def test_a_beam_overhead_is_no_floor(self):
        floor, beam = square(0, 0, 200, 200, 0, 'mesh'), square(0, 0, 200, 200, 600, 'mesh')
        self.assertEqual(levels.standable([floor, beam], [(100, 100, 50)]), [floor])

    def test_terrain_needs_a_walkable_way(self):
        hill = [square(0, 0, 1, 1, 0, 'terrain', tq=('T', i, 0)) for i in (0, 1, 3)]   # quad 2 is a cliff
        self.assertEqual(len(levels.walkable_terrain(hill, {('T', 0, 0)})), 2)

    def test_teleporters_find_their_exit(self):
        a = dict(cat='teleporter', url='out', tag='in', loc=[0, 0, 0])
        b = dict(cat='teleporter', url='', tag='Out', loc=[9, 9, 9])
        levels.link_teleporters([a, b])
        self.assertEqual(a['dest'], [9, 9, 9])
        self.assertNotIn('dest', b)


if __name__ == '__main__':
    unittest.main()
