from dataclasses import dataclass

import numpy as np

EPS = 1e-7


@dataclass
class Operations:
    multiplications: int = 0
    divisions: int = 0


def region_code(x, y, window):
    left, bottom, right, top = window
    return ((1 if x < left - EPS else 0) | (2 if x > right + EPS else 0)
            | (4 if y < bottom - EPS else 0) | (8 if y > top + EPS else 0))


def cohen_sutherland(segment, window, operations=None):
    operations = operations if operations is not None else Operations()
    x1, y1, x2, y2 = map(float, segment)
    left, bottom, right, top = np.asarray(window) + (-EPS, -EPS, EPS, EPS)
    for _ in range(8):
        a = region_code(x1, y1, window)
        b = region_code(x2, y2, window)
        if not (a | b):
            return x1, y1, x2, y2
        if a & b:
            return None
        code = a or b
        dx, dy = x2 - x1, y2 - y1
        if code & 12:
            y = top if code & 8 else bottom
            x = x1 + dx * (y - y1) / dy
        else:
            x = right if code & 2 else left
            y = y1 + dy * (x - x1) / dx
        operations.multiplications += 1
        operations.divisions += 1
        if code == a:
            x1, y1 = x, y
        else:
            x2, y2 = x, y
    raise ArithmeticError('Не удалось завершить отсечение отрезка')


def aabb_codes(lines, window):
    lines = np.asarray(lines, dtype=float).reshape(-1, 4)
    left, bottom, right, top = window
    low = np.minimum(lines[:, :2], lines[:, 2:])
    high = np.maximum(lines[:, :2], lines[:, 2:])
    return ((high[:, 0] < left - EPS).astype(np.uint8)
            | ((low[:, 0] > right + EPS).astype(np.uint8) << 1)
            | ((high[:, 1] < bottom - EPS).astype(np.uint8) << 2)
            | ((low[:, 1] > top + EPS).astype(np.uint8) << 3))


def liang_barsky(lines, window, prefilter=True):
    lines = np.asarray(lines, dtype=float).reshape(-1, 4)
    indices = np.arange(len(lines))
    if prefilter:
        indices = indices[aabb_codes(lines, window) == 0]
    source = lines[indices]
    delta = source[:, 2:] - source[:, :2]
    enter = np.zeros(len(source))
    leave = np.ones(len(source))
    alive = np.ones(len(source), dtype=bool)
    operations = Operations()
    left, bottom, right, top = np.asarray(window) + (-EPS, -EPS, EPS, EPS)
    for p, q in ((-delta[:, 0], source[:, 0] - left),
                 (delta[:, 0], right - source[:, 0]),
                 (-delta[:, 1], source[:, 1] - bottom),
                 (delta[:, 1], top - source[:, 1])):
        parallel = (np.abs(p) <= EPS) & ((q >= 0) == (q - p >= 0))
        alive &= ~(parallel & (q < 0))
        active = alive & ~parallel
        ratio = np.zeros(len(source))
        np.divide(q, p, out=ratio, where=active)
        operations.divisions += int(np.count_nonzero(active))
        lower = active & (p < 0)
        upper = active & (p > 0)
        enter[lower] = np.maximum(enter[lower], ratio[lower])
        leave[upper] = np.minimum(leave[upper], ratio[upper])
        alive &= enter <= np.nextafter(leave, np.inf)
    valid = np.flatnonzero(alive)
    start = np.clip(enter[valid], 0, 1)
    end = np.clip(leave[valid], 0, 1)
    end = np.maximum(start, end)
    clipped = np.column_stack((source[valid, :2] + delta[valid] * start[:, None],
                               source[valid, :2] + delta[valid] * end[:, None]))
    operations.multiplications = 4 * len(valid)
    return clipped, indices[valid], operations
