import math
import random
import unittest
from unittest.mock import patch

from PySide6.QtCore import Qt, QPointF, QPoint
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication, QPushButton

from math3d import (
    identity,
    multiply,
    transform,
    translation,
    scaling,
    rotation,
    axis_rotation,
    sub,
    dot,
    length,
)
from model import VERTICES, EDGES, OUTLINE, project
from main_window import MainWindow


class GeometryTests(unittest.TestCase):
    def close(self, a, b):
        for x, y in zip(a, b):
            self.assertAlmostEqual(x, y, places=8)

    def test_indexed_letter(self):
        self.assertEqual(len(VERTICES), 22)
        self.assertEqual(len(EDGES), 33)
        self.assertEqual(len(set(VERTICES)), 22)
        self.assertEqual(len({tuple(sorted(e)) for e in EDGES}), 33)
        for i, (x, y) in enumerate(OUTLINE):
            self.assertEqual(VERTICES[i], (x, y, -15, 1))
            self.assertEqual(VERTICES[i + 11], (x, y, 15, 1))
            self.assertEqual(sum(i in e for e in EDGES), 3)
        seen, stack = set(), [0]
        while stack:
            v = stack.pop()
            if v not in seen:
                seen.add(v)
                stack.extend(b if a == v else a for a, b in EDGES if v in (a, b))
        self.assertEqual(len(seen), 22)

    def test_scaling_translation_and_order(self):
        p = (1, 2, 3, 1)
        self.close(transform(translation(4, -5, 6), p), (5, -3, 9, 1))
        self.close(transform(scaling(-2, 0, 3), p), (-2, 0, 9, 1))
        r, t = rotation((0, 0, 1), 90), translation(10, 0, 0)
        self.close(transform(multiply(r, t), (1, 0, 0, 1)), (0, 11, 0, 1))
        self.close(transform(multiply(t, r), (1, 0, 0, 1)), (10, 1, 0, 1))
        rng = random.Random(42)
        matrix = identity()
        point = p
        for _ in range(100):
            operation = multiply(
                translation(*(rng.uniform(-10, 10) for _ in range(3))),
                rotation((1, 2, 3), rng.uniform(-180, 180)),
            )
            point = transform(operation, point)
            matrix = multiply(operation, matrix)
        self.close(point, transform(matrix, p))

    def test_coordinate_rotations(self):
        self.close(transform(rotation((1, 0, 0), 90), (0, 1, 0, 1)), (0, 0, 1, 1))
        self.close(transform(rotation((0, 1, 0), 90), (0, 0, 1, 1)), (1, 0, 0, 1))
        self.close(transform(rotation((0, 0, 1), 90), (1, 0, 0, 1)), (0, 1, 0, 1))

    def test_arbitrary_axis(self):
        rng = random.Random(55)
        for _ in range(200):
            p1 = tuple(rng.uniform(-50, 50) for _ in range(3))
            p2 = tuple(rng.uniform(-50, 50) for _ in range(3))
            angle = rng.uniform(-360, 360)
            matrix = axis_rotation(p1, p2, angle)
            direction = sub(p2, p1)
            for t in (-3, 0, 0.5, 1, 4):
                point = tuple(p1[i] + t * direction[i] for i in range(3)) + (1,)
                self.close(transform(matrix, point), point)
            point = (17, -30, 9, 1)
            moved = transform(matrix, point)
            self.assertAlmostEqual(length(sub(point, p1)), length(sub(moved, p1)), places=8)
            self.assertAlmostEqual(
                dot(sub(point, p1), direction), dot(sub(moved, p1), direction), places=7
            )
            self.close(transform(axis_rotation(p1, p2, -angle), moved), point)
        with self.assertRaises(ValueError):
            axis_rotation((1, 2, 3), (1, 2, 3), 20)

    def test_orthographic_projections(self):
        p = (2, 3, 5, 1)
        self.assertEqual(project(p, "Oxy"), (2, 3))
        self.assertEqual(project(p, "Oxz"), (2, 5))
        self.assertEqual(project(p, "Oyz"), (3, 5))
        for plane, index in (("Oxy", 2), ("Oxz", 1), ("Oyz", 0)):
            q = list(p)
            q[index] = 999
            self.assertEqual(project(p, plane), project(q, plane))
        basis = [project(v, "3D") for v in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]
        lengths = [math.hypot(*v) for v in basis]
        self.assertAlmostEqual(lengths[0], lengths[1])
        self.assertAlmostEqual(lengths[1], lengths[2])


class InterfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = MainWindow()
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.close()

    def click(self, name):
        next(b for b in self.window.findChildren(QPushButton) if b.text() == name).click()
        self.app.processEvents()

    def test_transform_buttons_and_matrix(self):
        w = self.window
        original = list(w.vertices)
        self.click("Применить перенос")
        self.assertEqual(w.table.item(0, 3).text(), "20")
        self.assertEqual(w.vertices[0][0], original[0][0] + 20)
        for field, value in zip(w.factors, (-1, 2, 0)):
            field.setValue(value)
        self.click("Применить масштаб")
        self.assertEqual(w.vertices[0][:3], (-original[0][0] - 20, 2 * original[0][1], 0))
        self.click("Сброс преобразований")
        self.assertEqual(w.vertices, original)
        self.assertEqual(w.matrix, identity())
        self.click("Применить поворот")
        self.assertNotEqual(w.vertices, original)
        for i in range(4):
            for j in range(4):
                displayed = float(w.table.item(i, j).text())
                self.assertAlmostEqual(displayed, w.matrix[i][j], delta=1e-4)

    def test_invalid_axis_and_range(self):
        w = self.window
        with patch("main_window.QMessageBox.warning") as warning:
            for field in w.p2:
                field.setValue(0)
            self.click("Применить поворот")
            self.assertEqual(w.matrix, identity())
            w.apply(translation(2e6, 0, 0))
            self.assertEqual(w.matrix, identity())
            self.assertEqual(warning.call_count, 2)

    def test_fit_zoom_and_resize(self):
        w = self.window
        w.resize(1000, 720)
        self.app.processEvents()
        w.apply(translation(500, -300, 200))
        self.click("Вписать во все виды")
        for view in w.views:
            for p in w.vertices:
                s = view.screen(p)
                self.assertTrue(0 <= s.x() <= view.width())
                self.assertTrue(25 <= s.y() <= view.height() - 25)
        view = w.views[0]
        old = view.zoom
        wheel = QWheelEvent(
            QPointF(100, 100),
            QPointF(100, 100),
            QPoint(),
            QPoint(0, 120),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
            Qt.ScrollPhase.NoScrollPhase,
            False,
        )
        QApplication.sendEvent(view, wheel)
        self.assertGreater(view.zoom, old)
        self.click("Сброс преобразований")
        self.assertTrue(all(v.center == (0, 0) and v.zoom == 1 for v in w.views))
        w.apply(scaling(5000, 5000, 5000))
        self.click("Вписать во все виды")
        for view in w.views:
            for point in w.vertices:
                screen = view.screen(point)
                self.assertTrue(0 <= screen.x() <= view.width())
                self.assertTrue(25 <= screen.y() <= view.height() - 25)


if __name__ == "__main__":
    unittest.main(verbosity=2)
