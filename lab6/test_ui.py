import unittest
from unittest.mock import patch

import numpy as np
from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QTabWidget

from main_window import MainWindow
from math3d import identity, transform, multiply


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
        self.app.processEvents()

    def click(self, title):
        button = next(b for b in self.window.findChildren(QPushButton) if b.text() == title)
        button.click()
        self.app.processEvents()

    def test_generate_and_validation(self):
        w = self.window
        w.seed.setText("-9876")
        w.detail.setValue(2)
        self.click("Сгенерировать")
        self.assertEqual(w.mesh.params["seed"], -9876)
        self.assertEqual(w.mesh.params["detail"], 2)
        self.assertEqual(w.matrix, identity())
        self.assertTrue(all(v.cache is not None for v in w.views))
        previous = w.mesh
        with patch("main_window.QMessageBox.warning") as warning:
            w.seed.setText("abc")
            self.click("Сгенерировать")
            self.assertEqual(warning.call_count, 1)
        self.assertIs(w.mesh, previous)

    def test_transform_matrix_and_reset(self):
        w = self.window
        w.findChild(QTabWidget).setCurrentIndex(1)
        self.click("Применить перенос")
        self.assertAlmostEqual(w.matrix[0][3], 20)
        self.assertEqual(w.table.item(0, 3).text(), "20")
        w.scale[0].setValue(-1)
        self.click("Применить масштаб")
        self.assertTrue(w.mirrored)
        self.assertEqual(w.matrix[0][3], -20)
        self.click("Применить Rx затем Ry затем Rz")
        self.click("Повернуть вокруг P1P2")
        self.assertFalse(np.allclose(w.matrix, identity()))
        self.click("Сброс преобразований")
        self.assertEqual(w.matrix, identity())
        self.assertFalse(w.mirrored)
        self.assertTrue(all(v.cache is not None for v in w.views))

    def test_bad_axis_and_zero_scale(self):
        w = self.window
        before = [row[:] for row in w.matrix]
        with patch("main_window.QMessageBox.warning") as warning:
            for a, b in zip(w.p1, w.p2):
                b.setValue(a.value())
            self.click("Повернуть вокруг P1P2")
            w.scale[0].setValue(0)
            self.click("Применить масштаб")
            self.assertEqual(warning.call_count, 2)
        self.assertEqual(w.matrix, before)

    def test_camera_mouse_light_and_clipping(self):
        w = self.window
        view = w.views[0]
        old = (view.yaw, view.pitch)
        QTest.mousePress(view, Qt.MouseButton.LeftButton, pos=QPoint(100, 100))
        QTest.mouseMove(view, QPoint(140, 120))
        QTest.mouseRelease(view, Qt.MouseButton.LeftButton, pos=QPoint(140, 120))
        self.assertNotEqual(old, (view.yaw, view.pitch))
        self.app.processEvents()
        self.assertIsNotNone(view.cache)
        w.light[0].setValue(-300)
        self.assertEqual(w.light_value[0], -300)
        self.app.processEvents()
        w.near.setValue(6000)
        self.assertGreater(w.far.value(), w.near.value())
        w.far.setValue(1)
        self.assertGreater(w.far.value(), w.near.value())
        self.app.processEvents()
        w.near.setValue(1)
        w.far.setValue(5000)
        w.culling.setChecked(False)
        self.app.processEvents()
        self.assertTrue(all(v.cache is not None for v in w.views))

    def test_fit_camera_with_field_of_view_and_aspect(self):
        w = self.window
        w.resize(1024, 800)
        self.app.processEvents()
        for fov in (15, 50, 120):
            w.fov.setValue(fov)
            w.fit_camera()
            view = w.views[0]
            camera, projection, _, _, _ = view.camera(view.width(), view.height())
            vp = multiply(projection, camera)
            for vertex in w.world:
                clip = transform(vp, vertex)
                self.assertGreater(clip[3], 0)
                self.assertLess(abs(clip[0] / clip[3]), 1)
                self.assertLess(abs(clip[1] / clip[3]), 1)
        w.views[0].yaw, w.views[0].pitch = 110, -30
        w.light[0].setValue(-500)
        self.click("Восстановить камеру и свет")
        self.assertEqual((w.views[0].yaw, w.views[0].pitch), (45, 28))
        self.assertEqual(w.light_value, (180, -200, 250))
        self.assertEqual((w.fov.value(), w.near.value(), w.far.value()), (50, 1, 5000))

    def test_small_window(self):
        self.window.resize(1024, 720)
        self.app.processEvents()
        self.assertTrue(all(v.width() >= 230 and v.height() >= 190 for v in self.window.views))
        for i in range(3):
            self.window.findChild(QTabWidget).setCurrentIndex(i)
            self.app.processEvents()


if __name__ == "__main__":
    unittest.main(verbosity=2)
