from collections import defaultdict
from math import atan2, fsum, hypot, pi

from clipping import EPS


def cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def subtract(a, b):
    return a[0] - b[0], a[1] - b[1]


def interpolate(a, b, t):
    return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t


def edges(rings):
    return [(a, ring[(i + 1) % len(ring)]) for ring in rings for i, a in enumerate(ring)
            if hypot(*subtract(a, ring[(i + 1) % len(ring)])) > EPS]


def contains(point, rings):
    x, y = point
    inside = False
    for a, b in edges(rings):
        if (a[1] - y > EPS) != (b[1] - y > EPS):
            hit = a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
            if hit - x > EPS:
                inside = not inside
    return inside


def intersection_parameters(a, b, c, d):
    u, v, w = subtract(b, a), subtract(d, c), subtract(c, a)
    lu, lv = hypot(*u), hypot(*v)
    determinant = cross(u, v)
    if abs(determinant) > EPS * max(lu, lv):
        t, s = cross(w, v) / determinant, cross(w, u) / determinant
        if -EPS / lu <= t <= 1 + EPS / lu and -EPS / lv <= s <= 1 + EPS / lv:
            return [(min(1, max(0, t)), min(1, max(0, s)))]
        return []
    if abs(cross(w, u)) > EPS * lu:
        return []
    axis_u = 0 if abs(u[0]) >= abs(u[1]) else 1
    axis_v = 0 if abs(v[0]) >= abs(v[1]) else 1
    result = []
    for p in (a, b, c, d):
        t = (p[axis_u] - a[axis_u]) / u[axis_u]
        s = (p[axis_v] - c[axis_v]) / v[axis_v]
        if -EPS / lu <= t <= 1 + EPS / lu and -EPS / lv <= s <= 1 + EPS / lv:
            result.append((min(1, max(0, t)), min(1, max(0, s))))
    return result


def signed_area(ring):
    if len(ring) < 3:
        return 0.0
    origin = ring[0]
    return fsum(cross(subtract(a, origin), subtract(ring[(i + 1) % len(ring)], origin))
                for i, a in enumerate(ring)) / 2


def weiler_atherton(subject, clip):
    if not subject or not clip:
        return []
    origin = subject[0][0]
    local_subject = [[subtract(p, origin) for p in ring] for ring in subject]
    local_clip = [[subtract(p, origin) for p in ring] for ring in clip]
    result = clip_contours(local_subject, local_clip)
    return [[(p[0] + origin[0], p[1] + origin[1]) for p in ring] for ring in result]


def clip_contours(subject, clip):
    all_edges = edges(subject) + edges(clip)
    parameters = [[0.0, 1.0] for _ in all_edges]
    for i, (a, b) in enumerate(all_edges):
        for j in range(i + 1, len(all_edges)):
            c, d = all_edges[j]
            for t, s in intersection_parameters(a, b, c, d):
                parameters[i].append(t)
                parameters[j].append(s)
    vertices = []
    buckets = defaultdict(list)

    def vertex(point):
        key = (round(point[0] / EPS), round(point[1] / EPS))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for index in buckets[(key[0] + dx, key[1] + dy)]:
                    if hypot(*subtract(point, vertices[index])) <= EPS:
                        return index
        index = len(vertices)
        vertices.append(point)
        buckets[key].append(index)
        return index

    arcs = set()
    for (a, b), values in zip(all_edges, parameters):
        values = sorted(values)
        for t0, t1 in zip(values, values[1:]):
            p, q = interpolate(a, b, t0), interpolate(a, b, t1)
            dx, dy = subtract(q, p)
            length = hypot(dx, dy)
            if length <= EPS:
                continue
            midpoint = interpolate(p, q, 0.5)
            distance = min(length / 8, EPS * 4)
            normal = (-dy / length * distance, dx / length * distance)
            l = (midpoint[0] + normal[0], midpoint[1] + normal[1])
            r = (midpoint[0] - normal[0], midpoint[1] - normal[1])
            left_inside = contains(l, subject) and contains(l, clip)
            right_inside = contains(r, subject) and contains(r, clip)
            if left_inside != right_inside:
                start, end = vertex(p), vertex(q)
                arcs.add((start, end) if left_inside else (end, start))
    outgoing = defaultdict(set)
    for a, b in arcs:
        outgoing[a].add(b)
    result = []
    while arcs:
        first, current = min(arcs)
        previous = first
        ring = [vertices[first]]
        arcs.remove((first, current))
        outgoing[first].remove(current)
        while current != first:
            ring.append(vertices[current])
            choices = outgoing[current]
            if not choices:
                raise ArithmeticError('Разомкнутый контур: геометрия ближе допустимой точности')
            back = atan2(vertices[previous][1] - vertices[current][1],
                         vertices[previous][0] - vertices[current][0])
            next_vertex = min(choices, key=lambda n: (back - atan2(
                vertices[n][1] - vertices[current][1],
                vertices[n][0] - vertices[current][0])) % (2 * pi))
            arcs.remove((current, next_vertex))
            outgoing[current].remove(next_vertex)
            previous, current = current, next_vertex
        if len(ring) >= 3 and abs(signed_area(ring)) > EPS * EPS:
            result.append(ring)
    return result
