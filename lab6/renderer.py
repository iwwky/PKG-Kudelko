from math import ceil, floor

import numpy as np

from math3d import transform, multiply, sub, cross, dot, unit


def clip_polygon(polygon):
    for axis, sign in ((0, 1), (0, -1), (1, 1), (1, -1), (2, 1), (2, -1)):
        result = []
        if not polygon:
            break
        a = polygon[-1]
        da = a[3] + sign * a[axis]
        for b in polygon:
            db = b[3] + sign * b[axis]
            if (da >= 0) != (db >= 0):
                t = da / (da - db)
                result.append(tuple(a[k] + t * (b[k] - a[k]) for k in range(4)))
            if db >= 0:
                result.append(b)
            a, da = b, db
        polygon = result
    return polygon


def screen(v, width, height):
    return ((v[0] / v[3] + 1) * width / 2, (1 - v[1] / v[3]) * height / 2, v[2] / v[3])


def rasterize(color, depth, triangle, rgb):
    h, w = depth.shape
    a, b, c = triangle
    xmin, xmax = max(0, ceil(min(v[0] for v in triangle) - 0.5)), min(
        w - 1, floor(max(v[0] for v in triangle) - 0.5)
    )
    ymin, ymax = max(0, ceil(min(v[1] for v in triangle) - 0.5)), min(
        h - 1, floor(max(v[1] for v in triangle) - 0.5)
    )
    denominator = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
    if abs(denominator) < 1e-12 or xmin > xmax or ymin > ymax:
        return
    x = np.arange(xmin, xmax + 1, dtype=float)[None, :] + 0.5
    y = np.arange(ymin, ymax + 1, dtype=float)[:, None] + 0.5
    wa = ((b[1] - c[1]) * (x - c[0]) + (c[0] - b[0]) * (y - c[1])) / denominator
    wb = ((c[1] - a[1]) * (x - c[0]) + (a[0] - c[0]) * (y - c[1])) / denominator
    wc = 1 - wa - wb
    z = wa * a[2] + wb * b[2] + wc * c[2]
    region = depth[ymin : ymax + 1, xmin : xmax + 1]
    mask = (
        (wa >= -1e-10)
        & (wb >= -1e-10)
        & (wc >= -1e-10)
        & (z >= -1 - 1e-9)
        & (z <= 1 + 1e-9)
        & (z < region - 1e-12)
    )
    region[mask] = z[mask]
    color[ymin : ymax + 1, xmin : xmax + 1][mask] = (*rgb, 255)


def lambert(normal, center, light):
    direction = sub(light, center)
    if dot(direction, direction) < 1e-20:
        return 0.0
    return max(0.0, dot(unit(normal), unit(direction)))


def prepare_surfaces(vertices, triangles, light, mirrored=False):
    surfaces = []
    for a, b, c in triangles:
        if mirrored:
            b, c = c, b
        pa, pb, pc = vertices[a], vertices[b], vertices[c]
        normal = cross(sub(pb, pa), sub(pc, pa))
        if dot(normal, normal) < 1e-20:
            continue
        center = tuple((pa[k] + pb[k] + pc[k]) / 3 for k in range(3))
        brightness = lambert(normal, center, light)
        rgb = tuple(round(v * brightness) for v in (92, 174, 232))
        surfaces.append((a, b, c, normal, center, rgb))
    return surfaces


def render(
    vertices,
    triangles,
    view,
    projection,
    width,
    height,
    eye,
    light,
    mirrored=False,
    culling=True,
    parallel=None,
    surfaces=None,
):
    color = np.zeros((height, width, 4), dtype=np.uint8)
    depth = np.full((height, width), np.inf)
    vp = multiply(projection, view)
    clip = [transform(vp, v) for v in vertices]
    if surfaces is None:
        surfaces = prepare_surfaces(vertices, triangles, light, mirrored)
    visible = 0
    for a, b, c, normal, center, rgb in surfaces:
        toward = parallel if parallel is not None else sub(eye, center)
        if culling and dot(normal, toward) <= 0:
            continue
        polygon = clip_polygon([clip[a], clip[b], clip[c]])
        if len(polygon) < 3:
            continue
        projected = [screen(v, width, height) for v in polygon if v[3] > 1e-12]
        for i in range(1, len(projected) - 1):
            rasterize(color, depth, (projected[0], projected[i], projected[i + 1]), rgb)
        visible += 1
    return color, depth, visible
