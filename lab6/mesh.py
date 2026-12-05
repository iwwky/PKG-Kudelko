from collections import Counter
from math import cos, sin, pi, radians
from random import Random

from math3d import sub, cross, length, transform


def orient(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def inside(p, polygon):
    result = False
    for a, b in zip(polygon, polygon[1:] + polygon[:1]):
        if (a[1] > p[1]) != (b[1] > p[1]):
            if p[0] < a[0] + (p[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
                result = not result
    return result


def intersects(a, b, c, d):
    values = orient(a, b, c), orient(a, b, d), orient(c, d, a), orient(c, d, b)
    if values[0] * values[1] < -1e-9 and values[2] * values[3] < -1e-9:
        return True
    for p, q, r, v in (
        (a, b, c, values[0]),
        (a, b, d, values[1]),
        (c, d, a, values[2]),
        (c, d, b, values[3]),
    ):
        if (
            abs(v) < 1e-9
            and min(p[0], q[0]) - 1e-9 <= r[0] <= max(p[0], q[0]) + 1e-9
            and min(p[1], q[1]) - 1e-9 <= r[1] <= max(p[1], q[1]) + 1e-9
        ):
            return True
    return False


def triangulate(outer, hole):
    points = outer + hole
    n, m = len(outer), len(hole)
    boundaries = [(i, (i + 1) % n) for i in range(n)] + [(n + i, n + (i + 1) % m) for i in range(m)]
    bridges = []
    for a in range(n):
        for b in range(n, n + m):
            midpoint = tuple((points[a][k] + points[b][k]) / 2 for k in range(2))
            if not inside(midpoint, outer) or inside(midpoint, hole):
                continue
            if any(
                intersects(points[a], points[b], points[c], points[d])
                for c, d in boundaries
                if a not in (c, d) and b not in (c, d)
            ):
                continue
            bridges.append((sum((points[a][k] - points[b][k]) ** 2 for k in range(2)), a, b))
    if not bridges:
        raise ValueError("Не найден мост к отверстию")
    _, a, b = min(bridges)
    ring = (
        list(range(a + 1))
        + [n + (b - n - j) % m for j in range(m)]
        + [b, a]
        + list(range(a + 1, n))
    )
    triangles = []
    while len(ring) > 3:
        for i in range(len(ring)):
            a, b, c = ring[i - 1], ring[i], ring[(i + 1) % len(ring)]
            if orient(points[a], points[b], points[c]) <= 1e-9:
                continue
            if any(
                orient(points[a], points[b], points[p]) >= -1e-9
                and orient(points[b], points[c], points[p]) >= -1e-9
                and orient(points[c], points[a], points[p]) >= -1e-9
                for p in ring
                if p not in (a, b, c)
            ):
                continue
            triangles.append((a, b, c))
            del ring[i]
            break
        else:
            raise ValueError("Не удалось выполнить триангуляцию")
    triangles.append(tuple(ring))
    return triangles


def generate(seed, detail=0):
    rng = Random(seed)
    n, m = rng.randint(5, 8), rng.randint(3, 6)
    rout, rin = 100.0, rng.uniform(55, 75)
    radius = rng.uniform(0.22, 0.38) * rin
    shift, direction = rng.uniform(0.08, 0.20) * rin, rng.uniform(0, 2 * pi)
    dx, dy = shift * cos(direction), shift * sin(direction)
    height, twist, taper = rng.uniform(40, 80), rng.uniform(15, 45), rng.uniform(0.75, 0.95)
    outer = [
        (
            (rout if i % 2 == 0 else rin) * cos(pi * i / n),
            (rout if i % 2 == 0 else rin) * sin(pi * i / n),
        )
        for i in range(2 * n)
    ]
    hole = [
        (dx + radius * cos(2 * pi * i / m), dy + radius * sin(2 * pi * i / m)) for i in range(m)
    ]
    base = outer + hole
    count = len(base)
    c, s = cos(radians(twist)), sin(radians(twist))
    vertices = [(x, y, 0.0, 1.0) for x, y in base] + [
        (taper * (c * x - s * y), taper * (s * x + c * y), height, 1.0) for x, y in base
    ]
    caps = triangulate(outer, hole)
    triangles = [(c, b, a) for a, b, c in caps] + [
        (a + count, b + count, c + count) for a, b, c in caps
    ]
    for start, size, inward in ((0, 2 * n, False), (2 * n, m, True)):
        for i in range(size):
            a, b = start + i, start + (i + 1) % size
            faces = [(a, b, b + count), (a, b + count, a + count)]
            triangles.extend((a, c, b) if inward else (a, b, c) for a, b, c in faces)
    for _ in range(detail):
        midpoints = {}
        refined = []

        def midpoint(a, b):
            edge = tuple(sorted((a, b)))
            if edge not in midpoints:
                midpoints[edge] = len(vertices)
                vertices.append(tuple((vertices[a][k] + vertices[b][k]) / 2 for k in range(4)))
            return midpoints[edge]

        for a, b, c in triangles:
            ab, bc, ca = midpoint(a, b), midpoint(b, c), midpoint(c, a)
            refined.extend(((a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)))
        triangles = refined
    params = dict(
        seed=seed,
        N=n,
        M=m,
        R_out=rout,
        R_in=rin,
        r_hole=radius,
        dx=dx,
        dy=dy,
        H=height,
        twist=twist,
        taper=taper,
        detail=detail,
    )
    return Mesh(vertices, triangles, params)


class Mesh:
    def __init__(self, vertices, triangles, params=None):
        self.vertices, self.triangles, self.params = vertices, triangles, params or {}
        self.edges = sorted(
            {tuple(sorted((a, b))) for tri in triangles for a, b in zip(tri, tri[1:] + tri[:1])}
        )

    def diagnose(self):
        incidence = Counter(
            tuple(sorted((a, b))) for t in self.triangles for a, b in zip(t, t[1:] + t[:1])
        )
        directed = Counter((a, b) for t in self.triangles for a, b in zip(t, t[1:] + t[:1]))
        adjacency = {i: set() for i in range(len(self.vertices))}
        for a, b in incidence:
            adjacency[a].add(b)
            adjacency[b].add(a)
        visited, stack = set(), [0]
        while stack:
            v = stack.pop()
            if v not in visited:
                visited.add(v)
                stack.extend(adjacency[v] - visited)
        degenerate = sum(
            length(
                cross(
                    sub(self.vertices[b], self.vertices[a]), sub(self.vertices[c], self.vertices[a])
                )
            )
            < 1e-9
            for a, b, c in self.triangles
        )
        v, e, f = len(self.vertices), len(incidence), len(self.triangles)
        return dict(
            V=v,
            E=e,
            F=f,
            euler=v - e + f,
            bad_edges=sum(x != 2 for x in incidence.values()),
            bad_winding=sum(directed[a, b] != 1 or directed[b, a] != 1 for a, b in incidence),
            degenerate=degenerate,
            connected=len(visited) == v,
            unique=len(set(self.vertices)) == v,
        )

    def checksum(self, matrix):
        vertices = [transform(matrix, v) for v in self.vertices]
        center = tuple(sum(v[i] for v in vertices) / len(vertices) for i in range(3))
        area = sum(
            length(cross(sub(vertices[b], vertices[a]), sub(vertices[c], vertices[a]))) / 2
            for a, b, c in self.triangles
        )
        return vertices, center, area
