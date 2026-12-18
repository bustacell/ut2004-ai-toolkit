# Shared file of the UT AI toolkits: one copy serves several games. Change it in the toolkit core, then sync.
"""Photo to map: rebuild the scene of one photo so that an in-game screenshot from the same spot matches it.

The scene is written in metres in a "room frame": origin on the floor below the camera, +X and +Y along the room's
two horizontal axes (the two vanishing points of a two-point perspective photo), +Z up. A Camera (pinhole, level,
yawed against the room frame, lens shift allowed) maps between photo pixels and room metres, so footprints can be
read off the photo: floor(u, v) gives the room point of a floor pixel, height(...) the height of a pixel above a
known floor point.

A scene file is a Python module with CAMERA (dict for Camera) and build(s) (adds parts to a Scene). Then:
  python photo_scene.py <scene.py> overlay <photo.png> <out.png>      wireframe of the scene drawn on the photo
  python photo_scene.py <scene.py> t3d <out.t3d> [--scale 100]         the map (brushes, meshes, lights, hero camera)
  python photo_scene.py <scene.py> compare <photo.png> <shot.png> <out.png>   shot cropped to the photo frame,
                                                                       side by side and as a 50 % blend
The hero camera is a ForgeCam Note with the photo's horizontal field of view; shoot it at the size `shot_size`
prints, so the horizon lands where the photo has it (the crop then reproduces the lens shift).
"""
import importlib.util
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # tools folder: toolkit.py
import toolkit  # noqa: E402
sys.path.insert(0, HERE)
from t3d import Map, Tex  # noqa: E402


class Camera:
    """Level pinhole camera. f, cx in pixels; horizon = image row of the horizon (lens shift); h = eye height in
    metres; yaw = degrees from room +X toward +Y (Unreal: +Y is to the right of +X seen from above)."""

    def __init__(self, f, cx, horizon, h, yaw, size):
        self.f, self.cx, self.hz, self.h, self.size = f, cx, horizon, h, size
        self.yaw = math.radians(yaw)
        self.fw = (math.cos(self.yaw), math.sin(self.yaw))
        self.rt = (-math.sin(self.yaw), math.cos(self.yaw))

    def project(self, p):
        x, y, z = p
        F = x * self.fw[0] + y * self.fw[1]
        R = x * self.rt[0] + y * self.rt[1]
        if F < 0.05:
            return None
        return (self.cx + self.f * R / F, self.hz - self.f * (z - self.h) / F)

    def ray(self, u, v):
        """Room-frame direction of pixel (u, v) (forward component 1)."""
        r, d = (u - self.cx) / self.f, (v - self.hz) / self.f
        return (self.fw[0] + r * self.rt[0], self.fw[1] + r * self.rt[1], -d)

    def floor(self, u, v, z=0.0):
        """Room point of pixel (u, v) on the horizontal plane at height z (floor by default)."""
        dx, dy, dz = self.ray(u, v)
        t = (z - self.h) / dz
        return (dx * t, dy * t)

    def height(self, u, v, x, y):
        """Height of the point seen at pixel row v straight above room point (x, y) (u is ignored)."""
        F = x * self.fw[0] + y * self.fw[1]
        return self.h - (v - self.hz) * F / self.f

    def on_plane_x(self, u, v, x):
        """Room point seen at (u, v) on the vertical plane X = x (a wall facing the room's X axis)."""
        dx, dy, dz = self.ray(u, v)
        t = x / dx
        return (x, dy * t, self.h + dz * t)

    def on_plane_y(self, u, v, y):
        dx, dy, dz = self.ray(u, v)
        t = y / dy
        return (dx * t, y, self.h + dz * t)

    def hfov(self):
        return math.degrees(2 * math.atan(self.size[0] / 2 / self.f))

    def shot_size(self):
        """Render size (width, height) whose centre row is the horizon and which covers the whole photo."""
        half = max(self.hz, self.size[1] - self.hz)
        return self.size[0], int(round(2 * half))


class Scene:
    """Parts in room metres. Every part keeps its 3D outline for the overlay."""

    def __init__(self, cam):
        self.cam = cam
        self.parts = []       # (kind, data)
        self.lights = []
        self.actors = []

    def box(self, a, b, tex, op='CSG_Add', label='', color=(255, 255, 0), **props):
        self.parts.append(('box', dict(a=a, b=b, tex=tex, op=op, label=label, color=color, props=props)))

    def prism(self, verts, z0, z1, tex, op='CSG_Add', label='', color=(255, 255, 0)):
        """Convex vertical prism over a floor polygon (list of (x, y), any winding)."""
        self.parts.append(('prism', dict(verts=verts, z0=z0, z1=z1, tex=tex, op=op, label=label, color=color)))

    def hull(self, faces, tex, op='CSG_Add', label='', color=(255, 255, 0)):
        """Any convex solid: faces = list of 3D vertex lists (metres); winding is fixed by Map.convex."""
        self.parts.append(('hull', dict(faces=faces, tex=tex, op=op, label=label, color=color)))

    def bar(self, p0, p1, w, h, tex, **kw):
        """Straight bar of cross-section w (horizontal) x h (vertical) from p0 to p1 (3D, may slope): stringers,
        handrails, pipes."""
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        L = math.hypot(dx, dy) or 1.0
        sx, sy = -dy / L * w / 2, dx / L * w / 2
        c = lambda p, a, b: (p[0] + a * sx, p[1] + a * sy, p[2] + b * h / 2)
        A = [c(p0, -1, -1), c(p0, 1, -1), c(p0, 1, 1), c(p0, -1, 1)]
        B = [c(p1, -1, -1), c(p1, 1, -1), c(p1, 1, 1), c(p1, -1, 1)]
        faces = [A, B[::-1]] + [[A[i], A[(i + 1) % 4], B[(i + 1) % 4], B[i]] for i in range(4)]
        self.hull(faces, tex, **kw)

    def cyl(self, c, axis, r, length, tex, sides=10, **kw):
        """Round prism (sides-gon) with centre c, axis 'x', 'y' or 'z' (washer doors, buckets, pipes)."""
        rings = []
        for t in (-length / 2, length / 2):
            ring = []
            for i in range(sides):
                a = 2 * math.pi * i / sides
                u, v = r * math.cos(a), r * math.sin(a)
                ring.append({'x': (c[0] + t, c[1] + u, c[2] + v), 'y': (c[0] + u, c[1] + t, c[2] + v),
                             'z': (c[0] + u, c[1] + v, c[2] + t)}[axis])
            rings.append(ring)
        A, B = rings
        faces = [A, B[::-1]] + [[A[i], A[(i + 1) % sides], B[(i + 1) % sides], B[i]] for i in range(sides)]
        self.hull(faces, tex, **kw)

    def mesh(self, path, at, yaw=0.0, scale=(1, 1, 1), size=None, label='', color=(0, 255, 0), skins=None,
             collide=True):
        """Static mesh with its origin at `at` (metres). size = (sx, sy, sz) metres of its bounds, for the overlay."""
        self.parts.append(('mesh', dict(path=path, at=at, yaw=yaw, scale=scale, size=size, label=label,
                                        color=color, skins=skins, collide=collide)))

    def light(self, at, bright=128, hue=0, sat=255, radius=32, **extra):
        self.lights.append(dict(at=at, bright=bright, hue=hue, sat=sat, radius=radius, extra=extra))

    def actor(self, cls, at, rot=None, **props):
        self.actors.append((cls, at, rot, props))

    # ------------------------------------------------------------------ outlines (metres)
    @staticmethod
    def _box_edges(a, b):
        x0, y0, z0 = (min(a[i], b[i]) for i in range(3))
        x1, y1, z1 = (max(a[i], b[i]) for i in range(3))
        P = [(x, y, z) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
        E = [(0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3), (4, 6), (5, 7), (0, 4), (1, 5), (2, 6), (3, 7)]
        return [(P[i], P[j]) for i, j in E]

    def edges(self):
        out = []
        for kind, d in self.parts:
            if kind == 'box':
                out.append((d, self._box_edges(d['a'], d['b'])))
            elif kind == 'prism':
                vs, n, e = d['verts'], len(d['verts']), []
                for i in range(n):
                    (xa, ya), (xb, yb) = vs[i], vs[(i + 1) % n]
                    e += [((xa, ya, d['z0']), (xb, yb, d['z0'])), ((xa, ya, d['z1']), (xb, yb, d['z1'])),
                          ((xa, ya, d['z0']), (xa, ya, d['z1']))]
                out.append((d, e))
            elif kind == 'hull':
                e = []
                for f in d['faces']:
                    e += [(f[i], f[(i + 1) % len(f)]) for i in range(len(f))]
                out.append((d, e))
            elif kind == 'mesh' and d['size']:
                sx, sy, sz = d['size']
                x, y, z = d['at']
                c, s = math.cos(math.radians(d['yaw'])), math.sin(math.radians(d['yaw']))
                corners = [(x + c * px - s * py, y + s * px + c * py) for px, py in
                           ((-sx / 2, -sy / 2), (sx / 2, -sy / 2), (sx / 2, sy / 2), (-sx / 2, sy / 2))]
                e = []
                for i in range(4):
                    (xa, ya), (xb, yb) = corners[i], corners[(i + 1) % 4]
                    e += [((xa, ya, z), (xb, yb, z)), ((xa, ya, z + sz), (xb, yb, z + sz)),
                          ((xa, ya, z), (xa, ya, z + sz))]
                out.append((d, e))
        return out


def _clip(cam, a, b):
    """Clip a 3D segment to the camera's front half space, then project."""
    F = lambda p: p[0] * cam.fw[0] + p[1] * cam.fw[1]
    fa, fb, near = F(a), F(b), 0.1
    if fa < near and fb < near:
        return None
    if fa < near or fb < near:
        t = (near - fa) / (fb - fa)
        m = tuple(a[i] + (b[i] - a[i]) * t for i in range(3))
        a, b = (m, b) if fa < near else (a, m)
    return cam.project(a), cam.project(b)


def overlay(scene, photo, out):
    from PIL import Image, ImageDraw
    im = Image.open(photo).convert('RGB')
    im = Image.blend(im, Image.new('RGB', im.size, (0, 0, 0)), 0.35)
    d = ImageDraw.Draw(im)
    for part, edges in scene.edges():
        for a, b in edges:
            s = _clip(scene.cam, a, b)
            if s:
                d.line([s[0], s[1]], fill=part['color'], width=2)
        if part.get('label'):
            pts = [p for e in edges for p in e]
            c = tuple(sum(p[i] for p in pts) / len(pts) for i in range(3))
            q = scene.cam.project(c)
            if q:
                d.text(q, part['label'], fill=(255, 255, 255))
    for L in scene.lights:
        q = scene.cam.project(L['at'])
        if q:
            d.ellipse([q[0] - 5, q[1] - 5, q[0] + 5, q[1] + 5], outline=(255, 128, 0), width=2)
    im.save(out)


def to_t3d(scene, out, S=100.0, title='Photo Map', author=f'{toolkit.NAME} AI Toolkit photo-to-map', description=''):
    """Room metres -> Unreal units (S per metre). Subtractive parts first (CSG order), then additive ones."""
    m = Map(title, author, (2, 6), description=description)
    W = lambda p: (p[0] * S, p[1] * S, p[2] * S)
    order = sorted(scene.parts, key=lambda kd: 0 if kd[1].get('op') == 'CSG_Subtract' else 1)
    for kind, d in order:
        if kind == 'box':
            m.box(d['op'], W(d['a']), W(d['b']), d['tex'], d['props'] or None)
        elif kind == 'prism':
            vs = d['verts']
            top = [(x * S, y * S, d['z1'] * S) for x, y in vs]
            bot = [(x * S, y * S, d['z0'] * S) for x, y in vs][::-1]
            faces = [(top, d['tex'] if not isinstance(d['tex'], dict) else d['tex'].get('top', d['tex']['all'])),
                     (bot, d['tex'] if not isinstance(d['tex'], dict) else d['tex'].get('bottom', d['tex']['all']))]
            n = len(vs)
            side = d['tex'] if not isinstance(d['tex'], dict) else d['tex'].get('sides', d['tex']['all'])
            for i in range(n):
                (xa, ya), (xb, yb) = vs[i], vs[(i + 1) % n]
                faces.append(([(xa * S, ya * S, d['z0'] * S), (xb * S, yb * S, d['z0'] * S),
                               (xb * S, yb * S, d['z1'] * S), (xa * S, ya * S, d['z1'] * S)], side))
            m.convex(d['op'], faces)
        elif kind == 'hull':
            m.convex(d['op'], [([W(v) for v in f], d['tex']) for f in d['faces']])
        elif kind == 'mesh':
            props = {'StaticMesh': f"StaticMesh'{d['path']}'"}
            sc = d['scale']
            if tuple(sc) != (1, 1, 1):
                props['DrawScale3D'] = f'(X={sc[0]:.4f},Y={sc[1]:.4f},Z={sc[2]:.4f})'
            for i, sk in enumerate(d['skins'] or []):
                props[f'Skins({i})'] = sk
            if not d['collide']:
                props.update(bCollideActors='False', bBlockActors='False', bBlockPlayers='False', bBlockKarma='False')
            m.actor('StaticMeshActor', W(d['at']), (0, int(d['yaw'] / 360 * 65536) % 65536, 0), **props)
    for L in scene.lights:
        m.light(W(L['at']), bright=L['bright'], hue=L['hue'], sat=L['sat'], radius=L['radius'], **L['extra'])
    for cls, at, rot, props in scene.actors:
        m.actor(cls, W(at), rot, **props)
    cam = scene.cam
    yaw = int(math.degrees(cam.yaw) / 360 * 65536) % 65536
    # The game's FOV is the horizontal angle of a 4:3 frame; wider windows see more at the sides (Hor+). So the
    # FOV to set is the one whose 4:3 frame has the vertical angle we want at the shot's aspect.
    w, h = cam.shot_size()
    fov = math.degrees(2 * math.atan(math.tan(math.radians(cam.hfov() / 2)) * (4 / 3) / (w / h)))
    m.actor('Note', (0, 0, cam.h * S), (0, yaw, 0), Tag='ForgeCam', Text=f'"hero fov={fov:.2f} clean"')
    m.write(out)
    return m


def compare(cam, photo, shot, out):
    """Crop the shot (rendered at shot_size, any scale) to the photo frame; save side by side + 50 % blend."""
    from PIL import Image
    P = Image.open(photo).convert('RGB')
    s = Image.open(shot).convert('RGB')
    W, H = cam.shot_size()
    s = s.resize((W, H), Image.LANCZOS)
    top = int(round(H / 2 - cam.hz))
    s = s.crop((0, top, P.size[0], top + P.size[1]))
    s.save(os.path.splitext(out)[0] + '_crop.png')
    w, h = P.size
    canvas = Image.new('RGB', (w * 2, h * 2))
    canvas.paste(P, (0, 0))
    canvas.paste(s, (w, 0))
    canvas.paste(Image.blend(P, s, 0.5), (0, h))
    # difference of the edges: where outlines line up
    from PIL import ImageChops, ImageFilter
    e1 = P.convert('L').filter(ImageFilter.FIND_EDGES)
    e2 = s.convert('L').filter(ImageFilter.FIND_EDGES)
    canvas.paste(Image.merge('RGB', (e1, e2, Image.new('L', P.size, 0))).point(lambda x: min(255, x * 3)), (w, h))
    canvas.save(out)


def _pattern(spec, rnd):
    """One paint texture. spec: (r, g, b) flat colour with a little noise, or (kind, ...):
    ('stripes', a, b) diagonal hazard stripes; ('holes', base, hole, pitch) perforated sheet / rubber mat;
    ('grid', base, line, pitch, width) grates, frames; ('drawers', body, gap, handle, rows) tool chest front."""
    from PIL import Image, ImageDraw
    kind = spec[0] if isinstance(spec[0], str) else 'flat'
    size = 64 if kind == 'flat' else 128
    im = Image.new('RGB', (size, size), spec if kind == 'flat' else spec[1])
    d = ImageDraw.Draw(im)
    if kind == 'stripes':
        for k in range(-size, size * 2, 64):
            d.polygon([(k, 0), (k + 32, 0), (k + 32 - size, size), (k - size, size)], fill=spec[2])
    elif kind == 'holes':
        pitch = spec[3]
        r = pitch * 0.3
        for y in range(pitch // 2, size, pitch):
            for x in range(pitch // 2, size, pitch):
                d.ellipse([x - r, y - r * 0.7, x + r, y + r * 0.7], fill=spec[2])
    elif kind == 'grid':
        pitch, w = spec[3], spec[4]
        for k in range(0, size, pitch):
            d.rectangle([k, 0, k + w - 1, size], fill=spec[2])
            d.rectangle([0, k, size, k + w - 1], fill=spec[2])
    elif kind == 'drawers':
        rows = spec[4]
        for i in range(rows):
            y = int(i * size / rows)
            d.rectangle([0, y, size, y + 2], fill=spec[2])
            d.rectangle([size * 0.15, y + 6, size * 0.85, y + 9], fill=spec[3])
    px = im.load()
    for y in range(size):
        for x in range(size):
            n = rnd.randint(-5, 5)
            px[x, y] = tuple(max(0, min(255, v + n)) for v in px[x, y])
    return im


def paint_package(mod, outdir, ut_root):
    """Stock textures have no clean paint colours (yellow floor lines, olive trunks...). A scene may list PAINTS =
    {name: (r, g, b)} or {name: ('stripes', (r, g, b), (r, g, b))}: small textures drawn from code (flat colour with
    a little noise, or diagonal hazard stripes), imported into package PAINT_PACKAGE (group Paint) and saved to
    Textures\\<package>.utx. Writes the TGA files and the UnrealEd command file for Build-Map.ps1 -Pre; returns its
    path. Use them as '<package>.Paint.<name>'. The .utx must ship with the map."""
    import random
    from PIL import Image
    pkg = mod.PAINT_PACKAGE
    os.makedirs(outdir, exist_ok=True)
    rnd = random.Random(7)
    cmds = []
    for name, spec in mod.PAINTS.items():
        im = _pattern(spec, rnd)
        f = os.path.join(outdir, f'{name}.tga')
        im.save(f)
        cmds.append(f'TEXTURE IMPORT FILE={f} NAME={name} GROUP=Paint PACKAGE={pkg} MIPS=1')
    cmds.append(f'OBJ SAVEPACKAGE PACKAGE={pkg} FILE={os.path.join(ut_root, "Textures", pkg + ".utx")}')
    pre = os.path.join(outdir, f'{pkg}.pre.txt')
    with open(pre, 'w') as fh:
        fh.write('\n'.join(cmds) + '\n')
    return pre


def load(path):
    spec = importlib.util.spec_from_file_location('scene_mod', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    cam = Camera(**mod.CAMERA)
    sc = Scene(cam)
    mod.build(sc)
    return mod, sc


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        print(__doc__)
        sys.exit(1)
    mod, sc = load(a[0])
    if a[1] == 'overlay':
        overlay(sc, a[2], a[3])
    elif a[1] == 't3d':
        S = float(a[a.index('--scale') + 1]) if '--scale' in a else getattr(mod, 'SCALE', 100.0)
        to_t3d(sc, a[2], S, title=getattr(mod, 'TITLE', 'Photo Map'), description=getattr(mod, 'DESCRIPTION', ''))
        print('wrote', a[2], 'hfov %.2f' % sc.cam.hfov(), 'shot size', sc.cam.shot_size())
        if getattr(mod, 'PAINTS', None):
            import json
            with open(os.path.join(os.path.dirname(HERE), '..', 'config.json')) as fh:
                root = toolkit.root(json.load(fh))
            pre = paint_package(mod, os.path.join(os.path.dirname(os.path.abspath(a[2])), 'paint'), root)
            print('paint textures: Build-Map.ps1 -Pre', pre)
    elif a[1] == 'compare':
        compare(sc.cam, a[2], a[3], a[4])
    elif a[1] == 'info':
        print('hfov %.2f' % sc.cam.hfov(), 'shot size', sc.cam.shot_size())


if __name__ == '__main__':
    main()
