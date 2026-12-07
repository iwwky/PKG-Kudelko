from math import sqrt

OUTLINE = [
    (-50, -70),
    (-25, -70),
    (-25, -16),
    (23, -70),
    (55, -70),
    (-5, 0),
    (55, 70),
    (23, 70),
    (-25, 16),
    (-25, 70),
    (-50, 70),
]
VERTICES = [(x, y, z, 1) for z in (-15, 15) for x, y in OUTLINE]
N = len(OUTLINE)
EDGES = [(i + offset, (i + 1) % N + offset) for offset in (0, N) for i in range(N)]
EDGES += [(i, i + N) for i in range(N)]


def project(point, plane):
    x, y, z = point[:3]
    if plane == "Oxy":
        return x, y
    if plane == "Oxz":
        return x, z
    if plane == "Oyz":
        return y, z
    if plane == "3D":
        return (x - z) / sqrt(2), (-x + 2 * y - z) / sqrt(6)
    raise ValueError("Неизвестная проекция")
