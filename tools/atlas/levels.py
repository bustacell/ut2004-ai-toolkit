# Shared file of the UT AI toolkits: one copy serves several games. Change it in the toolkit core, then sync.
"""Level split and floor-island filter, shared with the UT99 toolkit atlas (same algorithm, same JSON)."""

def split_levels(floors, cuts=None, bin_size=32.0, min_gap=96.0, min_share=0.004, max_levels=6):
    """Height bands of a map. cuts = explicit cut heights. Otherwise:
    1. floor area per height bin; a stretch of at least min_gap without floor area separates two height clusters
       (ramps and stairs fill such gaps, so levels joined by ramps stay one cluster),
    2. clusters with less than min_share of the floor area join the cluster below,
    3. a cut between two clusters stays only where floors really stack: some floor area above the cut lies over
       floor area below it, seen from the top. Without stacking one plan shows everything.
    At most max_levels levels; the smallest-overlap cuts go first."""
    zs = [f['z'] for f in floors]
    if not zs:
        return [dict(name='Level 1', z0=-1e9, z1=1e9)]
    if cuts is None:
        cuts = auto_cuts(floors, bin_size, min_gap, min_share, max_levels)
    edges = [-1e9] + sorted(cuts) + [1e9]
    return [dict(name=f'Level {i + 1}', z0=edges[i], z1=edges[i + 1]) for i in range(len(edges) - 1)]


def auto_cuts(floors, bin_size, min_gap, min_share, max_levels):
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    polys = []
    for f in floors:
        try:
            pg = Polygon([(x, y) for x, y, _ in f['v']]).buffer(0)
        except Exception:
            continue
        if pg.area > 1:
            polys.append((f['z'], pg))
    if not polys:
        return []
    total = sum(pg.area for _, pg in polys)
    lo = min(z for z, _ in polys)
    nb = int((max(z for z, _ in polys) - lo) / bin_size) + 1
    hist = [0.0] * nb
    for z, pg in polys:
        hist[int((z - lo) / bin_size)] += pg.area
    empty = [h < 1e-4 * total for h in hist]
    # clusters = runs of bins separated by >= min_gap of empty bins
    need = max(1, int(round(min_gap / bin_size)))
    clusters, cur, run = [], [0, 0], 0
    for i in range(nb):
        if empty[i]:
            run += 1
            continue
        if run >= need and i > 0:
            clusters.append((cur[0], cur[1]))
            cur = [i, i]
        cur[1] = i
        run = 0
    clusters.append((cur[0], cur[1]))
    # merge small clusters into the one below (the lowest into the one above)
    def area(c):
        return sum(hist[c[0]:c[1] + 1])
    changed = True
    while changed and len(clusters) > 1:
        changed = False
        for k, c in enumerate(clusters):
            if area(c) < min_share * total:
                if k == 0:
                    clusters[1] = (c[0], clusters[1][1])
                else:
                    clusters[k - 1] = (clusters[k - 1][0], c[1])
                del clusters[k]
                changed = True
                break
    # candidate cuts between clusters, kept where floors stack
    cands = []
    for c0, c1 in zip(clusters, clusters[1:]):
        z = lo + ((c0[1] + 1 + c1[0]) / 2.0) * bin_size
        below = unary_union([pg for zz, pg in polys if zz < z])
        above = unary_union([pg for zz, pg in polys if zz >= z and zz < lo + (c1[1] + 1) * bin_size])
        ov = below.intersection(above).area if not below.is_empty and not above.is_empty else 0.0
        # real stacking: a good part of the upper floors lies over lower ones, and that is a sizeable area
        # (crate tops and small ledges over a floor are not a level of their own)
        if ov > 0.5 * above.area and ov > 0.006 * total:
            cands.append((ov, z))
    cands.sort(reverse=True)
    return sorted(z for _, z in cands[:max_levels - 1])


def playable_floors(floors, marks, reach=320.0, zreach=400.0, blockers=()):
    """Drop floor islands nobody plays on (skybox floors, closed-off build leftovers): connected groups of floor
    polygons (touching, or a step apart) that have no item, start or navigation point near them."""
    from shapely.geometry import Point, Polygon
    from shapely.strtree import STRtree
    geoms = []
    for f in floors:
        try:
            g = Polygon([(x, y) for x, y, _ in f['v']]).buffer(24)
            for foot, z0, z1 in blockers:      # invisible walls keep the rooms on both sides apart
                if z0 <= f['z'] + 64 and z1 >= f['z'] + 48 and g.intersects(foot):
                    g = g.difference(foot.buffer(26))  # the same margin as the floor buffer
            geoms.append(g)
        except Exception:
            geoms.append(Polygon())
    tree = STRtree(geoms)
    parent = list(range(len(floors)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i, g in enumerate(geoms):
        if g.is_empty:
            continue
        for j in tree.query(g):
            j = int(j)
            if j > i and abs(floors[i]['z'] - floors[j]['z']) < 260 and g.intersects(geoms[j]):
                parent[find(i)] = find(j)
    keep_roots = set()
    for m in marks:
        pt = Point(m[0], m[1]).buffer(reach)
        for j in tree.query(pt):
            j = int(j)
            if abs(floors[j]['z'] - m[2]) < zreach and geoms[j].intersects(pt):
                keep_roots.add(find(j))
    if not keep_roots:
        return floors
    return [f for i, f in enumerate(floors) if find(i) in keep_roots]


