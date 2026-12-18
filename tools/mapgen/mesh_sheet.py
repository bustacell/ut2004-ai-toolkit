# Shared file of the UT AI toolkits: one copy serves several games. Change it in the toolkit core, then sync.
r"""Contact sheet of stock static meshes: each mesh drawn shaded from a 3/4 view with its pivot (white dot), +X axis
(red), +Y (green), +Z (blue) and its bounding box in the caption, so a generator knows how a mesh stands and where
its pivot is before it places one.

  python tools\mapgen\mesh_sheet.py out.png HumanoidHardware.Beams.jgirder01HA AbaddonHardware.Lights.Alight01AB ...
  python tools\mapgen\mesh_sheet.py out.png --package HumanoidHardware [--group Beams] [--max 48]

Reads game files only.
"""
import argparse
import json
import math
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # tools folder: toolkit.py
import toolkit  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'atlas'))
import ue2geo  # noqa: E402
import ue2pkg  # noqa: E402

CELL = 256
YAW, PITCH = math.radians(-35), math.radians(28)


def install():
    root = os.path.dirname(os.path.dirname(HERE))
    with open(os.path.join(root, 'config.json')) as f:
        return ue2pkg.Install(toolkit.root(json.load(f)))


def load(inst, path):
    parts = path.split('.')
    src = inst.package(parts[0])
    return ue2geo.read_static_mesh(src, src.find_path('.'.join(parts[1:])))


def view(p):
    # rotate around Z by YAW, then tilt by PITCH; screen x = rotated y-ish, screen y = up
    x, y, z = p
    cx, sx = math.cos(YAW), math.sin(YAW)
    x1, y1 = x * cx - y * sx, x * sx + y * cx
    cp, sp = math.cos(PITCH), math.sin(PITCH)
    depth = x1 * cp + z * sp
    up = -x1 * sp + z * cp
    return (y1, up, depth)


def render(verts, tris, size=CELL, pad=18):
    img = Image.new('RGB', (size, size), (34, 36, 40))
    d = ImageDraw.Draw(img)
    pts = [view(v) for v in verts]
    axis_len = max(max(abs(c) for v in verts for c in v), 1.0) * 0.35
    allp = pts + [view((0, 0, 0))]
    xs, ys = [p[0] for p in allp], [p[1] for p in allp]
    span = max(max(xs) - min(xs), max(ys) - min(ys), 1e-3)
    s = (size - 2 * pad) / span
    ox = pad + ((size - 2 * pad) - (max(xs) - min(xs)) * s) / 2 - min(xs) * s
    oy = pad + ((size - 2 * pad) - (max(ys) - min(ys)) * s) / 2 + max(ys) * s

    def scr(p):
        return (ox + p[0] * s, oy - p[1] * s)
    light = (0.4, -0.5, 0.75)
    order = []
    for a, b, c in tris:
        n, area = ue2geo.tri_normal(verts[a], verts[c], verts[b])   # stored clockwise: (a, c, b) points outward
        if n is None:
            continue
        depth = (pts[a][2] + pts[b][2] + pts[c][2]) / 3
        order.append((depth, a, b, c, n))
    order.sort(key=lambda t: t[0])
    for _, a, b, c, n in order:
        k = 0.35 + 0.65 * max(0.0, n[0] * light[0] + n[1] * light[1] + n[2] * light[2])
        col = (int(150 * k + 40), int(150 * k + 40), int(160 * k + 45))
        d.polygon([scr(pts[a]), scr(pts[b]), scr(pts[c])], fill=col)
    o = scr(view((0, 0, 0)))
    for vec, col in (((axis_len, 0, 0), (230, 60, 60)), ((0, axis_len, 0), (60, 220, 60)), ((0, 0, axis_len), (80, 120, 255))):
        d.line([o, scr(view(vec))], fill=col, width=2)
    d.ellipse([o[0] - 3, o[1] - 3, o[0] + 3, o[1] + 3], fill=(255, 255, 255))
    return img


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('out')
    ap.add_argument('meshes', nargs='*')
    ap.add_argument('--package')
    ap.add_argument('--group', default='')
    ap.add_argument('--max', type=int, default=48)
    ap.add_argument('--cols', type=int, default=8)
    a = ap.parse_args(argv)
    inst = install()
    paths = list(a.meshes)
    if a.package:
        pkg = inst.package(a.package)
        for e in pkg.exports_of('StaticMesh'):
            p = pkg.path_of(e['i'])
            if not a.group or ('.' + a.group.lower() + '.') in ('.' + p.lower() + '.'):
                paths.append(p)
    paths = paths[:a.max]
    cols = min(a.cols, max(1, len(paths)))
    rows = (len(paths) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * CELL, rows * (CELL + 30)), (20, 20, 22))
    d = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype('arial.ttf', 11)
    except OSError:
        font = ImageFont.load_default()
    for i, p in enumerate(paths):
        x, y = (i % cols) * CELL, (i // cols) * (CELL + 30)
        try:
            v, t = load(inst, p)
            sheet.paste(render(v, t), (x, y))
            lo = [min(q[k] for q in v) for k in range(3)]
            hi = [max(q[k] for q in v) for k in range(3)]
            cap2 = 'x %d..%d y %d..%d z %d..%d' % (lo[0], hi[0], lo[1], hi[1], lo[2], hi[2])
        except Exception as ex:  # noqa: BLE001
            cap2 = f'error: {ex}'[:40]
        d.text((x + 4, y + CELL + 2), p.split('.', 1)[1][:40], fill=(230, 230, 230), font=font)
        d.text((x + 4, y + CELL + 15), cap2, fill=(170, 170, 170), font=font)
    sheet.save(a.out)
    print(f'{a.out}: {len(paths)} meshes')


if __name__ == '__main__':
    main()
