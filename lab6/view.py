from math import cos, sin, radians, log10, floor, ceil
from time import perf_counter

from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QImage, QPainter, QColor, QPen
from PySide6.QtWidgets import QWidget

from math3d import add, sub, length, look_at, perspective, orthographic, multiply, transform, unit
from renderer import render, screen


class Viewport(QWidget):
    def __init__(self, window, kind):
        super().__init__()
        self.window, self.kind = window, kind
        self.yaw, self.pitch, self.distance = 45.0, 28.0, 370.0
        self.drag = None
        self.cache = None
        self.setMinimumSize(230, 190)
        self.setMouseTracking(True)

    def invalidate(self):
        self.cache = None
        self.update()

    def camera(self, w, h):
        center = self.window.bounds_center
        radius = max(self.window.radius, 1)
        if self.kind == 0:
            yaw, pitch = radians(self.yaw), radians(self.pitch)
            offset = (
                cos(pitch) * cos(yaw) * self.distance,
                cos(pitch) * sin(yaw) * self.distance,
                sin(pitch) * self.distance,
            )
            eye = add(center, offset)
            view = look_at(eye, center, (0, 0, 1))
            p = perspective(
                self.window.fov.value(), w / h, self.window.near.value(), self.window.far.value()
            )
            return view, p, eye, None, None
        direction, up, axes = {
            1: ((0, 0, 1), (0, 1, 0), (0, 1)),
            2: ((0, -1, 0), (0, 0, 1), (0, 2)),
            3: ((1, 0, 0), (0, 0, 1), (1, 2)),
        }[self.kind]
        eye = add(center, tuple(x * (3 * radius + 10) for x in direction))
        view = look_at(eye, center, up)
        spanx = self.window.extents[axes[0]]
        spany = self.window.extents[axes[1]]
        scale = min(w / (max(spanx, 1) * 1.25), h / (max(spany, 1) * 1.25))
        projection = orthographic(w / scale, h / scale, 0.1, 6 * radius + 30)
        return view, projection, eye, direction, (center, scale, axes)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#f2f5f9"))
        w, h = self.width(), self.height()
        if self.cache is None:
            start = perf_counter()
            view, p, eye, direction, grid = self.camera(w, h)
            pixels, depth, visible = render(
                self.window.world,
                self.window.mesh.triangles,
                view,
                p,
                w,
                h,
                eye,
                self.window.light_value,
                self.window.mirrored,
                self.window.culling.isChecked(),
                direction,
                self.window.surfaces,
            )
            image = QImage(
                pixels.data, w, h, pixels.strides[0], QImage.Format.Format_RGBA8888
            ).copy()
            self.cache = image, multiply(p, view), grid, visible, (perf_counter() - start) * 1000
        image, vp, grid, visible, elapsed = self.cache
        if grid:
            self.draw_grid(painter, grid)
        painter.drawImage(0, 0, image)
        if self.window.show_axis.isChecked():
            self.draw_axis(painter, vp)
        painter.setPen(QColor("#22354a"))
        titles = (
            "Перспектива · ЛКМ — облет, колесо — приближение",
            "Спереди · Oxy",
            "Сверху · Oxz",
            "Сбоку · Oyz",
        )
        painter.drawText(12, 20, titles[self.kind])
        painter.drawText(12, h - 10, f"{visible} граней · {elapsed:.1f} мс")
        painter.setPen(QColor("#c4cedb"))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(0, 0, w - 1, h - 1)

    def draw_grid(self, painter, grid):
        center, scale, axes = grid
        w, h = self.width(), self.height()
        raw = 65 / scale
        power = 10 ** floor(log10(raw))
        step = next(v * power for v in (1, 2, 5, 10) if v * power >= raw)
        for horizontal, k, extent in ((True, axes[0], w), (False, axes[1], h)):
            half = extent / (2 * scale)
            start, end = ceil((center[k] - half) / step), floor((center[k] + half) / step)
            for i in range(start, end + 1):
                coordinate = i * step
                position = extent / 2 + (coordinate - center[k]) * scale * (1 if horizontal else -1)
                painter.setPen(QColor("#95a6b9" if i == 0 else "#dce4ee"))
                if horizontal:
                    painter.drawLine(QPointF(position, 26), QPointF(position, h - 25))
                    painter.setPen(QColor("#64748b"))
                    if 55 <= position <= w - 55:
                        painter.drawText(QPointF(position + 3, h - 28), f"{coordinate:g}")
                else:
                    painter.drawLine(QPointF(2, position), QPointF(w - 3, position))
                    painter.setPen(QColor("#64748b"))
                    if 65 <= position <= h - 55:
                        painter.drawText(QPointF(4, position - 3), f"{coordinate:g}")
        painter.setPen(QColor("#4c6179"))
        painter.drawText(w - 75, h - 10, f'{"XYZ"[axes[0]]} →  {"XYZ"[axes[1]]} ↑')
        painter.drawText(12, 39, f"Шаг сетки {step:g}")

    def draw_axis(self, painter, vp):
        p1, p2 = self.window.axis_points()
        try:
            direction = unit(sub(p2, p1))
        except ValueError:
            return
        center = tuple((p1[k] + p2[k]) / 2 for k in range(3))
        radius = max(length(sub(v, center)) for v in self.window.world) * 1.5 + 20
        endpoints = [
            tuple(center[k] + sign * radius * direction[k] for k in range(3)) + (1,)
            for sign in (-1, 1)
        ]
        a, b = [transform(vp, v) for v in endpoints]
        lo, hi = 0.0, 1.0
        for axis, sign in ((0, 1), (0, -1), (1, 1), (1, -1), (2, 1), (2, -1)):
            da, db = a[3] + sign * a[axis], b[3] + sign * b[axis]
            if da < 0 and db < 0:
                return
            if (da < 0) != (db < 0):
                t = da / (da - db)
                if da < 0:
                    lo = max(lo, t)
                else:
                    hi = min(hi, t)
        if lo > hi:
            return
        clipped = [tuple(a[k] + t * (b[k] - a[k]) for k in range(4)) for t in (lo, hi)]
        if any(v[3] <= 1e-12 for v in clipped):
            return
        points = [screen(v, self.width(), self.height()) for v in clipped]
        pen = QPen(QColor("#d0622d"), 1.5, Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.drawLine(QPointF(*points[0][:2]), QPointF(*points[1][:2]))
        for label, point in (("P1", p1), ("P2", p2)):
            v = transform(vp, (*point, 1))
            if v[3] > 1e-12 and all(-v[3] <= v[k] <= v[3] for k in range(3)):
                x, y, _ = screen(v, self.width(), self.height())
                painter.setBrush(QColor("#d0622d"))
                painter.drawEllipse(QPointF(x, y), 3, 3)
                painter.drawText(QPointF(x + 6, y - 6), label)

    def mousePressEvent(self, event):
        if self.kind == 0 and event.button() == Qt.MouseButton.LeftButton:
            self.drag = event.position()

    def mouseMoveEvent(self, event):
        if self.drag is not None:
            delta = event.position() - self.drag
            self.yaw += delta.x() * 0.4
            self.pitch = max(-89, min(89, self.pitch + delta.y() * 0.4))
            self.drag = event.position()
            self.invalidate()

    def mouseReleaseEvent(self, event):
        self.drag = None

    def wheelEvent(self, event):
        if self.kind == 0:
            self.distance = max(
                2, min(100000, self.distance * 0.88 ** (event.angleDelta().y() / 120))
            )
            self.invalidate()

    def resizeEvent(self, event):
        self.invalidate()
