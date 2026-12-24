# Shared file of the UT AI toolkits: one copy serves several games. Change it in the toolkit core, then sync.
r"""Learn from the stock maps what a good-looking UT2003/UT2004 map is made of: for every map, the materials of its BSP
surfaces (by area, split into floor / wall / ceiling), the static meshes it places (count, scale, bounding box), its
lights (colour, brightness, radius) and its zone settings (ambient light, distance fog). The generator's themes are
picked from this catalog instead of guessed, so a theme uses materials and meshes that already belong together.

  python tools\mapgen\kit_survey.py output\mapgen\kit_survey.json [--prefix DM-] [--maps DM-Rankin,DM-Deck17]

Reads game files only.
"""
import argparse
import json
import math
import os
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # tools folder: toolkit.py
import toolkit  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'atlas'))
import ue2geo  # noqa: E402
import ue2pkg  # noqa: E402

ZONE_KEYS = ('AmbientBrightness', 'AmbientHue', 'AmbientSaturation', 'bDistanceFog', 'DistanceFogColor',
             'DistanceFogStart', 'DistanceFogEnd', 'TexUPanSpeed')
LIGHT_KEYS = ('LightBrightness', 'LightHue', 'LightSaturation', 'LightRadius', 'LightType', 'LightEffect',
              'LightCone', 'bDirectional')


def poly_area(pts):
    if len(pts) < 3:
        return 0.0
    a = pts[0]
    sx = sy = sz = 0.0
    for b, c in zip(pts[1:], pts[2:]):
        u = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
        v = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
        sx += u[1] * v[2] - u[2] * v[1]
        sy += u[2] * v[0] - u[0] * v[2]
        sz += u[0] * v[1] - u[1] * v[0]
    return 0.5 * math.sqrt(sx * sx + sy * sy + sz * sz)


def mesh_bounds(inst, path, cache):
    if path in cache:
        return cache[path]
    out = None
    try:
        parts = path.split('.')
        src = inst.package(parts[0])
        if src is not None:
            v, t = ue2geo.read_static_mesh(src, src.find_path('.'.join(parts[1:])))
            if v:
                lo = [min(p[i] for p in v) for i in range(3)]
                hi = [max(p[i] for p in v) for i in range(3)]
                out = dict(min=[round(x, 1) for x in lo], max=[round(x, 1) for x in hi], tris=len(t))
    except Exception:  # noqa: BLE001
        out = None
    cache[path] = out
    return out


READ = ('StaticMeshActor', 'Light', 'Spotlight', 'TriggerLight', 'ZoneInfo', 'LevelInfo', 'SkyZoneInfo', 'WaterZone',
        'AmbientSound', 'Emitter', 'xEmitter', 'Sunlight')
COUNTED = ('StaticMeshActor', 'Light', 'Spotlight', 'Emitter', 'xEmitter', 'Projector', 'TerrainInfo', 'FluidSurfaceInfo',
           'AmbientSound', 'BlockingVolume', 'PhysicsVolume', 'Mover')


def survey(path, inst, bcache):
    pkg = ue2pkg.Pkg(path)
    mats = {'floor': Counter(), 'wall': Counter(), 'ceiling': Counter()}
    PF = ue2geo
    for pts, n, flags, mat in ue2geo.read_model(pkg, ue2geo.level_model(pkg)):
        if flags & (PF.PF_INVISIBLE | PF.PF_FAKEBACKDROP | PF.PF_PORTAL) or not mat:
            continue
        kind = 'floor' if n[2] >= 0.7 else 'ceiling' if n[2] <= -0.7 else 'wall'
        mats[kind][pkg.path_of(mat)] += poly_area(pts)
    meshes = defaultdict(lambda: dict(n=0, scale=[]))
    lights, zones, sounds, classes = [], [], Counter(), Counter()
    for e in pkg.exports:
        cls = pkg.class_name(e)
        if e['size'] <= 0 or cls not in READ and cls not in COUNTED:
            continue
        try:
            props, _ = pkg.props(e)
        except Exception:  # noqa: BLE001
            classes[cls] += 1
            continue
        if props.get('bDeleteMe'):
            continue   # deleted by the mapper but still in the file (485 lamps in UT2003's DM-DE-Grendelkeep)
        classes[cls] += 1
        if cls == 'StaticMeshActor':
            ref = props.get('StaticMesh')
            if ref:
                p = pkg.path_of(ref)
                m = meshes[p]
                m['n'] += 1
                s3 = props.get('DrawScale3D') or [1, 1, 1]
                m['scale'].append(round(props.get('DrawScale', 1.0) * max(s3), 2))
        elif cls in ('Light', 'Spotlight', 'TriggerLight', 'Sunlight'):
            d = {k: props[k] for k in LIGHT_KEYS if k in props and not isinstance(props[k], tuple)}
            d['cls'] = cls
            d['z'] = round((props.get('Location') or [0, 0, 0])[2])
            lights.append(d)
        elif cls in ('ZoneInfo', 'LevelInfo', 'SkyZoneInfo', 'WaterZone'):
            d = {k: props[k] for k in ZONE_KEYS if k in props and not isinstance(props[k], tuple)}
            if d:
                d['cls'] = cls
                zones.append(d)
        elif cls == 'AmbientSound':
            ref = props.get('AmbientSound')
            if ref:
                sounds[pkg.path_of(ref)] += 1
    out = dict(map=os.path.splitext(os.path.basename(path))[0],
               materials={k: [[m, round(a)] for m, a in c.most_common(12)] for k, c in mats.items()},
               meshes=[], lights=dict(n=len(lights)), zones=zones, sounds=sounds.most_common(10),
               classes={k: v for k, v in classes.items() if k in COUNTED})
    for p, m in sorted(meshes.items(), key=lambda kv: -kv[1]['n'])[:60]:
        sc = sorted(m['scale'])
        out['meshes'].append(dict(path=p, n=m['n'], scale=sc[len(sc) // 2], bounds=mesh_bounds(inst, p, bcache)))
    if lights:
        hs = [l for l in lights if 'LightHue' in l or 'LightSaturation' in l]
        out['lights'] = dict(
            n=len(lights),
            bright=sorted(l.get('LightBrightness', 64) for l in lights)[len(lights) // 2],
            radius=sorted(l.get('LightRadius', 64) for l in lights)[len(lights) // 2],
            hues=Counter((l.get('LightHue', 0) // 16) * 16 for l in hs if l.get('LightSaturation', 255) < 200)
            .most_common(4),
            saturation=sorted(l.get('LightSaturation', 255) for l in lights)[len(lights) // 2],
            types=dict(Counter(l['cls'] for l in lights)),
            effects=dict(Counter(str(l.get('LightType', '')) + '/' + str(l.get('LightEffect', '')) for l in lights)
                         .most_common(4)))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('out')
    ap.add_argument('--prefix', default='')
    ap.add_argument('--maps', default='')
    a = ap.parse_args(argv)
    root = os.path.dirname(os.path.dirname(HERE))
    with open(os.path.join(root, 'config.json')) as f:
        inst = ue2pkg.Install(toolkit.root(json.load(f)))
    if a.maps:
        paths = [inst.find_map(m) for m in a.maps.split(',')]
    else:
        paths = [p for p in inst.maps(a.prefix) if 'aifoundry' not in p.lower()]
    res, bcache = [], {}
    for p in paths:
        try:
            res.append(survey(p, inst, bcache))
            print(f"{os.path.basename(p)}: {len(res[-1]['meshes'])} meshes, {res[-1]['lights']['n']} lights")
        except Exception as ex:  # noqa: BLE001
            print(f'{os.path.basename(p)}: FAILED {ex}')
    with open(a.out, 'w') as f:
        json.dump(res, f, indent=1)


if __name__ == '__main__':
    main()
