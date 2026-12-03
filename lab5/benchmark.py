from platform import machine, platform, python_version
from time import perf_counter

import numpy as np

from clipping import Operations, cohen_sutherland, liang_barsky
from scene_io import make_segments
from spatial import Quadtree


def run_benchmark():
    lines = make_segments()
    window = (-100., -80., 100., 80.)
    statistics = Operations()
    start = perf_counter()
    cohen = [(i,value) for i,line in enumerate(lines)
             if (value := cohen_sutherland(line,window,statistics)) is not None]
    cohen_ms = (perf_counter()-start)*1000
    start = perf_counter()
    clipped, ids, liang_ops = liang_barsky(lines,window,prefilter=False)
    liang_ms = (perf_counter()-start)*1000
    if set(i for i,_ in cohen) != set(ids):
        raise ArithmeticError('Алгоритмы дали разные наборы отрезков')
    expected = dict(cohen)
    if any(not np.allclose(expected[i],line,atol=1e-7,rtol=0) for i,line in zip(ids,clipped)):
        raise ArithmeticError('Координаты результатов не совпали')
    rows = []
    for density in (0.5,1.0,2.0):
        source = make_segments(density=density)
        for depth in (0,3,5,7,9):
            start = perf_counter()
            tree = Quadtree(source,depth)
            build_ms = (perf_counter()-start)*1000
            times, counts, nodes = [], [], []
            for frame in range(40):
                offset = np.array([250*np.sin(frame*0.17),200*np.cos(frame*0.13)])
                query = np.asarray(window)+np.tile(offset,2)
                start = perf_counter()
                candidates,visited = tree.query(query)
                liang_barsky(source[candidates],query)
                times.append((perf_counter()-start)*1000)
                counts.append(len(candidates))
                nodes.append(visited)
            rows.append(dict(density=density,depth=depth,build_ms=build_ms,
                             median_ms=float(np.median(times)),p95_ms=float(np.percentile(times,95)),
                             candidates=float(np.mean(counts)),visited=float(np.mean(nodes))))
    return dict(platform=platform(),machine=machine(),python=python_version(),count=len(lines),
                seed=42,window=window,repeats=40,rows=rows,
                comparison=dict(cohen_ms=cohen_ms,liang_ms=liang_ms,
                                cohen_multiplications=statistics.multiplications,
                                cohen_divisions=statistics.divisions,
                                liang_multiplications=liang_ops.multiplications,
                                liang_divisions=liang_ops.divisions,visible=len(ids)))


if __name__ == '__main__':
    import argparse
    import json
    from pathlib import Path
    parser = argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(run_benchmark(),ensure_ascii=False,indent=2),encoding='utf-8')
