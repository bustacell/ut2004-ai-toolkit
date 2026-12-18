# Shared file of the UT AI toolkits: one copy serves several games. Change it in the toolkit core, then sync.
r"""Forge: generate a complete UT2003/UT2004 deathmatch map from a seed and a theme (layout, architecture, static meshes,
lights, fog, items, player starts, bot paths, camera viewpoints).

  python tools\mapgen\forge.py DM-Forge-Name [--seed 7] [--rooms 7] [--theme foundry] [--title "Name"]

Writes output\mapgen\<Map>.t3d, <Map>.plan.png (top-down layout) and <Map>.json (counts). Then:
  .\tools\mapgen\Build-Map.ps1 -T3D output\mapgen\<Map>.t3d -Map <Map>
  python tools\atlas\map_atlas.py <Map> --paths
  .\tools\mapgen\Shoot-Map.ps1 -Map <Map> [-Bots 4 -BotSeconds 40]
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import forge_build  # noqa: E402
import forge_layout  # noqa: E402
from forge_themes import THEMES  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('map')
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--rooms', type=int, default=7)
    ap.add_argument('--theme', default='foundry', choices=sorted(THEMES))
    ap.add_argument('--title')
    ap.add_argument('--out', default=os.path.join(os.path.dirname(os.path.dirname(HERE)), 'output', 'mapgen'))
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    plan = forge_layout.Plan(a.seed, a.rooms).generate()
    forge_layout.preview(plan, os.path.join(a.out, f'{a.map}.plan.png'))
    title = a.title or a.map.split('-', 1)[-1].replace('-', ' ')
    f = forge_build.Forge(plan, THEMES[a.theme], a.map, title)
    t3d = os.path.join(a.out, f'{a.map}.t3d')
    stats = f.build(t3d)
    stats.update(seed=a.seed, theme=a.theme)
    with open(os.path.join(a.out, f'{a.map}.json'), 'w') as fh:
        json.dump(stats, fh, indent=1)
    print(f'{t3d}: ' + ', '.join(f'{k} {v}' for k, v in stats.items()))


if __name__ == '__main__':
    main()
