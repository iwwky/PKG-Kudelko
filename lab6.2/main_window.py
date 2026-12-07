from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
    QGridLayout,
    QGroupBox,
    QLabel,
    QDoubleSpinBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QMessageBox,
    QScrollArea,
)

from math3d import identity, multiply, transform, translation, scaling, axis_rotation
from model import VERTICES
from view import View


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Лабораторная работа 6.2 · Куделко Егор · Буква К")
        self.resize(1320, 860)
        self.matrix = identity()
        self.vertices = list(VERTICES)
        root = QWidget()
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        panel = QWidget()
        controls = QVBoxLayout(panel)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(panel)
        scroll.setMinimumWidth(335)
        scroll.setMaximumWidth(370)
        layout.addWidget(scroll)
        move = self.group(controls, "Перенос")
        self.move = self.fields(move, "Δx, Δy, Δz", (20, 0, 0), -10000, 10000)
        self.button(move, "Применить перенос", self.apply_translation)
        scale = self.group(controls, "Масштабирование")
        self.factors = self.fields(scale, "Sx, Sy, Sz", (1, 1, 1), -20, 20)
        self.button(scale, "Применить масштаб", self.apply_scaling)
        rotate = self.group(controls, "Вращение вокруг оси P1P2")
        self.p1 = self.fields(rotate, "P1: x, y, z", (0, 0, 0), -10000, 10000)
        self.p2 = self.fields(rotate, "P2: x, y, z", (0, 0, 100), -10000, 10000)
        for field in self.p1 + self.p2:
            field.valueChanged.connect(self.redraw)
        rotate.addWidget(QLabel("Угол в градусах"))
        self.angle = QDoubleSpinBox()
        self.angle.setRange(-360, 360)
        self.angle.setValue(20)
        self.angle.setKeyboardTracking(False)
        rotate.addWidget(self.angle)
        self.button(rotate, "Применить поворот", self.apply_rotation)
        hint = QLabel("Операции применяются по порядку.\nСледующая операция: M ← A · M.")
        hint.setWordWrap(True)
        controls.addWidget(hint)
        controls.addWidget(QLabel("Итоговая матрица M"))
        self.table = QTableWidget(4, 4)
        self.table.horizontalHeader().hide()
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setFixedHeight(128)
        controls.addWidget(self.table)
        self.button(controls, "Сброс преобразований", self.reset)
        self.button(controls, "Вписать во все виды", self.fit)
        controls.addStretch()
        grid = QGridLayout()
        self.views = [View(self, plane) for plane in ("3D", "Oxy", "Oxz", "Oyz")]
        for i, view in enumerate(self.views):
            grid.addWidget(view, i // 2, i % 2)
        layout.addLayout(grid, 1)
        self.refresh()

    def group(self, layout, title):
        box = QGroupBox(title)
        contents = QVBoxLayout(box)
        layout.addWidget(box)
        return contents

    def fields(self, layout, label, values, low, high):
        layout.addWidget(QLabel(label))
        row = QHBoxLayout()
        fields = []
        for value in values:
            field = QDoubleSpinBox()
            field.setDecimals(3)
            field.setRange(low, high)
            field.setValue(value)
            field.setKeyboardTracking(False)
            row.addWidget(field)
            fields.append(field)
        layout.addLayout(row)
        return fields

    def values(self, fields):
        return tuple(field.value() for field in fields)

    def button(self, layout, title, action):
        button = QPushButton(title)
        button.clicked.connect(action)
        layout.addWidget(button)

    def axis_points(self):
        return self.values(self.p1), self.values(self.p2)

    def apply(self, operation):
        candidate = multiply(operation, self.matrix)
        points = [transform(candidate, v) for v in VERTICES]
        if any(abs(x) > 1e6 for point in points for x in point[:3]):
            QMessageBox.warning(
                self,
                "Преобразование",
                "Координаты вышли за рабочий диапазон ±1 000 000. Выполните сброс.",
            )
            return
        self.matrix = candidate
        self.refresh()

    def apply_translation(self):
        self.apply(translation(*self.values(self.move)))

    def apply_scaling(self):
        self.apply(scaling(*self.values(self.factors)))

    def apply_rotation(self):
        try:
            operation = axis_rotation(*self.axis_points(), self.angle.value())
        except ValueError:
            QMessageBox.warning(self, "Ось вращения", "Точки P1 и P2 должны различаться.")
            return
        self.apply(operation)

    def refresh(self):
        self.vertices = [transform(self.matrix, v) for v in VERTICES]
        for i in range(4):
            for j in range(4):
                value = self.matrix[i][j]
                item = QTableWidgetItem(f"{0 if abs(value) < 1e-12 else value:.5g}")
                item.setToolTip(f"{value:.12g}")
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(i, j, item)
        self.redraw()

    def redraw(self):
        for view in getattr(self, "views", []):
            view.update()

    def reset(self):
        self.matrix = identity()
        for view in self.views:
            view.center, view.zoom = (0, 0), 1.0
        self.refresh()

    def fit(self):
        for view in self.views:
            view.fit()
