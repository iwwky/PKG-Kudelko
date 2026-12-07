from math import ceil, floor, log10

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from model import EDGES, project


class View(QWidget):
    def __init__(self, window, plane):
        super().__init__()
        self.window, self.plane = window, plane
        self.center = (0, 0)
        self.zoom = 1.0
        self.setMinimumSize(240, 220)

    def scale(self):
        return max(1e-9, min(self.width(), self.height()) / 230 * self.zoom)

    def screen(self, point):
        x, y = project(point, self.plane)
        scale = self.scale()
        return QPointF(
            self.width() / 2 + (x - self.center[0]) * scale,
            self.height() / 2 - (y - self.center[1]) * scale,
        )

    def fit(self):
        points = [project(v, self.plane) for v in self.window.vertices]
        low = [min(p[k] for p in points) for k in range(2)]
        high = [max(p[k] for p in points) for k in range(2)]
        self.center = tuple((low[k] + high[k]) / 2 for k in range(2))
        base = min(self.width(), self.height()) / 230
        self.zoom = min(
            self.width() / max(high[0] - low[0], 20),
            (self.height() - 70) / max(high[1] - low[1], 20),
        ) / (base * 1.3)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#f5f7fa"))
        w, h, scale = self.width(), self.height(), self.scale()
        raw = 55 / scale
        power = 10 ** floor(log10(raw))
        step = next(v * power for v in (1, 2, 5, 10) if v * power >= raw)
        if self.plane != "3D":
            for k, extent in ((0, w), (1, h)):
                low = ceil((self.center[k] - extent / (2 * scale)) / step)
                high = floor((self.center[k] + extent / (2 * scale)) / step)
                for i in range(low, high + 1):
                    value = i * step
                    position = extent / 2 + (value - self.center[k]) * scale * (1 if k == 0 else -1)
                    painter.setPen(QColor("#dce3eb"))
                    if k == 0:
                        painter.drawLine(QPointF(position, 32), QPointF(position, h - 30))
                        if 50 < position < w - 45:
                            painter.setPen(QColor("#68788c"))
                            painter.drawText(QPointF(position + 3, h - 32), f"{value:g}")
                    else:
                        painter.drawLine(QPointF(1, position), QPointF(w - 1, position))
                        if 65 < position < h - 55:
                            painter.setPen(QColor("#68788c"))
                            painter.drawText(QPointF(4, position - 3), f"{value:g}")
        axis_size = max(w, h) / scale * 2 + max(abs(v) for v in self.center)
        for i, name in enumerate("XYZ"):
            if self.plane != "3D" and name.lower() not in self.plane.lower():
                continue
            a, b = [0.0] * 3, [0.0] * 3
            a[i], b[i] = -axis_size, axis_size
            painter.setPen(QPen(QColor("#a0afbf"), 1))
            painter.drawLine(self.screen(a), self.screen(b))
            tip = [0.0] * 3
            tip[i] = 80
            painter.setPen(QColor("#67788e"))
            painter.drawText(self.screen(tip) + QPointF(5, -5), name)
        painter.setPen(QPen(QColor("#246ba8"), 2))
        for a, b in EDGES:
            painter.drawLine(
                self.screen(self.window.vertices[a]), self.screen(self.window.vertices[b])
            )
        p1, p2 = self.window.axis_points()
        painter.setPen(QPen(QColor("#ce7c31"), 1, Qt.PenStyle.DashLine))
        painter.drawLine(self.screen(p1), self.screen(p2))
        for name, point in (("P1", p1), ("P2", p2)):
            painter.drawText(self.screen(point) + QPointF(5, -5), name)
        painter.setPen(QColor("#233a50"))
        painter.drawText(
            12, 21, "Объёмная буква К · изометрия" if self.plane == "3D" else self.plane
        )
        painter.drawText(
            12, h - 10, "Колесо — масштаб вида" if self.plane == "3D" else f"Шаг сетки: {step:g}"
        )
        if self.plane != "3D":
            painter.drawText(
                w - 85, h - 10, self.plane[1].upper() + " →  " + self.plane[2].upper() + " ↑"
            )
        painter.setPen(QColor("#c5cfdb"))
        painter.drawRect(0, 0, w - 1, h - 1)

    def wheelEvent(self, event):
        self.zoom = max(1e-9, min(100, self.zoom * 1.15 ** (event.angleDelta().y() / 120)))
        self.update()
