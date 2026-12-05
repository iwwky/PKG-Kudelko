from math import cos, sin, radians, sqrt, tan


def add(a, b):
    return tuple(a[i] + b[i] for i in range(3))


def sub(a, b):
    return tuple(a[i] - b[i] for i in range(3))


def dot(a, b):
    return sum(a[i] * b[i] for i in range(3))


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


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


def determinant(m):
    return dot(m[0][:3], cross(m[1][:3], m[2][:3]))


def look_at(eye, target, up):
    forward = unit(sub(target, eye))
    right = unit(cross(forward, up))
    vertical = cross(right, forward)
    return [
        [*right, -dot(right, eye)],
        [*vertical, -dot(vertical, eye)],
        [*(-x for x in forward), dot(forward, eye)],
        [0, 0, 0, 1],
    ]


def perspective(fov, aspect, near, far):
    if not (0 < fov < 180 and aspect > 0 and 0 < near < far):
        raise ValueError("Нужно 0 < Near < Far и 0 < FOV < 180°")
    f = 1 / tan(radians(fov) / 2)
    return [
        [f / aspect, 0, 0, 0],
        [0, f, 0, 0],
        [0, 0, (far + near) / (near - far), 2 * far * near / (near - far)],
        [0, 0, -1, 0],
    ]


def orthographic(width, height, near, far):
    return [
        [2 / width, 0, 0, 0],
        [0, 2 / height, 0, 0],
        [0, 0, -2 / (far - near), -(far + near) / (far - near)],
        [0, 0, 0, 1],
    ]
