# Shared file of the UT AI toolkits: one copy serves several games. Change it in the toolkit core, then sync.
"""Forge layout: a deathmatch floor plan as rooms on several heights joined by corridors (with ramps), with loops.

The plan is pure data (no brushes): Room and Corridor records in Unreal units. forge_build.py turns it into
brushes, meshes, lights, items and bot paths. Every corridor joins two doors; a door sits on a room wall at the
room's floor or, on a balcony side, at balcony height. Rooms never overlap (a solid wall of at least WALL uu stays
between them), corridors never cross rooms or each other.

Room kinds:
  hub     the biggest, tallest room, balconies on its long sides, a centre feature
  atrium  tall, a balcony on one or two sides reached by a ramp
  hall    pillars, or a raised centre platform with ramps
  pit     a sunken centre reached by ramps
  cross   a small junction room

Usage (layout only, top-down preview): python forge_layout.py out.png [--seed N] [--rooms N]
"""
import math
import random
from dataclasses import dataclass, field

WALL = 256            # minimum solid between rooms
CORR_W = 320          # corridor width
DOOR_H = 256          # corridor headroom above its higher floor
BAL_H = 256           # balcony height above the room floor
BAL_D = 384           # balcony depth
SLOPE = 0.5           # ramp rise per run (26.6 degrees)
LANDING = 96          # flat floor at each corridor end


def _sides():
    return ('n', 's', 'e', 'w')


@dataclass
class Door:
    side: str          # wall of the room: n (+y), s (-y), e (+x), w (-x)
    a: float           # start along the wall (x for n/s, y for e/w)
    b: float           # end along the wall
    z: float           # floor height at the door
    corridor: int = -1


@dataclass
class Room:
    id: int
    kind: str
    x0: float
    y0: float
    x1: float
    y1: float
    z: float
    h: float
    balconies: dict = field(default_factory=dict)    # side -> depth
    doors: list = field(default_factory=list)
    feature: str = ''                                 # platform / pillars / pit / column
    style: int = 0                                    # material variant of the theme

    @property
    def cx(self): return (self.x0 + self.x1) / 2

    @property
    def cy(self): return (self.y0 + self.y1) / 2

    @property
    def w(self): return self.x1 - self.x0

    @property
    def d(self): return self.y1 - self.y0

    def wall(self, side):
        """(fixed coordinate of the wall plane, range start, range end) along the wall."""
        return {'n': (self.y1, self.x0, self.x1), 's': (self.y0, self.x0, self.x1),
                'e': (self.x1, self.y0, self.y1), 'w': (self.x0, self.y0, self.y1)}[side]

    def bal_z(self):
        return self.z + BAL_H


@dataclass
class Corridor:
    id: int
    ra: int
    rb: int
    axis: str          # 'x' (runs along x) or 'y'
    lo: float          # start along the axis (wall of the first room)
    hi: float          # end along the axis
    c0: float          # across-axis extent
    c1: float
    za: float          # floor at lo
    zb: float          # floor at hi
    loop: bool = False

    @property
    def length(self): return self.hi - self.lo

    def rect(self, pad=0):
        if self.axis == 'x':
            return (self.lo - pad, self.c0 - pad, self.hi + pad, self.c1 + pad)
        return (self.c0 - pad, self.lo - pad, self.c1 + pad, self.hi + pad)


def _overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _snap(v, g=64):
    return round(v / g) * g


class Plan:
    def __init__(self, seed=1, rooms=7, scale=1.0):
        self.rng = random.Random(seed)
        self.seed, self.n_rooms, self.scale = seed, rooms, scale
        self.rooms, self.corridors = [], []

    # ------------------------------------------------------------------ helpers
    def rects(self, skip_room=None, skip_corr=None):
        out = [(r.x0 - WALL, r.y0 - WALL, r.x1 + WALL, r.y1 + WALL) for r in self.rooms if r.id != skip_room]
        out += [c.rect(pad=WALL // 2) for c in self.corridors if c.id != skip_corr]
        return out

    def free(self, rect, ignore_rooms=(), ignore_corr=()):
        for r in self.rooms:
            if r.id in ignore_rooms:
                continue
            if _overlap(rect, (r.x0 - WALL, r.y0 - WALL, r.x1 + WALL, r.y1 + WALL)):
                return False
        for c in self.corridors:
            if c.id in ignore_corr:
                continue
            if _overlap(rect, c.rect(pad=WALL // 2)):
                return False
        return True

    def doors_free(self, room, side, a, b, z):
        """No other door on that wall within 128 uu, not under a balcony at floor height."""
        if side in room.balconies and abs(z - room.bal_z()) > 1:
            return False
        if side not in room.balconies and abs(z - room.z) > 1:
            return False
        for d in room.doors:
            if d.side == side and a < d.b + 192 and d.a - 192 < b:
                return False
        # keep clear of the corners (pilasters, balcony ends)
        _, s0, s1 = room.wall(side)
        return a >= s0 + 160 and b <= s1 - 160

    def entry_z(self, room, side):
        return room.bal_z() if side in room.balconies else room.z

    # ------------------------------------------------------------------ rooms
    def make_room(self, kind):
        s, r = self.scale, self.rng
        if kind == 'hub':
            w, d, h = r.choice([2304, 2560, 2816]), r.choice([1792, 2048, 2304]), r.choice([1024, 1152])
        elif kind == 'atrium':
            w, d, h = r.choice([1536, 1792, 2048]), r.choice([1536, 1792]), r.choice([896, 1024])
        elif kind == 'hall':
            w, d, h = r.choice([1280, 1536, 1792]), r.choice([1024, 1280, 1536]), r.choice([576, 640, 768])
        elif kind == 'pit':
            w, d, h = r.choice([1280, 1536]), r.choice([1280, 1536]), r.choice([640, 768])
        else:  # cross
            w, d, h = r.choice([768, 896, 1024]), r.choice([768, 896, 1024]), r.choice([576, 640])
        if r.random() < 0.5:
            w, d = d, w
        w, d = _snap(w * s, 128), _snap(d * s, 128)
        room = Room(len(self.rooms), kind, -w / 2, -d / 2, w / 2, d / 2, 0, h)
        room.style = r.randrange(3)
        if kind == 'hub':
            long_sides = ('n', 's') if w >= d else ('e', 'w')
            room.balconies = {sd: BAL_D for sd in long_sides}
            room.feature = 'column'
        elif kind == 'atrium':
            sides = list(_sides())
            r.shuffle(sides)
            room.balconies = {sides[0]: BAL_D}
            if r.random() < 0.5:
                opp = {'n': 's', 's': 'n', 'e': 'w', 'w': 'e'}[sides[0]]
                room.balconies[opp] = BAL_D
            room.feature = 'dais'
        elif kind == 'hall':
            room.feature = 'platform' if min(w, d) >= 1280 and r.random() < 0.6 else 'pillars'
        elif kind == 'pit':
            room.feature = 'pit'
        return room

    def place(self, room, x, y):
        w, d = room.w, room.d
        room.x0, room.y0, room.x1, room.y1 = x - w / 2, y - d / 2, x + w / 2, y + d / 2

    # ------------------------------------------------------------------ corridors
    def try_corridor(self, A, B, loop=False):
        """Straight corridor between facing walls of rooms A and B, or None."""
        r = self.rng
        cands = []
        for side_a, side_b, axis in (('e', 'w', 'x'), ('w', 'e', 'x'), ('n', 's', 'y'), ('s', 'n', 'y')):
            pa, a0, a1 = A.wall(side_a)
            pb, b0, b1 = B.wall(side_b)
            gap = (pb - pa) if side_a in ('e', 'n') else (pa - pb)
            if gap < WALL or gap > 1536:
                continue
            o0, o1 = max(a0, b0) + 192, min(a1, b1) - 192
            if o1 - o0 < CORR_W:
                continue
            for _ in range(6):
                c0 = _snap(r.uniform(o0, o1 - CORR_W), 32)
                c1 = c0 + CORR_W
                za, zb = self.entry_z(A, side_a), self.entry_z(B, side_b)
                rise = abs(za - zb)
                if rise > 1 and gap - 2 * LANDING < rise / SLOPE:
                    continue
                # the corridor's opening (lower floor .. higher floor + headroom) must stay below both ceilings,
                # with room for the moulding above it
                if max(za, zb) + DOOR_H > min(A.z + A.h, B.z + B.h) - 96:
                    continue
                if not (self.doors_free(A, side_a, c0, c1, za) and self.doors_free(B, side_b, c0, c1, zb)):
                    continue
                lo, hi = (pa, pb) if side_a in ('e', 'n') else (pb, pa)
                zlo, zhi = (za, zb) if side_a in ('e', 'n') else (zb, za)
                cor = Corridor(len(self.corridors), A.id, B.id, axis, lo, hi, c0, c1, zlo, zhi, loop)
                rect = cor.rect(pad=0)
                if not self.free(rect, ignore_rooms=(A.id, B.id)):
                    continue
                cands.append((cor, side_a, side_b, za, zb))
                break
        if not cands:
            return None
        cor, side_a, side_b, za, zb = r.choice(cands)
        self.corridors.append(cor)
        A.doors.append(Door(side_a, cor.c0, cor.c1, za, cor.id))
        B.doors.append(Door(side_b, cor.c0, cor.c1, zb, cor.id))
        return cor

    # ------------------------------------------------------------------ generation
    def generate(self, attempts=60):
        """Best of several tries: rooms on a compact grid around the hub, corridors between grid neighbours (a
        spanning tree first, then loops), floor heights that the corridors' ramps can bridge."""
        best = None
        seed0 = self.rng.random()
        for i in range(attempts):
            self.rng = random.Random(f'{self.seed}-{seed0}-{i}')
            self.rooms, self.corridors = [], []
            if not self._grid_try():
                continue
            loops = sum(c.loop for c in self.corridors)
            # dead ends make bad deathmatch: every room should have two ways out
            dead = sum(len(rm.doors) < 2 for rm in self.rooms)
            score = loops * 10 + len(self.rooms) * 3 - dead * 25 - (self._spread() / 4000)
            if best is None or score > best[0]:
                best = (score, self.rooms, self.corridors, self.rng)
        if best is None:
            raise RuntimeError('no layout found')
        _, self.rooms, self.corridors, self.rng = best
        return self

    def _spread(self):
        x0, y0, x1, y1 = self.bounds()
        return max(x1 - x0, y1 - y0)

    def _grid_try(self):
        r = self.rng
        n = self.n_rooms
        cols, rows = (3, 3) if n <= 9 else (4, 3)
        hub_cell = (1, 1)
        cells = [(c, w) for c in range(cols) for w in range(rows) if (c, w) != hub_cell]
        # keep the cells next to the hub first, so the plan stays compact and every room is near the action
        r.shuffle(cells)
        cells.sort(key=lambda cw: abs(cw[0] - hub_cell[0]) + abs(cw[1] - hub_cell[1]))
        cells = [hub_cell] + cells[:n - 1]
        kinds = ['atrium', 'pit', 'hall', 'hall', 'cross', 'pit', 'hall', 'atrium', 'cross', 'hall', 'pit']
        r.shuffle(kinds)
        rooms = {}
        for i, cell in enumerate(cells):
            room = self.make_room('hub' if i == 0 else kinds[(i - 1) % len(kinds)])
            room.id = i
            rooms[cell] = room
        colw = [max([rm.w for (c, _), rm in rooms.items() if c == k] or [0]) for k in range(cols)]
        rowd = [max([rm.d for (_, w), rm in rooms.items() if w == k] or [0]) for k in range(rows)]
        gx = [r.choice([640, 768, 896]) for _ in range(cols)]
        gy = [r.choice([640, 768, 896]) for _ in range(rows)]
        xs, x = [], 0.0
        for k in range(cols):
            xs.append(x + colw[k] / 2)
            x += colw[k] + gx[k]
        ys, y = [], 0.0
        for k in range(rows):
            ys.append(y + rowd[k] / 2)
            y += rowd[k] + gy[k]
        for (c, w), room in rooms.items():
            jx = (colw[c] - room.w) / 2
            jy = (rowd[w] - room.d) / 2
            self.place(room, _snap(xs[c] + r.uniform(-jx, jx) * 0.6, 64), _snap(ys[w] + r.uniform(-jy, jy) * 0.6, 64))
        # heights: the hub at a middle level, the others a random walk away from their neighbours
        order = sorted(rooms, key=lambda cw: abs(cw[0] - 1) + abs(cw[1] - 1))
        rooms[hub_cell].z = 128
        for cell in order[1:]:
            near = [rooms[(cell[0] + dx, cell[1] + dy)] for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
                    if (cell[0] + dx, cell[1] + dy) in rooms and rooms[(cell[0] + dx, cell[1] + dy)].z is not None
                    and (cell[0] + dx, cell[1] + dy) in order[:order.index(cell)]]
            base = near[0].z if near else 128
            rooms[cell].z = max(0, min(512, base + r.choice([-256, -128, 0, 128, 256])))
        self.rooms = sorted(rooms.values(), key=lambda rm: rm.id)
        # edges between grid neighbours: spanning tree (from the hub) first, then loops
        edges = []
        for (c, w) in rooms:
            for dx, dy in ((1, 0), (0, 1)):
                if (c + dx, w + dy) in rooms:
                    edges.append((rooms[(c, w)], rooms[(c + dx, w + dy)]))
        r.shuffle(edges)
        parent = {rm.id: rm.id for rm in self.rooms}

        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a
        rest = []
        for A, B in edges:
            if find(A.id) != find(B.id):
                if self.try_corridor(A, B):
                    parent[find(A.id)] = find(B.id)
                else:
                    return False
            else:
                rest.append((A, B))
        if len({find(rm.id) for rm in self.rooms}) != 1:
            return False
        want = max(2, (len(self.rooms) + 1) // 2)
        for A, B in rest:
            if sum(c.loop for c in self.corridors) >= want:
                break
            self.try_corridor(A, B, loop=True)
        return True

    def graph_dist(self):
        n = len(self.rooms)
        adj = {i: set() for i in range(n)}
        for c in self.corridors:
            adj[c.ra].add(c.rb)
            adj[c.rb].add(c.ra)
        dist = {}
        for s in range(n):
            seen, front, d = {s: 0}, [s], 0
            while front:
                d += 1
                nxt = []
                for u in front:
                    for v in adj[u]:
                        if v not in seen:
                            seen[v] = d
                            nxt.append(v)
                front = nxt
            for t, dd in seen.items():
                dist[(s, t)] = dd
        return dist

    def add_loops(self):
        want = max(2, len(self.rooms) // 2)
        dist = self.graph_dist()
        pairs = sorted(((dist.get((a.id, b.id), 99), a.id, b.id) for a in self.rooms for b in self.rooms
                        if a.id < b.id), reverse=True)
        added = 0
        for dd, ia, ib in pairs:
            if added >= want or dd < 2:
                break
            if self.try_corridor(self.rooms[ia], self.rooms[ib], loop=True):
                added += 1

    def fix_heights(self):
        """Shift everything so the lowest floor (pits included) is at 0."""
        pass

    def bounds(self):
        xs = [r.x0 for r in self.rooms] + [r.x1 for r in self.rooms]
        ys = [r.y0 for r in self.rooms] + [r.y1 for r in self.rooms]
        return min(xs), min(ys), max(xs), max(ys)


def preview(plan, path):
    from PIL import Image, ImageDraw
    x0, y0, x1, y1 = plan.bounds()
    pad = 200
    s = 900 / max(x1 - x0 + 2 * pad, y1 - y0 + 2 * pad)
    W, H = int((x1 - x0 + 2 * pad) * s), int((y1 - y0 + 2 * pad) * s)
    img = Image.new('RGB', (W, H), (25, 25, 28))
    d = ImageDraw.Draw(img)

    def P(x, y):
        return ((x - x0 + pad) * s, H - (y - y0 + pad) * s)

    def zc(z):
        t = min(1, z / 640)
        return (int(60 + 150 * t), int(90 + 60 * (1 - t)), int(160 - 100 * t))
    for c in plan.corridors:
        a, b, e, f = c.rect()
        col = (200, 120, 60) if c.loop else (170, 170, 170)
        d.rectangle([P(a, f), P(e, b)], fill=col)
        d.text(P((a + e) / 2, (b + f) / 2), f'{int(c.za)}>{int(c.zb)}', fill=(0, 0, 0))
    for r in plan.rooms:
        d.rectangle([P(r.x0, r.y1), P(r.x1, r.y0)], fill=zc(r.z), outline=(255, 255, 255))
        for side, dep in r.balconies.items():
            if side == 'n':
                bb = (r.x0, r.y1 - dep, r.x1, r.y1)
            elif side == 's':
                bb = (r.x0, r.y0, r.x1, r.y0 + dep)
            elif side == 'e':
                bb = (r.x1 - dep, r.y0, r.x1, r.y1)
            else:
                bb = (r.x0, r.y0, r.x0 + dep, r.y1)
            d.rectangle([P(bb[0], bb[3]), P(bb[2], bb[1])], outline=(255, 230, 90), width=2)
        d.text(P(r.x0 + 40, r.y1 - 40), f'{r.id} {r.kind} {r.feature}\nz{int(r.z)} h{int(r.h)}', fill=(255, 255, 255))
    img.save(path)


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('out')
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--rooms', type=int, default=7)
    a = ap.parse_args()
    p = Plan(a.seed, a.rooms).generate()
    preview(p, a.out)
    print(f'{len(p.rooms)} rooms, {len(p.corridors)} corridors ({sum(c.loop for c in p.corridors)} loops)')
