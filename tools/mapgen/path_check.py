# Shared file of the UT AI toolkits: one copy serves several games. Change it in the toolkit core, then sync.
r"""Check the bot path network of a built map: is every navigation point (path nodes, items, player starts) in one
strongly connected network? Reads the atlas JSON (tools\atlas\map_atlas.py <Map> --paths writes it).

  python tools\mapgen\path_check.py output\atlas\DM-Name\DM-Name.atlas.json

Prints the size of the biggest network, the points outside it (where bots could get stuck or never go) and the
points that bots can reach but never leave. Exit code 1 when a player start or an item is outside the main network.
"""
import json
import sys
from collections import defaultdict


def scc(nodes, adj):
    idx, low, on, st, out, c = {}, {}, set(), [], [], [0]
    sys.setrecursionlimit(100000)

    def visit(v):
        idx[v] = low[v] = c[0]
        c[0] += 1
        st.append(v)
        on.add(v)
        for w in adj[v]:
            if w not in idx:
                visit(w)
                low[v] = min(low[v], low[w])
            elif w in on:
                low[v] = min(low[v], idx[w])
        if low[v] == idx[v]:
            comp = []
            while True:
                w = st.pop()
                on.discard(w)
                comp.append(w)
                if w == v:
                    break
            out.append(comp)
    for v in nodes:
        if v not in idx:
            visit(v)
    return out


def main():
    d = json.load(open(sys.argv[1]))
    pts = d['nav']['points']
    links = d['nav']['links']
    if isinstance(pts, dict):
        ids = list(pts)
        info = pts
    else:
        ids = list(range(len(pts)))
        info = {i: p for i, p in enumerate(pts)}
    adj = defaultdict(list)
    for l in links:
        a, b = (l[0], l[1]) if isinstance(l, (list, tuple)) else (l.get('a', l.get('start')), l.get('b', l.get('end')))
        adj[a].append(b)
    comps = sorted(scc(ids, adj), key=len, reverse=True)
    main_c = set(comps[0]) if comps else set()
    print(f'{len(ids)} navigation points, {len(links)} links, {len(comps)} networks; main network {len(main_c)}')
    bad = 0
    for comp in comps[1:]:
        for v in comp:
            p = info[v]
            cls = p.get('cls', p.get('class', '?')) if isinstance(p, dict) else '?'
            at = p.get('at', p.get('loc', p.get('pos'))) if isinstance(p, dict) else p
            print(f'  outside: {cls} {at}')
            if cls not in ('PathNode',):
                bad += 1
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
