import json
from pathlib import Path

import numpy as np

from clipping import EPS


def coordinates(values, count):
    result = np.asarray(values, dtype=float)
    if result.size == 0 or result.size % count or not np.isfinite(result).all():
        raise ValueError('Нужны конечные числовые координаты')
    if np.max(np.abs(result)) > 1e6:
        raise ValueError('Координаты должны быть в пределах от −1000000 до 1000000')
    return result.reshape(-1, count)


def validate_window(values):
    result = coordinates(values, 4)
    if len(result) != 1:
        raise ValueError('Окно задаётся четырьмя числами')
    left, bottom, right, top = result[0]
    if right - left <= EPS or top - bottom <= EPS:
        raise ValueError('Должно выполняться Xmin < Xmax и Ymin < Ymax')
    return result[0].copy()


def validate_rings(rings):
    if not isinstance(rings, list) or not rings:
        raise ValueError('Нужен хотя бы один контур')
    result = []
    for ring in rings:
        points = coordinates(ring, 2).tolist()
        if len(points) > 1 and np.linalg.norm(np.subtract(points[0], points[-1])) <= EPS:
            points.pop()
        if len(points) < 3:
            raise ValueError('В каждом контуре должно быть хотя бы три вершины')
        if len(points) > 200:
            raise ValueError('Для наглядного режима допускается до 200 вершин в контуре')
        result.append(points)
    if sum(map(len, result)) > 400:
        raise ValueError('Допускается до 400 вершин во всех контурах')
    return result


def read_segments(path):
    rows = [line.split() for line in Path(path).read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    if not rows or len(rows[0]) != 1:
        raise ValueError('Первая строка должна содержать число отрезков')
    count = int(rows[0][0])
    if count < 0 or len(rows) != count + 2:
        raise ValueError('Количество строк не соответствует числу отрезков')
    if any(len(row) != 4 for row in rows[1:]):
        raise ValueError('Каждый отрезок и окно задаются четырьмя числами')
    lines = coordinates(rows[1:-1], 4) if count else np.empty((0, 4))
    return lines, validate_window(rows[-1])


def read_polygons(path):
    value = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    return validate_rings(value['subject']), validate_rings(value['clip'])


def make_segments(count=500_000, density=1.0, seed=42):
    random = np.random.default_rng(seed)
    centers = random.uniform(-5000 / density, 5000 / density, (count, 2))
    delta = random.uniform(-30, 30, (count, 2))
    return np.column_stack((centers - delta / 2, centers + delta / 2))
