# Shared file of the UT AI toolkits: one copy serves several games. Change it in the toolkit core, then sync.
r"""Read everything a map atlas needs from a compiled UT2003 or UT2004 map (.ut2): walkable floors (level BSP, static meshes,
terrain), walls, items, spawns, flags, teleporters, jump pads, lifts, and the bots' path network. Writes one JSON
file in the same format as the UT99 toolkit's atlas, so the same drawing code and website can use it.

  python tools\atlas\atlas_read.py DM-Rankin out\DM-Rankin.atlas.json [--levels auto|z1,z2,...]

Floors: a visible surface or triangle whose normal points up by at least FLOOR_NZ (45 degrees). In these games most of a
map's shape is static meshes, so those are read too (only actors that block players: bCollideActors and
bBlockActors not switched off). Terrain (TerrainInfo) heightmaps are read as a grid of quads.
Things: actors sorted by class (CATS); weapon bases name their weapon in WeaponType.
Path network: every ReachSpec object (Start, End, Distance, reachFlags, bPruned) of the map.
"""
import argparse
import json
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # tools folder: toolkit.py
import toolkit  # noqa: E402
sys.path.insert(0, HERE)
import ue2geo  # noqa: E402
import ue2pkg  # noqa: E402
from levels import playable_floors, split_levels  # noqa: E402

FLOOR_NZ = 0.70

CATS = {
    'weapon': 'xWeaponBase WeaponLocker',
    'ammo': 'RocketAmmoPickup LinkAmmoPickup ShockAmmoPickup SniperAmmoPickup FlakAmmoPickup MinigunAmmoPickup '
            'ClassicSniperAmmoPickup BioAmmoPickup AssaultAmmoPickup ONSGrenadeAmmoPickup ONSAVRiLAmmoPickup '
            'ONSMineAmmoPickup RedeemerAmmoPickup',
    'health': 'MiniHealthPack HealthCharger SuperHealthCharger HealthPack SuperHealthPack',
    'armor': 'ShieldCharger SuperShieldCharger ShieldPack SuperShieldPack',
    'powerup': 'UDamageCharger UDamagePack',
    'adrenaline': 'AdrenalinePickup',
    'spawn': 'PlayerStart',
    'flag': 'xRedFlagBase xBlueFlagBase',
    'teleporter': 'Teleporter ONSTeleportPad',
    'jumppad': 'UTJumpPad JumpPad xJumpPad',
    # game modes
    'core': 'ONSPowerCoreRed ONSPowerCoreBlue ONSPowerCore',
    'node': 'ONSPowerNodeNeutral ONSPowerNode ONSPowerNodeRed ONSPowerNodeBlue',
    'bomb': 'xBombSpawn',
    'goal': 'xBombDelivery',
    'dompoint': 'xDomPointA xDomPointB',
    'objective': 'DestroyableObjective DestroyableObjective_SM HoldObjective ProximityObjective TriggeredObjective '
                 'ASOBJ_EnergyCore_Delivery ASOBJ_EnergyCore_Spawn',
    'vehicle': 'ONSRVFactory ONSPRVFactory ONSTankFactory ONSHoverCraftFactory ONSAttackCraftFactory '
               'ONSShockTankFactory ONSArtilleryFactory ONSMASFactory ONSDualAttackCraftFactory',
    'turret': 'ONSManualGunPawn ASVehicleFactory_SentinelCeiling ASVehicleFactory_SentinelFloor '
              'ASVehicleFactory_MinigunTurret ASVehicleFactory_Turret ASVehicleFactory_LinkTurret '
              'ASVehicleFactory_IonCannon',
}
VEHICLE_NAMES = {'onsrvfactory': 'SCORPION', 'onsprvfactory': 'HELLBENDER', 'onstankfactory': 'GOLIATH',
                 'onshovercraftfactory': 'MANTA', 'onsattackcraftfactory': 'RAPTOR', 'onsshocktankfactory': 'PALADIN',
                 'onsartilleryfactory': 'SPMA', 'onsmasfactory': 'LEVIATHAN', 'onsdualattackcraftfactory': 'CICADA'}
CAT_OF = {c.lower(): k for k, v in CATS.items() for c in v.split()}
NAV_SKIP = {'reachspec'}


def category(cls):
    c = cls.lower()
    if c in CAT_OF:
        return CAT_OF[c]
    for kw, cat in (('ammopickup', 'ammo'), ('healthcharger', 'health'), ('shieldcharger', 'armor'),
                    ('jumppad', 'jumppad'), ('teleport', 'teleporter'), ('weaponbase', 'weapon'),
                    ('destroyableobjective', 'objective'), ('proximityobjective', 'objective'),
                    ('holdobjective', 'objective'), ('triggeredobjective', 'objective'),
                    ('asvehiclefactory', 'turret'), ('onspowernode', 'node'), ('onspowercore', 'core')):
        if kw in c:
            return cat
    return None


def is_nav(pkg, e, props):
    return 'nextNavigationPoint' in props or pkg.class_name(e) in ('PathNode', 'PlayerStart', 'JumpSpot')


class MeshCache:
    """StaticMesh geometry by reference, from the map itself or from StaticMeshes\\*.usx."""

    def __init__(self, inst, pkg):
        self.inst, self.pkg, self.cache, self.missing = inst, pkg, {}, set()

    def get(self, ref):
        if ref in self.cache:
            return self.cache[ref]
        out = None
        try:
            if ref > 0:
                out = ue2geo.read_static_mesh(self.pkg, self.pkg.exports[ref - 1])
            elif ref < 0:
                path = self.pkg.path_of(ref).split('.')
                src = self.inst.package(path[0]) if self.inst else None
                if src is None:
                    self.missing.add(path[0])
                else:
                    out = ue2geo.read_static_mesh(src, src.find_path('.'.join(path[1:])))
        except Exception as ex:  # noqa: BLE001  (one bad mesh must not stop a map)
            self.missing.add(f'{self.pkg.path_of(ref)} ({ex})')
        self.cache[ref] = out
        return out


def mesh_faces(mesh, props, floors, walls, min_area=64.0):
    verts, tris = mesh
    f = ue2geo.transform(props)
    s3 = props.get('DrawScale3D') or [1, 1, 1]
    mirrored = (s3[0] * s3[1] * s3[2]) < 0
    W = [f(v) for v in verts]
    for a, b, c in tris:
        pa, pb, pc = (W[a], W[c], W[b]) if not mirrored else (W[a], W[b], W[c])  # stored winding is clockwise
        n, area = ue2geo.tri_normal(pa, pb, pc)
        if n is None or area < 1.0:
            continue
        v = [list(pa), list(pb), list(pc)]
        if n[2] >= FLOOR_NZ:
            if area >= min_area:
                floors.append(dict(v=v, z=(pa[2] + pb[2] + pc[2]) / 3, slope=round(1.0 - n[2], 3), src='mesh'))
        elif abs(n[2]) < FLOOR_NZ and area >= min_area * 4:
            walls.append(dict(v=v))


def terrain_faces(inst, pkg, e, props, floors, step=1):
    """Quads of a TerrainInfo heightmap (G16 texture). Height = Location.Z + (h - 32768) * TerrainScale.Z / 256,
    grid cell = TerrainScale.X/Y, the map centred on Location."""
    ref = props.get('TerrainMap')
    if not ref:
        return 'no TerrainMap'
    tex_pkg, tex = (pkg, pkg.exports[ref - 1]) if ref > 0 else (None, None)
    if ref < 0:
        path = pkg.path_of(ref).split('.')
        tex_pkg = inst.package(path[0])
        tex = tex_pkg.find_path('.'.join(path[1:])) if tex_pkg else None
    if tex is None:
        return 'heightmap not found'
    w, h, data = ue2geo.read_texture_mip0(tex_pkg, tex)
    if data is None or len(data) < w * h * 2:
        return 'heightmap format not read'
    import struct
    H = struct.unpack_from('<%dH' % (w * h), data, 0)
    loc = props.get('Location') or [0, 0, 0]
    sc = props.get('TerrainScale') or [64.0, 64.0, 64.0]
    # quad visibility: hidden quads (holes cut with the terrain tool) are bits that are 0 in QuadVisibilityBitmap
    vis = ue2geo.read_terrain_visibility(pkg, e)
    x0, y0 = loc[0] - w / 2.0 * sc[0], loc[1] - h / 2.0 * sc[1]

    def P(i, j):
        return [x0 + i * sc[0], y0 + j * sc[1], loc[2] + (H[j * w + i] - 32768) * sc[2] / 256.0]
    n = 0
    for j in range(0, h - step, step):
        for i in range(0, w - step, step):
            if vis is not None:
                k = j * w + i
                if k // 32 < len(vis) and not (vis[k // 32] >> (k % 32)) & 1:
                    continue
            q = [P(i, j), P(i + step, j), P(i + step, j + step), P(i, j + step)]
            zs = [p[2] for p in q]
            span = max(zs) - min(zs)
            d = step * min(sc[0], sc[1])
            slope = span / max(d, 1.0)
            if slope > 1.0:  # steeper than 45 degrees: a cliff, not a floor
                continue
            # tq: which terrain quad this is, so standable() can follow walkable terrain (removed before the JSON)
            floors.append(dict(v=q, z=sum(zs) / 4, slope=round(1 - 1 / math.sqrt(1 + slope * slope), 3),
                               src='terrain', tq=(e['name'], i // step, j // step)))
            n += 1
    return n


HAZARD_WORDS = ('lava', 'magma')
MAX_MOVER_SPAN = 6000.0   # no door or lift is this wide


def mover_span(mv):
    xs = [p[0] for p in mv['poly']]
    ys = [p[1] for p in mv['poly']]
    return max(max(xs) - min(xs), max(ys) - min(ys)) if xs else 0.0


def is_hazard(pkg, mat):
    """True for a surface whose material is named after lava or magma: deadly, so never a floor."""
    if not mat:
        return False
    name = (pkg.path_of(mat) or '').lower()
    return any(w in name for w in HAZARD_WORDS)


def read_map(path, inst=None, cuts=None):
    pkg = ue2pkg.Pkg(path)
    floors, walls, notes = [], [], []
    PF = ue2geo
    for pts, n, flags, mat in ue2geo.read_model(pkg, ue2geo.level_model(pkg)):
        if flags & (PF.PF_INVISIBLE | PF.PF_FAKEBACKDROP | PF.PF_PORTAL | PF.PF_NOTSOLID):
            continue
        v = [list(map(float, p)) for p in pts]
        if n[2] >= FLOOR_NZ and is_hazard(pkg, mat):
            continue   # a lava lake is not a floor (CTF-Magma: 20000 uu sheets that swamp the plan)
        if n[2] >= FLOOR_NZ:
            floors.append(dict(v=v, z=sum(p[2] for p in v) / len(v), slope=round(1.0 - n[2], 3), src='bsp'))
        elif abs(n[2]) < FLOOR_NZ:
            walls.append(dict(v=v))

    meshes = MeshCache(inst, pkg)
    things, movers, navpts, info, setups, blockers = [], [], {}, {}, [], []
    stats = dict(adrenaline=0, staticMeshActors=0, terrainQuads=0)
    for e in pkg.exports:
        cls = pkg.class_name(e)
        if e['size'] <= 0 or cls.lower() in NAV_SKIP:
            continue
        if cls not in ('StaticMeshActor', 'TerrainInfo', 'LevelInfo', 'Mover', 'BlockingVolume', 'ONSPowerLinkOfficialSetup',
                       'ONSPowerLinkCustomSetup') and not category(cls) \
                and 'Nav' not in cls and 'Path' not in cls and 'Spot' not in cls and 'Lift' not in cls \
                and cls not in ('PlayerStart', 'InventorySpot', 'JumpSpot', 'AIMarker', 'Door'):
            continue
        try:
            props, _ = pkg.props(e)
        except Exception:  # noqa: BLE001
            continue
        if cls == 'BlockingVolume':
            b = wall_blocker(pkg, props)
            if b:
                blockers.append(b)
            continue
        if cls == 'ONSPowerLinkOfficialSetup' or cls == 'ONSPowerLinkCustomSetup':
            setups.append(dict(name=e['name'], links=[[s.get('BaseNode'), n]
                                                     for s in props.get('LinkSetups', [])
                                                     for n in ue2pkg.name_array(pkg, s.get('LinkedNodes'))]))
            continue
        if cls == 'LevelInfo':
            info = {k: props.get(k) for k in ('Title', 'Author', 'Description', 'IdealPlayerCountMin',
                                                'IdealPlayerCountMax', 'Song', 'DefaultGameType') if k in props}
            continue
        if cls == 'StaticMeshActor':
            if props.get('bCollideActors') is False or props.get('bBlockActors') is False or props.get('bHidden'):
                continue
            ref = props.get('StaticMesh')
            mesh = meshes.get(ref) if ref else None
            if mesh:
                mesh_faces(mesh, props, floors, walls)
                stats['staticMeshActors'] += 1
            continue
        if cls == 'TerrainInfo':
            try:
                r = terrain_faces(inst, pkg, e, props, floors)
            except Exception as ex:  # noqa: BLE001
                r = f'error {ex}'
            if isinstance(r, int):
                stats['terrainQuads'] += r
            else:
                notes.append(f'terrain {e["name"]}: {r}')
            continue
        loc = props.get('Location')
        if loc is None:
            continue
        yaw = (props.get('Rotation') or [0, 0, 0])[1]
        if cls == 'Mover':
            mv = mover_shape(meshes, props)
            if mv and mover_span(mv) > MAX_MOVER_SPAN:
                # rotating sky and cloud rings are movers too (CTF-Magma: 36000 uu wide, far above the map)
                notes.append(f'mover {e["name"]} left out: {round(mover_span(mv))} uu wide, scenery')
                mv = None
            if mv:
                mv['name'] = e['name']
                movers.append(mv)
            continue
        if is_nav(pkg, e, props):
            navpts[e['name']] = dict(cls=cls, loc=loc)
        cat = category(cls)
        if not cat:
            continue
        if cat == 'adrenaline':
            stats['adrenaline'] += 1
        label = cls
        if cls == 'xWeaponBase':
            label = props.get('@WeaponType') or 'Weapon'
        t = dict(kind=cat, cat=cat, cls=label, name=e['name'], loc=loc, yaw=yaw)
        if cls == 'WeaponLocker' and isinstance(props.get('Weapons'), list):
            t['locker'] = [w.get('@WeaponClass') for w in props['Weapons'] if w.get('@WeaponClass')]
        if cat == 'spawn':
            t['team'] = props.get('TeamNumber', 0)
        if cat == 'flag':
            t['team'] = 1 if 'blue' in cls.lower() else 0
        if cat == 'teleporter':
            t['url'] = props.get('URL', '')
            t['tag'] = props.get('Tag', '')
        if cat == 'jumppad':
            jv = props.get('JumpVelocity')
            t['kick'] = [float(x) for x in jv] if isinstance(jv, list) else [0.0, 0.0, 0.0]
        if cat == 'core':
            t['team'] = 1 if 'blue' in cls.lower() else 0
        if cat == 'goal':
            t['team'] = props.get('Team', 0)
        if cat == 'dompoint':
            t['label'] = 'A' if cls.lower().endswith('a') else 'B'
        if cat == 'vehicle':
            t['label'] = VEHICLE_NAMES.get(cls.lower(), cls.replace('ONS', '').replace('Factory', '').upper())
        if cat == 'turret':
            t['label'] = 'TURRET'
        if cat == 'objective':
            t['team'] = props.get('DefenderTeamIndex', 0)
            t['priority'] = props.get('DefensePriority', 0)
            t['order'] = props.get('ObjectivePriority', 0)
            t['label'] = props.get('Objective_Info_Attacker') or props.get('ObjectiveName') or cls
        things.append(t)
    link_teleporters(things)
    nodes = {t['name']: t['loc'] for t in things if t['cat'] in ('core', 'node')}
    for s in setups:
        s['links'] = [[a, b] for a, b in s['links'] if a in nodes and b in nodes]
    # the default link setup is the official one without a number suffix if there is one, else the first
    setups.sort(key=lambda s: (s['name'] != 'ONSPowerLinkOfficialSetup', s['name']))
    onslinks = []
    if setups:
        seen = set()
        for a, b in setups[0]['links']:
            k = tuple(sorted((a, b)))
            if k not in seen:
                seen.add(k)
                onslinks.append([nodes[a], nodes[b]])

    links, pruned = [], []
    for e in pkg.exports_of('ReachSpec'):
        try:
            p, _ = pkg.props(e)
        except Exception:  # noqa: BLE001
            continue
        s, t = p.get('@Start'), p.get('@End')
        if s in navpts and t in navpts:
            if p.get('bPruned'):
                pruned.append([s, t])
            else:
                links.append([s, t, p.get('reachFlags', 0), p.get('Distance', 0)])

    marks = [t['loc'] for t in things] + [p['loc'] for p in navpts.values()]
    movers, gone = parked_scenery(movers, marks)
    notes += [f'mover {n} left out: stays in place and nobody stands near it (scenery)' for n in gone]
    floors = cut_blockers(floors, blockers)
    floors = standable(floors, marks)
    floors = playable_floors(floors, marks, blockers=blockers)
    allv = [p for f in floors for p in f['v']]
    bounds = [min(p[i] for p in allv) for i in range(3)] + [max(p[i] for p in allv) for i in range(3)]
    levels = split_levels(floors, cuts)
    if meshes.missing:
        notes.append('static meshes not read: ' + ', '.join(sorted(meshes.missing)[:10]))
    return dict(map=os.path.splitext(os.path.basename(path))[0], game=toolkit.NAME, info=info, stats=stats,
                notes=notes, bounds=bounds, levels=levels, floors=floors, walls=walls, things=things,
                movers=movers, nav=dict(points=navpts, links=links, pruned=pruned),
                onslinks=onslinks, linkSetups=[dict(name=s['name'], links=s['links']) for s in setups])


def wall_blocker(pkg, props):
    """Footprint (shapely polygon), z0, z1 of a BlockingVolume that is an invisible wall for players: it blocks pawns
    (no class filter, or xPawn/Pawn among BlockedClasses) and is thin (narrowest side <= 96 uu) and at least 96 uu
    high. Thick volumes are left alone: maps lay them over stairs as smooth ramps, and those floors are walkable."""
    if props.get('bClassBlocker'):
        bc = props.get('BlockedClasses')
        if not (isinstance(bc, tuple) and bc[0] == 'array'):
            return None
        r = ue2pkg.Reader(pkg.data, bc[1])
        names = [pkg.path_of(r.idx()).lower() for _ in range(r.idx())]
        if not any(n.endswith('pawn') for n in names):
            return None
    ref = props.get('Brush')
    if not isinstance(ref, int) or ref <= 0:
        return None
    try:
        _, r = pkg.props(pkg.exports[ref - 1])
        box = struct.unpack_from('<6f', pkg.data, r.p)          # Model bounds come first after the properties
    except Exception:  # noqa: BLE001
        return None
    from shapely.geometry import MultiPoint
    f = ue2geo.transform(props)
    W = [f((x, y, z)) for x in (box[0], box[3]) for y in (box[1], box[4]) for z in (box[2], box[5])]
    foot = MultiPoint([(p[0], p[1]) for p in W]).convex_hull
    if foot.geom_type != 'Polygon':
        return None
    rect = foot.minimum_rotated_rectangle
    c = list(rect.exterior.coords)
    sides = sorted(math.dist(c[i], c[i + 1]) for i in range(2))
    z0, z1 = min(p[2] for p in W), max(p[2] for p in W)
    if sides[0] > 96 or z1 - z0 < 96:
        return None
    return foot, z0, z1


def cut_blockers(floors, blockers):
    """Cut wall-blocker footprints out of the floors they stand on (blocker bottom near the floor, covering standing
    height), so rooms closed off by invisible walls become separate islands; playable_floors then drops the ones
    without items or navigation points."""
    if not blockers:
        return floors
    from shapely.geometry import Polygon
    out = []
    for f in floors:
        hits = [b for b in blockers if b[1] <= f['z'] + 64 and b[2] >= f['z'] + 48]
        if not hits:
            out.append(f)
            continue
        pg = Polygon([(x, y) for x, y, _ in f['v']])
        cut = [b[0] for b in hits if pg.intersects(b[0])]
        if not cut or not pg.is_valid:
            out.append(f)
            continue
        rest = pg
        for c in cut:
            rest = rest.difference(c)
        # height of the new vertices from the face's plane
        (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = f['v'][0], f['v'][1], f['v'][2]
        ux, uy, uz, vx, vy, vz = x1 - x0, y1 - y0, z1 - z0, x2 - x0, y2 - y0, z2 - z0
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx

        def zat(x, y):
            return z0 - (nx * (x - x0) + ny * (y - y0)) / nz if abs(nz) > 1e-9 else f['z']
        for g in (rest.geoms if hasattr(rest, 'geoms') else [rest]):
            if g.geom_type == 'Polygon' and g.area > 16:
                v = [[x, y, zat(x, y)] for x, y in list(g.exterior.coords)[:-1]]
                out.append(dict(f, v=v))
    return out


def parked_scenery(movers, marks, reach=900.0, below=48.0, above=420.0):
    """Movers without position keyframes never travel: they are scenery (CTF-Maul: ships turning high above the
    map). Keep one only if some item or navigation point stands on or near it, like standable() does for mesh
    floors."""
    from shapely.geometry import Point, Polygon
    keep, gone = [], []
    for mv in movers:
        # rotating movers count as parked too (CTF-Maul's ships turn in place); a swinging door has marks next to it
        z0 = mv.pop('_z0', mv['z'])
        if mv['travel'] or mv['lift']:
            keep.append(mv)
            continue
        try:
            geom = Polygon([(p[0], p[1]) for p in mv['poly']]).buffer(0)
        except Exception:  # noqa: BLE001
            keep.append(mv)
            continue
        # anyone from just below its bottom to a jump above its top counts (doors stand on the floor next to marks)
        z1 = mv['z']
        if any(z0 - below <= m[2] <= z1 + above and geom.distance(Point(m[0], m[1])) <= reach for m in marks):
            keep.append(mv)
        else:
            gone.append(mv['name'])
    return keep, gone


def standable(floors, marks, reach=900.0, below=48.0, above=420.0):
    """Static mesh and terrain faces count as floor only where the bots or items say people stand: some navigation
    point or item within `reach` (horizontally) whose height is between just below the face and a jump above it.
    This drops the tops of ceiling beams, trusses, lamps and pipes, which touch the walls and so are not separate
    islands. BSP floors are kept as they are (the level's own rooms)."""
    from shapely.geometry import Point
    from shapely.strtree import STRtree
    if not marks:
        for f in floors:
            f.pop('tq', None)
        return floors
    pts = [Point(m[0], m[1]) for m in marks]
    tree = STRtree(pts)
    out = []
    terrain, seeds = [], set()
    for f in floors:
        # BSP faces are big polygons (a whole room floor): measure from the polygon, not its centre, and reach
        # further, since UT2003/UT2004 maps place fewer path nodes in BSP rooms than around mesh clutter
        bsp = f.get('src') == 'bsp'
        # open terrain (Onslaught) has path nodes thousands of units apart
        r = reach * (1.5 if bsp else 3.5 if f.get('src') == 'terrain' else 1.0)
        if bsp:
            from shapely.geometry import Polygon
            try:
                geom = Polygon([(p[0], p[1]) for p in f['v']]).buffer(0)
            except Exception:  # noqa: BLE001
                out.append(f)
                continue
        else:
            geom = Point(sum(p[0] for p in f['v']) / len(f['v']), sum(p[1] for p in f['v']) / len(f['v']))
        z = f['z']
        if f.get('src') == 'terrain':
            # terrain: a candidate if some mark within the long reach stands at its height; a seed if one stands
            # within the normal reach. Kept are the candidates that walkable terrain joins to a seed (below)
            ok = [geom.distance(pts[int(j)]) for j in tree.query(geom.buffer(r))
                  if z - below <= marks[int(j)][2] <= z + above]
            ok = [d for d in ok if d <= r]
            if ok:
                terrain.append(f)
                if min(ok) <= reach:
                    seeds.add(f['tq'])
            continue
        for j in tree.query(geom.buffer(r)):
            m = marks[int(j)]
            if z - below <= m[2] <= z + above and geom.distance(pts[int(j)]) <= r:
                out.append(f)
                break
    out += walkable_terrain(terrain, seeds)
    return out


def walkable_terrain(terrain, seeds):
    """Terrain quads joined to a seed quad (someone stands near it) through neighbouring candidate quads. Cliffs
    steeper than 45 degrees and holes are no quads at all, so hills outside the arena that only a raised perch
    looks at (DM-TokaraForest) stay out, while long walkable slopes between items (AS-Glacier) stay in."""
    have = {}
    for f in terrain:
        have.setdefault(f['tq'], []).append(f)
    todo = [t for t in seeds if t in have]
    seen = set(todo)
    while todo:
        name, i, j = todo.pop()
        for n in ((name, i + 1, j), (name, i - 1, j), (name, i, j + 1), (name, i, j - 1)):
            if n in have and n not in seen:
                seen.add(n)
                todo.append(n)
    out = []
    for t in seen:
        for f in have[t]:
            f.pop('tq', None)
            out.append(f)
    return out


def mover_shape(meshes, props):
    """Outline (convex hull seen from above) and travel of a Mover drawn as a static mesh."""
    ref = props.get('StaticMesh')
    mesh = meshes.get(ref) if ref else None
    if not mesh:
        return None
    from shapely.geometry import MultiPoint
    pp = dict(props)
    if props.get('BasePos'):
        pp['Location'] = props['BasePos']
    if props.get('BaseRot'):
        pp['Rotation'] = props['BaseRot']
    f = ue2geo.transform(pp)
    W = [f(v) for v in mesh[0]]
    hull = MultiPoint([(p[0], p[1]) for p in W]).convex_hull
    if hull.geom_type != 'Polygon':
        return None
    travel = [props.get(f'KeyPos[{i}]') for i in range(1, 8) if props.get(f'KeyPos[{i}]')]
    lift = any(abs(t[2]) > 48 and abs(t[2]) > math.hypot(t[0], t[1]) for t in travel)
    # _z0 (bottom) is for parked_scenery, not the JSON
    return dict(cls='Mover', poly=[list(c) for c in hull.exterior.coords], z=max(p[2] for p in W), travel=travel,
                lift=lift, _z0=min(p[2] for p in W))


def link_teleporters(things):
    by_tag = {}
    for t in things:
        if t['cat'] == 'teleporter' and t.get('tag'):
            by_tag.setdefault(t['tag'].lower(), t)
    for t in things:
        if t['cat'] != 'teleporter':
            continue
        url = (t.get('url') or '').strip()
        if url and '#' not in url and '/' not in url:
            dest = by_tag.get(url.lower())
            if dest is not None and dest is not t:
                t['dest'] = dest['loc']


def load_config():
    p = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'config.json')
    return json.load(open(p, encoding='utf-8-sig')) if os.path.exists(p) else {}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('map')
    ap.add_argument('out')
    ap.add_argument('--levels', default='auto')
    ap.add_argument('--root', help=f'{toolkit.NAME} folder (default: config.json {toolkit.ROOT_KEY})')
    a = ap.parse_args(argv)
    root = a.root or toolkit.root(load_config())
    inst = ue2pkg.Install(root) if root else None
    path = inst.find_map(a.map) if inst else a.map
    cuts = None if a.levels == 'auto' else [float(x) for x in a.levels.split(',')]
    atlas = read_map(path, inst, cuts)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump(atlas, open(a.out, 'w'), separators=(',', ':'))
    print(f"{atlas['map']}: {len(atlas['floors'])} floor faces, {len(atlas['things'])} things, "
          f"{len(atlas['movers'])} movers, {len(atlas['nav']['links'])} path links, {len(atlas['levels'])} levels")
    for n in atlas['notes']:
        print('  note:', n)


if __name__ == '__main__':
    main()
