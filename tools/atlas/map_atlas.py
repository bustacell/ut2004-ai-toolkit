# Shared file of the UT AI toolkits: one copy serves several games. Change it in the toolkit core, then sync.
r"""Map atlas for one map, several, or every map of a UT2003 or UT2004 install: reads each .ut2 (atlas_read.py) and draws its
sheets (atlas_draw.py) into output\atlas\<map>\.

  python tools\atlas\map_atlas.py DM-Rankin CTF-FaceClassic --paths
  python tools\atlas\map_atlas.py --all [--prefix ONS-] [--jobs 6] [--skip-done]

--all leaves out maps that are not for playing (menu background, intro movies, tutorials, benchmark and effect
demos; NOT_PLAYABLE). Each map runs in its own process, so one map that fails does not stop the batch; failures are
listed at the end and in output\atlas\_batch.json.
"""
import argparse
import json
import os
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # tools folder: toolkit.py
import toolkit  # noqa: E402
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)

NOT_PLAYABLE = ('entry', 'nointro', 'nvidialogo', 'particleexamples', 'endgame', 'ut2-intro', 'vehicledemo', 'mov-',
                'tut-')


def playable(name):
    n = name.lower()
    return not any(n == p or (p.endswith('-') and n.startswith(p)) for p in NOT_PLAYABLE)


def one(path, root, out_dir, paths):
    import atlas_draw
    import atlas_read
    import ue2pkg
    t0 = time.time()
    name = os.path.splitext(os.path.basename(path))[0]
    try:
        inst = ue2pkg.Install(root)
        atlas = atlas_read.read_map(path, inst)
        d = os.path.join(out_dir, name)
        os.makedirs(d, exist_ok=True)
        js = os.path.join(d, name + '.atlas.json')
        json.dump(atlas, open(js, 'w'), separators=(',', ':'))
        atlas_draw.main([js, d] + (['--paths'] if paths else []))
        return dict(map=name, ok=True, sec=round(time.time() - t0, 1), floors=len(atlas['floors']),
                    things=len(atlas['things']), levels=len(atlas['levels']), notes=atlas['notes'])
    except Exception as ex:  # noqa: BLE001
        return dict(map=name, ok=False, sec=round(time.time() - t0, 1), error=f'{type(ex).__name__}: {ex}',
                    trace=traceback.format_exc()[-1500:])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('maps', nargs='*')
    ap.add_argument('--all', action='store_true')
    ap.add_argument('--prefix', default='')
    ap.add_argument('--paths', action='store_true', help='draw the bot path network')
    ap.add_argument('--jobs', type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument('--skip-done', action='store_true', help='skip maps whose atlas JSON already exists')
    ap.add_argument('--out', default=os.path.join(ROOT, 'output', 'atlas'))
    ap.add_argument('--root', help=f'{toolkit.NAME} folder (default: config.json {toolkit.ROOT_KEY})')
    a = ap.parse_args(argv)
    import atlas_read
    import ue2pkg
    root = a.root or toolkit.root(atlas_read.load_config())
    inst = ue2pkg.Install(root)
    if a.all:
        todo = [p for p in inst.maps(a.prefix) if playable(os.path.basename(p)[:-4])]
    else:
        todo = [inst.find_map(m) for m in a.maps]
    if a.skip_done:
        todo = [p for p in todo if not os.path.exists(
            os.path.join(a.out, os.path.basename(p)[:-4], os.path.basename(p)[:-4] + '.atlas.json'))]
    print(f'{len(todo)} maps, {a.jobs} at a time', flush=True)
    results = []
    with ProcessPoolExecutor(max_workers=a.jobs) as ex:
        futs = [ex.submit(one, p, root, a.out, a.paths) for p in todo]
        for f in as_completed(futs):
            r = f.result()
            results.append(r)
            state = 'ok  ' if r['ok'] else 'FAIL'
            print(f"[{len(results)}/{len(todo)}] {state} {r['map']} ({r['sec']} s)"
                  + ('' if r['ok'] else ' ' + r['error']), flush=True)
    os.makedirs(a.out, exist_ok=True)
    json.dump(sorted(results, key=lambda r: r['map']), open(os.path.join(a.out, '_batch.json'), 'w'), indent=1)
    bad = [r for r in results if not r['ok']]
    print(f'done: {len(results) - len(bad)} ok, {len(bad)} failed')
    for r in bad:
        print('  FAIL', r['map'], r['error'])


if __name__ == '__main__':
    main()
