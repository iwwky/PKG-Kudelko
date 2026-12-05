from math import radians, tan, atan, sin

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QDoubleSpinBox,
    QLineEdit,
    QGroupBox,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QCheckBox,
    QMessageBox,
    QHeaderView,
    QTabWidget,
)

from math3d import (
    identity,
    multiply,
    translation,
    scaling,
    rotation,
    axis_rotation,
    determinant,
    sub,
    length,
)
from mesh import generate
from renderer import prepare_surfaces
from view import Viewport


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Лабораторная работа 6 · Куделко Егор · 10А")
        self.resize(1460, 930)
        self.matrix = identity()
        self.mesh = generate(42)
        self.world, self.center, self.area = self.mesh.checksum(self.matrix)
        self.mirrored = False
        self.light_value = (180, -200, 250)
        root = QWidget()
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        sidebar = QWidget()
        sidebar.setMinimumWidth(350)
        sidebar.setMaximumWidth(390)
        controls = QVBoxLayout(sidebar)
        tabs = QTabWidget()
        controls.addWidget(tabs, 1)
        pages = []
        for title in ("Модель", "Преобразования", "Камера"):
            page = QWidget()
            page_layout = QVBoxLayout(page)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(page)
            tabs.addTab(scroll, title)
            pages.append(page_layout)
        layout.addWidget(sidebar)
        scene = QWidget()
        grid = QGridLayout(scene)
        grid.setContentsMargins(0, 0, 0, 0)
        self.views = [Viewport(self, i) for i in range(4)]
        for i, view in enumerate(self.views):
            grid.addWidget(view, i // 2, i % 2)
        layout.addWidget(scene, 1)
        model = self.group(pages[0], "Процедурная деталь")
        self.seed = QLineEdit("42")
        start_hint = QLabel(
            "1. Сгенерируйте деталь. 2. Облетайте её мышью.\n3. Меняйте преобразования и свет на соседних вкладках."
        )
        start_hint.setWordWrap(True)
        model.addWidget(start_hint)
        model.addWidget(QLabel("Seed — целое число"))
        model.addWidget(self.seed)
        self.detail = QSpinBox()
        self.detail.setRange(0, 2)
        model.addWidget(QLabel("Уровень разбиения треугольников 0–2"))
        model.addWidget(self.detail)
        self.button(model, "Сгенерировать", self.regenerate)
        self.parameters = QLabel()
        self.parameters.setWordWrap(True)
        model.addWidget(self.parameters)
        self.culling = QCheckBox("Отсечение нелицевых граней")
        self.culling.setChecked(True)
        self.culling.toggled.connect(self.redraw)
        model.addWidget(self.culling)
        self.show_axis = QCheckBox("Показать ось P1P2")
        self.show_axis.setChecked(True)
        self.show_axis.toggled.connect(self.redraw)
        model.addWidget(self.show_axis)
        actions = self.group(pages[1], "Преобразования в мировой системе")
        hint = QLabel("Каждая операция: M ← A · M.\nПоля задают величину следующего шага.")
        hint.setWordWrap(True)
        actions.addWidget(hint)
        self.move = self.vector(actions, "Перенос Δx Δy Δz", (20, 0, 0), -10000, 10000)
        self.button(
            actions, "Применить перенос", lambda: self.apply(translation(*self.values(self.move)))
        )
        self.scale = self.vector(actions, "Масштаб Sx Sy Sz", (1, 1, 1), -20, 20)
        self.button(actions, "Применить масштаб", self.apply_scale)
        self.angles = self.vector(actions, "Углы Ox Oy Oz в градусах", (0, 0, 20), -360, 360)
        self.button(actions, "Применить Rx затем Ry затем Rz", self.apply_rotation)
        self.p1 = self.vector(actions, "P1 оси в мировых координатах", (-40, 0, 0), -10000, 10000)
        self.p2 = self.vector(actions, "P2 оси в мировых координатах", (40, 30, 100), -10000, 10000)
        for field in self.p1 + self.p2:
            field.valueChanged.connect(self.redraw)
        self.axis_angle = self.number(-360, 360, 20)
        actions.addWidget(QLabel("Угол вокруг P1P2 в градусах"))
        actions.addWidget(self.axis_angle)
        self.button(actions, "Повернуть вокруг P1P2", self.apply_axis)
        self.button(actions, "Сброс преобразований", self.reset)
        camera = self.group(pages[2], "Камера и освещение")
        self.fov = self.number(15, 120, 50)
        self.near = self.number(0.01, 100000, 1)
        self.far = self.number(0.02, 1000000, 5000)
        for title, field in (("FOV в градусах", self.fov), ("Near", self.near), ("Far", self.far)):
            camera.addWidget(QLabel(title))
            camera.addWidget(field)
            field.valueChanged.connect(self.camera_changed)
        self.light = self.vector(camera, "Точечный свет X Y Z", self.light_value, -10000, 10000)
        for field in self.light:
            field.valueChanged.connect(self.light_changed)
        self.button(camera, "Вписать камеру", self.fit_camera)
        self.button(camera, "Восстановить камеру и свет", self.reset_camera)
        diagnostics = self.group(controls, "Диагностика и контроль вычислений")
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        diagnostics.addWidget(self.info)
        diagnostics.addWidget(QLabel("Результирующая матрица M 4×4"))
        self.table = QTableWidget(4, 4)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().hide()
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setFixedHeight(132)
        diagnostics.addWidget(self.table)
        for page_layout in pages:
            page_layout.addStretch()
        self.refresh()
        self.fit_camera()

    def group(self, parent, title):
        box = QGroupBox(title)
        layout = QVBoxLayout(box)
        parent.addWidget(box)
        return layout

    def number(self, minimum, maximum, value):
        field = QDoubleSpinBox()
        field.setRange(minimum, maximum)
        field.setDecimals(3)
        field.setValue(value)
        field.setKeyboardTracking(False)
        return field

    def vector(self, parent, title, values, minimum, maximum):
        parent.addWidget(QLabel(title))
        row = QHBoxLayout()
        fields = [self.number(minimum, maximum, value) for value in values]
        for field in fields:
            row.addWidget(field)
        parent.addLayout(row)
        return fields

    def values(self, fields):
        return tuple(field.value() for field in fields)

    def button(self, parent, title, callback):
        button = QPushButton(title)
        button.clicked.connect(callback)
        parent.addWidget(button)
        return button

    def axis_points(self):
        return self.values(self.p1), self.values(self.p2)

    def regenerate(self):
        try:
            text = self.seed.text().strip()
            if len(text) > 100:
                raise ValueError("Seed должен содержать не более 100 символов")
            if not text.lstrip("+-").isdecimal() or text.count("+") + text.count("-") > 1:
                raise ValueError("Введите целое число, например 42 или -7.")
            seed = int(text)
            mesh = generate(seed, self.detail.value())
        except ValueError as error:
            QMessageBox.warning(self, "Ошибка генерации", str(error))
            return
        self.mesh = mesh
        self.matrix = identity()
        self.refresh()
        self.fit_camera()

    def apply(self, operation):
        candidate = multiply(operation, self.matrix)
        size = max(abs(v) for row in candidate for v in row)
        if abs(determinant(candidate)) < 1e-9 or size > 1e7:
            QMessageBox.warning(
                self,
                "Преобразование",
                "Преобразование вырождает модель или выходит за рабочий диапазон. Выполните сброс.",
            )
            return
        self.matrix = candidate
        self.refresh()

    def apply_scale(self):
        if any(abs(x) < 1e-6 for x in self.values(self.scale)):
            QMessageBox.warning(
                self,
                "Масштабирование",
                "Нулевой масштаб превращает тело в плоскость. Задайте ненулевые коэффициенты.",
            )
            return
        self.apply(scaling(*self.values(self.scale)))

    def apply_rotation(self):
        x, y, z = self.values(self.angles)
        self.apply(
            multiply(
                rotation((0, 0, 1), z), multiply(rotation((0, 1, 0), y), rotation((1, 0, 0), x))
            )
        )

    def apply_axis(self):
        try:
            operation = axis_rotation(*self.axis_points(), self.axis_angle.value())
        except ValueError:
            QMessageBox.warning(self, "Ось вращения", "Точки P1 и P2 должны различаться.")
            return
        self.apply(operation)

    def reset(self):
        self.matrix = identity()
        self.refresh()

    def refresh(self):
        self.world, self.center, self.area = self.mesh.checksum(self.matrix)
        self.mirrored = determinant(self.matrix) < 0
        self.surfaces = prepare_surfaces(
            self.world, self.mesh.triangles, self.light_value, self.mirrored
        )
        minimum = tuple(min(v[k] for v in self.world) for k in range(3))
        maximum = tuple(max(v[k] for v in self.world) for k in range(3))
        self.bounds_center = tuple((minimum[k] + maximum[k]) / 2 for k in range(3))
        self.extents = sub(maximum, minimum)
        self.radius = max(length(sub(v, self.bounds_center)) for v in self.world)
        if getattr(self, "diagnosed_mesh", None) is not self.mesh:
            self.topology = self.mesh.diagnose()
            self.diagnosed_mesh = self.mesh
        d = self.topology
        p = self.mesh.params
        self.parameters.setText(
            f'N = {p["N"]} · M = {p["M"]}\nRout = 100 · Rin = {p["R_in"]:.2f} · r = {p["r_hole"]:.2f}\nСдвиг ({p["dx"]:.2f}; {p["dy"]:.2f})\nH = {p["H"]:.2f} · α = {p["twist"]:.2f}° · k = {p["taper"]:.3f}'
        )
        valid = (
            d["euler"] == d["bad_edges"] == d["bad_winding"] == d["degenerate"] == 0
            and d["connected"]
            and d["unique"]
        )
        self.info.setText(
            f'V = {d["V"]} · E = {d["E"]} · F = {d["F"]}\nV − E + F = {d["euler"]} · {"Сетка корректна" if valid else "Ошибка сетки"}\nРёбра ≠ 2 граней: {d["bad_edges"]}\nОшибки обхода: {d["bad_winding"]} · Вырождения: {d["degenerate"]}\nСвязность: {"да" if d["connected"] else "нет"} · Уникальность: {"да" if d["unique"] else "нет"}\nЦентр вершин: ({self.center[0]:.3f}; {self.center[1]:.3f}; {self.center[2]:.3f})\nПлощадь: {self.area:.3f}\ndet M = {determinant(self.matrix):.4g}'
        )
        for i in range(4):
            for j in range(4):
                item = QTableWidgetItem(f"{self.matrix[i][j]:.4g}")
                item.setToolTip(f"{self.matrix[i][j]:.12g}")
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(i, j, item)
        self.redraw()

    def redraw(self):
        for view in self.views:
            view.invalidate()

    def camera_changed(self):
        if self.far.value() <= self.near.value():
            self.far.setValue(self.near.value() + 1)
        self.redraw()

    def light_changed(self):
        self.light_value = self.values(self.light)
        self.surfaces = prepare_surfaces(
            self.world, self.mesh.triangles, self.light_value, self.mirrored
        )
        self.redraw()

    def fit_camera(self):
        view = self.views[0]
        aspect = max(view.width(), 1) / max(view.height(), 1)
        vertical = radians(self.fov.value()) / 2
        horizontal = atan(tan(vertical) * aspect)
        view.distance = max(5, 1.12 * self.radius / sin(min(vertical, horizontal)))
        self.redraw()

    def reset_camera(self):
        self.views[0].yaw, self.views[0].pitch = 45.0, 28.0
        self.fov.setValue(50)
        self.near.setValue(1)
        self.far.setValue(5000)
        for field, value in zip(self.light, (180, -200, 250)):
            field.setValue(value)
        self.fit_camera()
