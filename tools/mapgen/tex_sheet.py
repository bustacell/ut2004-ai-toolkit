# Shared file of the UT AI toolkits: one copy serves several games. Change it in the toolkit core, then sync.
r"""Contact sheet of stock textures (DXT1/3/5, RGBA8, G16/L8 decoded; shaders shown through their Diffuse texture),
so a theme's materials can be chosen by how they look, and a photo can be matched to stock materials.

  python tools\mapgen\tex_sheet.py out.png HumanoidArchitecture.Floors.flr02HA ...
  python tools\mapgen\tex_sheet.py out.png --package HumanoidArchitecture [--group Walls] [--max 64]
  python tools\mapgen\tex_sheet.py out.json --colors --package HumanoidArchitecture   mean colour per texture

Reads game files only.
"""
import argparse
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # tools folder: toolkit.py
import toolkit  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'atlas'))
import ue2geo  # noqa: E402
import ue2pkg  # noqa: E402

CELL = 160
TEXF_P8, TEXF_DXT1, TEXF_RGB8, TEXF_RGBA8, TEXF_DXT3, TEXF_DXT5, TEXF_L8, TEXF_G16 = 0, 3, 4, 5, 7, 8, 9, 10


def install():
    root = os.path.dirname(os.path.dirname(HERE))
    with open(os.path.join(root, 'config.json')) as f:
        return ue2pkg.Install(toolkit.root(json.load(f)))


def _565(c):
    r = ((c >> 11) & 31).astype(np.float32) * (255 / 31)
    g = ((c >> 5) & 63).astype(np.float32) * (255 / 63)
    b = (c & 31).astype(np.float32) * (255 / 31)
    return np.stack([r, g, b], -1)


def decode_dxt(data, w, h, fmt):
    bw, bh = max(1, (w + 3) // 4), max(1, (h + 3) // 4)
    bsize = 8 if fmt == TEXF_DXT1 else 16
    raw = np.frombuffer(data[:bw * bh * bsize], np.uint8).reshape(bw * bh, bsize)
    col = raw[:, bsize - 8:]
    c0 = col[:, 0].astype(np.uint16) | (col[:, 1].astype(np.uint16) << 8)
    c1 = col[:, 2].astype(np.uint16) | (col[:, 3].astype(np.uint16) << 8)
    idx = col[:, 4:8].copy().view('<u4')[:, 0]
    p0, p1 = _565(c0), _565(c1)
    four = (c0 > c1) | (fmt != TEXF_DXT1)
    p2 = np.where(four[:, None], (2 * p0 + p1) / 3, (p0 + p1) / 2)
    p3 = np.where(four[:, None], (p0 + 2 * p1) / 3, 0)
    pal = np.stack([p0, p1, p2, p3], 1)                             # (blocks, 4, 3)
    sel = (idx[:, None] >> (2 * np.arange(16, dtype=np.uint32))) & 3  # (blocks, 16)
    px = np.take_along_axis(pal, sel[:, :, None].astype(np.int64).repeat(3, 2), 1)
    img = px.reshape(bh, bw, 4, 4, 3).transpose(0, 2, 1, 3, 4).reshape(bh * 4, bw * 4, 3)
    return img[:h, :w].clip(0, 255).astype(np.uint8)


def texture_rgb(pkg, exp, inst=None, depth=0):
    """(numpy RGB image, note) of a Texture, or of a Shader/Combiner/FinalBlend through its first texture input."""
    cls = pkg.class_name(exp)
    props, _ = pkg.props(exp)
    if cls != 'Texture':
        if depth > 3:
            return None, cls
        for key in ('Diffuse', 'Material', 'Material1', 'SelfIllumination', 'Material2', 'FallbackMaterial'):
            ref = props.get(key)
            if not ref:
                continue
            if ref > 0:
                return texture_rgb(pkg, pkg.exports[ref - 1], inst, depth + 1)
            if inst is not None:
                path = pkg.path_of(ref).split('.')
                src = inst.package(path[0])
                if src is not None:
                    try:
                        return texture_rgb(src, src.find_path('.'.join(path[1:])), inst, depth + 1)
                    except KeyError:
                        pass
        return None, cls
    fmt = props.get('Format', 0)
    w, h, data = ue2geo.read_texture_mip0(pkg, exp)
    if not data or not w:
        return None, 'no data'
    if fmt in (TEXF_DXT1, TEXF_DXT3, TEXF_DXT5):
        return decode_dxt(data, w, h, fmt), f'{w}x{h}'
    if fmt == TEXF_RGBA8:
        a = np.frombuffer(data[:w * h * 4], np.uint8).reshape(h, w, 4)
        return a[:, :, [2, 1, 0]].copy(), f'{w}x{h}'
    if fmt in (TEXF_L8, TEXF_P8):
        a = np.frombuffer(data[:w * h], np.uint8).reshape(h, w)
        return np.stack([a] * 3, -1), f'{w}x{h} {"P8 (grey)" if fmt == TEXF_P8 else "L8"}'
    return None, f'format {fmt}'


def load(inst, path):
    parts = path.split('.')
    src = inst.package(parts[0])
    return texture_rgb(src, src.find_path('.'.join(parts[1:])), inst)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('out')
    ap.add_argument('textures', nargs='*')
    ap.add_argument('--package')
    ap.add_argument('--group', default='')
    ap.add_argument('--max', type=int, default=64)
    ap.add_argument('--cols', type=int, default=8)
    ap.add_argument('--colors', action='store_true')
    ap.add_argument('--all', action='store_true', help='with --colors: every Texture of every package')
    a = ap.parse_args(argv)
    inst = install()
    paths = list(a.textures)
    if a.package:
        pkg = inst.package(a.package)
        for e in pkg.exports:
            if pkg.class_name(e) in ('Texture', 'Shader', 'Combiner', 'FinalBlend'):
                p = pkg.path_of(e['i'])
                if not a.group or ('.' + a.group.lower() + '.') in ('.' + p.lower() + '.'):
                    paths.append(p)
    if a.all:
        # every plain Texture of the install: the colour catalogue photo matching picks materials from
        import glob
        for f in sorted(glob.glob(os.path.join(inst.root, 'Textures', '*.utx'))):
            try:
                pkg = inst.package(os.path.splitext(os.path.basename(f))[0])
            except Exception:  # noqa: BLE001
                continue
            paths += [pkg.path_of(e['i']) for e in pkg.exports if pkg.class_name(e) == 'Texture']
    else:
        paths = paths[:a.max]
    if a.colors:
        res = {}
        for p in paths:
            try:
                img, note = load(inst, p)
                if img is not None:
                    m = img.reshape(-1, 3).mean(0)
                    res[p] = dict(rgb=[int(x) for x in m], contrast=round(float(img.std()), 1), size=note)
            except Exception:  # noqa: BLE001
                pass
        with open(a.out, 'w') as f:
            json.dump(res, f, indent=1)
        print(f'{a.out}: {len(res)} textures')
        return
    cols = min(a.cols, max(1, len(paths)))
    rows = (len(paths) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * CELL, rows * (CELL + 28)), (20, 20, 22))
    d = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype('arial.ttf', 10)
    except OSError:
        font = ImageFont.load_default()
    for i, p in enumerate(paths):
        x, y = (i % cols) * CELL, (i // cols) * (CELL + 28)
        try:
            img, note = load(inst, p)
        except Exception as ex:  # noqa: BLE001
            img, note = None, f'error {ex}'[:30]
        if img is not None:
            sheet.paste(Image.fromarray(img).resize((CELL, CELL), Image.BILINEAR), (x, y))
        d.text((x + 3, y + CELL + 2), p.split('.', 1)[1][:34], fill=(230, 230, 230), font=font)
        d.text((x + 3, y + CELL + 14), str(note)[:34], fill=(160, 160, 160), font=font)
    sheet.save(a.out)
    print(f'{a.out}: {len(paths)} textures')


if __name__ == '__main__':
    main()
