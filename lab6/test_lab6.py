import unittest
from math import cos, sin, radians, tan

import numpy as np

from math3d import (
    identity,
    multiply,
    transform,
    translation,
    scaling,
    rotation,
    axis_rotation,
    look_at,
    perspective,
    orthographic,
    determinant,
    sub,
    cross,
    dot,
    length,
)
from mesh import generate, orient, inside
from renderer import render, rasterize, clip_polygon, lambert


class GeometryTests(unittest.TestCase):
    def test_seeds_and_caps(self):
        combinations = set()
        for seed in range(1000):
            mesh = generate(seed)
            self.assertEqual(mesh.vertices, generate(seed).vertices)
            self.assertEqual(mesh.triangles, generate(seed).triangles)
            d = mesh.diagnose()
            self.assertEqual(
                (d["euler"], d["bad_edges"], d["bad_winding"], d["degenerate"]), (0, 0, 0, 0)
            )
            self.assertTrue(d["connected"] and d["unique"])
            p = mesh.params
            combinations.add((p["N"], p["M"]))
            n, m = 2 * p["N"], p["M"]
            outer = [v[:2] for v in mesh.vertices[:n]]
            hole = [v[:2] for v in mesh.vertices[n : n + m]]
            self.assertTrue(all(inside(v, outer) for v in hole))
            self.assertTrue(0 < p["r_hole"] < 0.6 * p["R_in"])
            self.assertTrue(
                40 <= p["H"] <= 80 and 15 <= p["twist"] <= 45 and 0.75 <= p["taper"] <= 0.95
            )
            signed = (
                lambda points: sum(
                    a[0] * b[1] - a[1] * b[0] for a, b in zip(points, points[1:] + points[:1])
                )
                / 2
            )
            cap_area = 0
            for a, b, c in mesh.triangles[: n + m]:
                pa, pb, pc = (mesh.vertices[i] for i in (a, b, c))
                self.assertLess(orient(pa, pb, pc), 0)
                cap_area -= orient(pa, pb, pc) / 2
                for weights in ((1 / 3, 1 / 3, 1 / 3), (0.1, 0.3, 0.6), (0.6, 0.3, 0.1)):
                    sample = tuple(
                        sum(v[k] * w for v, w in zip((pa, pb, pc), weights)) for k in range(2)
                    )
                    self.assertTrue(inside(sample, outer))
                    self.assertFalse(inside(sample, hole))
            self.assertAlmostEqual(cap_area, signed(outer) - signed(hole), places=7)
            volume = sum(
                dot(mesh.vertices[a], cross(mesh.vertices[b], mesh.vertices[c])) / 6
                for a, b, c in mesh.triangles
            )
            self.assertGreater(volume, 0)
        self.assertEqual(len(combinations), 16)

    def test_extrusion_coordinates_and_vertex_links(self):
        for seed in range(200):
            mesh = generate(seed)
            p = mesh.params
            count = 2 * p["N"] + p["M"]
            c, s = cos(radians(p["twist"])), sin(radians(p["twist"]))
            for front, back in zip(mesh.vertices[:count], mesh.vertices[count:]):
                x, y = front[:2]
                self.assertTrue(
                    np.allclose(
                        back,
                        (p["taper"] * (c * x - s * y), p["taper"] * (s * x + c * y), p["H"], 1),
                    )
                )
            for vertex in range(len(mesh.vertices)):
                link = {}
                for triangle in mesh.triangles:
                    if vertex in triangle:
                        a, b = [i for i in triangle if i != vertex]
                        link.setdefault(a, set()).add(b)
                        link.setdefault(b, set()).add(a)
                self.assertTrue(all(len(neighbors) == 2 for neighbors in link.values()))
                visited, stack = set(), [next(iter(link))]
                while stack:
                    point = stack.pop()
                    if point not in visited:
                        visited.add(point)
                        stack.extend(link[point] - visited)
                self.assertEqual(len(visited), len(link))

    def test_refinement_and_checksum(self):
        for seed in (-42, 0, 1, 42, 10**30):
            base = generate(seed)
            _, center, area = base.checksum(identity())
            for level in (1, 2, 3):
                mesh = generate(seed, level)
                d = mesh.diagnose()
                self.assertEqual(d["F"], len(base.triangles) * 4**level)
                self.assertEqual(
                    (d["euler"], d["bad_edges"], d["bad_winding"], d["degenerate"]), (0, 0, 0, 0)
                )
                self.assertTrue(d["unique"] and d["connected"])
                _, _, refined_area = mesh.checksum(identity())
                self.assertAlmostEqual(refined_area, area, places=6)
            _, moved, scaled_area = base.checksum(multiply(translation(4, 5, 6), scaling(-2, 2, 2)))
            self.assertTrue(
                np.allclose(moved, (-2 * center[0] + 4, 2 * center[1] + 5, 2 * center[2] + 6))
            )
            self.assertAlmostEqual(scaled_area, 4 * area, places=6)


class MatrixTests(unittest.TestCase):
    def test_composition_and_noncommutativity(self):
        t, r = translation(10, 0, 0), rotation((0, 0, 1), 90)
        a = transform(multiply(r, t), (1, 0, 0, 1))
        b = transform(multiply(t, r), (1, 0, 0, 1))
        self.assertTrue(np.allclose(a, (0, 11, 0, 1)))
        self.assertTrue(np.allclose(b, (10, 1, 0, 1)))
        self.assertFalse(np.allclose(multiply(t, r), multiply(r, t)))
        for axis in ((1, 0, 0), (0, 1, 0), (0, 0, 1), (2, 3, -5)):
            matrix = rotation(axis, 123)
            self.assertTrue(np.allclose(multiply(matrix, rotation(axis, -123)), identity()))
            self.assertAlmostEqual(determinant(matrix), 1)

    def test_arbitrary_axis(self):
        p1, p2 = (3, -7, 11), (9, 2, 18)
        matrix = axis_rotation(p1, p2, 71)
        for t in (-10, 0, 0.5, 1, 20):
            v = tuple(p1[i] + t * (p2[i] - p1[i]) for i in range(3)) + (1,)
            self.assertTrue(np.allclose(transform(matrix, v), v))
        point = (17, -8, 29, 1)
        moved = transform(matrix, point)
        self.assertAlmostEqual(length(sub(point, p1)), length(sub(moved, p1)))
        self.assertTrue(np.allclose(transform(axis_rotation(p1, p2, -71), moved), point))
        with self.assertRaises(ValueError):
            axis_rotation(p1, p1, 20)

    def test_camera_and_division(self):
        eye, target = (4, 8, 12), (1, 2, 3)
        view = look_at(eye, target, (0, 0, 1))
        self.assertTrue(np.allclose(transform(view, (*eye, 1)), (0, 0, 0, 1)))
        v = transform(view, (*target, 1))
        self.assertTrue(np.allclose(v[:2], (0, 0)))
        self.assertLess(v[2], 0)
        p = perspective(60, 1.5, 2, 200)
        for z, expected in ((-2, -1), (-200, 1)):
            v = transform(p, (0, 0, z, 1))
            self.assertAlmostEqual(v[2] / v[3], expected)
        a, b = transform(p, (1, 0, -10, 1)), transform(p, (1, 0, -20, 1))
        self.assertAlmostEqual(a[0] / a[3], 2 * b[0] / b[3])
        with self.assertRaises(ValueError):
            perspective(50, 1, 2, 1)


class RasterTests(unittest.TestCase):
    def test_depth_overlaps(self):
        color = np.zeros((64, 64, 4), dtype=np.uint8)
        depth = np.full((64, 64), np.inf)
        near = ((5, 5, -0.5), (60, 5, 0.5), (5, 60, 0.5))
        far = tuple((x, y, z + 0.2) for x, y, z in near)
        rasterize(color, depth, near, (255, 0, 0))
        rasterize(color, depth, far, (0, 255, 0))
        self.assertEqual(tuple(color[10, 10]), (255, 0, 0, 255))
        expected = depth.copy()
        color2 = np.zeros_like(color)
        depth2 = np.full_like(depth, np.inf)
        rasterize(color2, depth2, far, (0, 255, 0))
        rasterize(color2, depth2, near, (255, 0, 0))
        self.assertTrue(np.array_equal(color, color2))
        self.assertTrue(np.array_equal(depth2, expected))

    def test_six_plane_clipping(self):
        for axis in range(3):
            for sign in (-1, 1):
                a, b, c = [-0.3, -0.3, 0, 1], [0.3, -0.3, 0, 1], [0, 0.3, 0, 1]
                c[axis] = sign * 3
                clipped = clip_polygon([a, b, c])
                self.assertGreaterEqual(len(clipped), 3)
                self.assertTrue(
                    all(all(-v[3] - 1e-9 <= v[k] <= v[3] + 1e-9 for k in range(3)) for v in clipped)
                )
        self.assertEqual(clip_polygon([(0, 0, 2, 1), (0.5, 0, 2, 1), (0, 0.5, 2, 1)]), [])

    def test_hole_culling_mirror_and_order(self):
        for seed in (0, 1, 42, 99):
            mesh = generate(seed)
            view = look_at((0, 0, 400), (0, 0, 0), (0, 1, 0))
            projection = orthographic(240, 240, 1, 1000)
            for mirror in (False, True):
                vertices = [transform(scaling(-1 if mirror else 1, 1, 1), v) for v in mesh.vertices]
                arguments = (view, projection, 240, 240, (0, 0, 400), (180, -200, 250), mirror)
                color, depth, _ = render(vertices, mesh.triangles, *arguments, parallel=(0, 0, 1))
                reversed_color, reversed_depth, _ = render(
                    vertices, list(reversed(mesh.triangles)), *arguments, parallel=(0, 0, 1)
                )
                self.assertTrue(np.array_equal(depth, reversed_depth))
                self.assertTrue(np.array_equal(color, reversed_color))
                _, unculled, _ = render(
                    vertices, mesh.triangles, *arguments, culling=False, parallel=(0, 0, 1)
                )
                finite = np.isfinite(depth)
                self.assertGreater(finite.sum(), 1000)
                self.assertTrue(np.allclose(depth[finite], unculled[finite]))
                self.assertEqual(np.isfinite(unculled).sum(), finite.sum())
                if seed == 42:
                    self.assertGreater(np.isinf(depth[105:135, 105:135]).sum(), 10)

    def test_perspective_depth_against_rays(self):
        width, height = 80, 64
        eye, target, light = (260, -280, 220), (0, 0, 30), (180, -200, 250)
        camera = look_at(eye, target, (0, 0, 1))
        projection = perspective(55, width / height, 1, 5000)
        f = 1 / tan(radians(55) / 2)
        for seed in (0, 42, 99):
            mesh = generate(seed)
            for mirror in (False, True):
                model = multiply(
                    rotation((1, 2, 3), 23), scaling(-1.4 if mirror else 1.4, 0.7, 1.2)
                )
                vertices = [transform(model, v) for v in mesh.vertices]
                _, depth, _ = render(
                    vertices,
                    mesh.triangles,
                    camera,
                    projection,
                    width,
                    height,
                    eye,
                    light,
                    mirrored=mirror,
                )
                for y in range(2, height, 5):
                    for x in range(2, width, 5):
                        local = (
                            (2 * (x + 0.5) / width - 1) * (width / height) / f,
                            (1 - 2 * (y + 0.5) / height) / f,
                            -1,
                        )
                        direction = tuple(
                            sum(camera[j][k] * local[j] for j in range(3)) for k in range(3)
                        )
                        nearest = float("inf")
                        for a, b, c in mesh.triangles:
                            edge1, edge2 = sub(vertices[b], vertices[a]), sub(
                                vertices[c], vertices[a]
                            )
                            h = cross(direction, edge2)
                            divisor = dot(edge1, h)
                            if abs(divisor) < 1e-10:
                                continue
                            offset = sub(eye, vertices[a])
                            u = dot(offset, h) / divisor
                            q = cross(offset, edge1)
                            v = dot(direction, q) / divisor
                            t = dot(edge2, q) / divisor
                            if u >= 0 and v >= 0 and u + v <= 1 and t > 0:
                                nearest = min(nearest, t)
                        if nearest == float("inf"):
                            self.assertTrue(np.isinf(depth[y, x]), (seed, mirror, x, y))
                        else:
                            hit = tuple(eye[k] + nearest * direction[k] for k in range(3)) + (1,)
                            clip = transform(multiply(projection, camera), hit)
                            self.assertAlmostEqual(depth[y, x], clip[2] / clip[3], places=9)

    def test_lambert(self):
        self.assertAlmostEqual(lambert((0, 0, 2), (0, 0, 0), (0, 0, 10)), 1)
        self.assertEqual(lambert((0, 0, 1), (0, 0, 0), (0, 0, -10)), 0)
        self.assertEqual(lambert((0, 0, 1), (0, 0, 0), (10, 0, 0)), 0)
        self.assertEqual(lambert((0, 0, 1), (0, 0, 0), (0, 0, 0)), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
