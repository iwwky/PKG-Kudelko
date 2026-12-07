from math import cos, sin, radians, sqrt


def sub(a, b):
    return tuple(a[i] - b[i] for i in range(3))


def dot(a, b):
    return sum(a[i] * b[i] for i in range(3))


def length(v):
    return sqrt(dot(v, v))


def unit(v):
    n = length(v)
    if n < 1e-12:
        raise ValueError("Нулевой направляющий вектор")
    return tuple(x / n for x in v)


def identity():
    return [[float(i == j) for j in range(4)] for i in range(4)]


def multiply(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def transform(m, v):
    return tuple(sum(m[i][j] * v[j] for j in range(4)) for i in range(4))


def translation(x, y, z):
    m = identity()
    m[0][3], m[1][3], m[2][3] = x, y, z
    return m


def scaling(x, y, z):
    m = identity()
    m[0][0], m[1][1], m[2][2] = x, y, z
    return m


def rotation(axis, angle):
    x, y, z = unit(axis)
    c, s = cos(radians(angle)), sin(radians(angle))
    t = 1 - c
    return [
        [t * x * x + c, t * x * y - s * z, t * x * z + s * y, 0],
        [t * x * y + s * z, t * y * y + c, t * y * z - s * x, 0],
        [t * x * z - s * y, t * y * z + s * x, t * z * z + c, 0],
        [0, 0, 0, 1],
    ]


def axis_rotation(p1, p2, angle):
    r = rotation(sub(p2, p1), angle)
    return multiply(translation(*p1), multiply(r, translation(*(-x for x in p1))))
