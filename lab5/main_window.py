import json
from pathlib import Path
from time import perf_counter

import numpy as np
from PySide6.QtCore import QThread, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout,
    QHBoxLayout, QLabel, QMainWindow, QMessageBox, QPlainTextEdit,
    QPushButton, QTabWidget, QTextEdit, QVBoxLayout, QWidget,
)

from benchmark import run_benchmark
from scene_io import make_segments, read_polygons, read_segments, validate_rings, validate_window
from view import GeometryView

EXAMPLES = Path(__file__).parent / 'examples'


class BenchmarkWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)

    def run(self):
        try:
            self.completed.emit(run_benchmark())
        except Exception as error:
            self.failed.emit(str(error))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('Лаб5 Куделко — отсечение · вариант 1')
        self.resize(1200,760)
        self.view = GeometryView()
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.view.changed.connect(self.status.setText)
        self.frame_label = QLabel()
        self.frame_times = []
        self.last_frame = None
        self.view.frame.connect(self.frame_ready)
        self.tabs = QTabWidget()
        self.tabs.setFixedWidth(330)
        self.tabs.addTab(self.segment_controls(),'Отрезки')
        self.tabs.addTab(self.polygon_controls(),'Фигуры')
        self.tabs.addTab(self.stress_controls(),'Нагрузка')
        self.tabs.currentChanged.connect(self.change_tab)
        fit = QPushButton('Вписать окно')
        fit.clicked.connect(self.view.fit_window)
        legend = QLabel('Серый — исходные фигуры   Оранжевый — окно   Синий — результат')
        legend.setWordWrap(True)
        hint = QLabel('ЛКМ: перемещение фигур и окна; вершины и концы: изменение формы.\n'
                      'Колесо: масштаб. ПКМ: перемещение системы координат.')
        hint.setWordWrap(True)
        right = QVBoxLayout()
        right.addWidget(legend)
        right.addWidget(self.view,1)
        right.addWidget(self.status)
        bottom = QHBoxLayout()
        bottom.addWidget(fit)
        bottom.addWidget(self.frame_label,1)
        right.addLayout(bottom)
        right.addWidget(hint)
        layout = QHBoxLayout()
        layout.addWidget(self.tabs)
        layout.addLayout(right,1)
        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)
        self.worker = None
        self.benchmark_result = None
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.animate)
        self.animation_time = 0.
        self.view.set_lines(*read_segments(EXAMPLES/'segments.txt'))
        self.sync_window()

    def button(self, text, callback, layout):
        button = QPushButton(text)
        button.clicked.connect(callback)
        layout.addWidget(button)
        return button

    def segment_controls(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        self.method = QComboBox()
        self.method.addItems(['Сазерленд–Коэн','Лианг–Барски'])
        self.method.currentIndexChanged.connect(self.change_method)
        layout.addWidget(self.method)
        self.button('Открыть TXT',self.open_segments,layout)
        self.button('Контрольный пример',self.load_segment_example,layout)
        form = QFormLayout()
        self.window_inputs = []
        for text in ('Xmin','Ymin','Xmax','Ymax'):
            field = QDoubleSpinBox()
            field.setRange(-1e6,1e6)
            field.setDecimals(7)
            field.setSingleStep(1)
            form.addRow(text,field)
            self.window_inputs.append(field)
        layout.addLayout(form)
        self.button('Применить окно',self.apply_window,layout)
        self.button('Взять координаты с экрана',self.sync_window,layout)
        note = QLabel('TXT: число отрезков; по строке X1 Y1 X2 Y2 для каждого; '
                      'последняя строка Xmin Ymin Xmax Ymax.\n\nε = 10⁻⁷. Граница входит в окно.')
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch()
        return page

    def polygon_controls(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        label = QLabel('Уайлер–Атертон с разбиением самопересечений и обходом граничных дуг')
        label.setWordWrap(True)
        layout.addWidget(label)
        self.polygon_example = QComboBox()
        self.polygon_example.addItems(['Вогнутая фигура','Фигура с дырой','Самопересечение'])
        self.button('Загрузить пример',self.load_polygon_example,layout)
        layout.addWidget(self.polygon_example)
        self.button('Открыть JSON',self.open_polygons,layout)
        layout.addWidget(QLabel('Исходные контуры [[ [x,y], … ], …]'))
        self.subject_text = QPlainTextEdit()
        layout.addWidget(self.subject_text,1)
        layout.addWidget(QLabel('Контуры отсекателя'))
        self.clip_text = QPlainTextEdit()
        layout.addWidget(self.clip_text,1)
        self.button('Применить контуры',self.apply_polygons,layout)
        self.button('Взять контуры с экрана',self.sync_polygons,layout)
        note = QLabel('Вложенный контур задаёт дыру. Заполнение по чётности. '
                      'Касание без площади даёт пустую область.')
        note.setWordWrap(True)
        layout.addWidget(note)
        return page

    def stress_controls(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        note = QLabel('500 000 отрезков · Quadtree глубины 7 · AABB\n'
                      'Движение потока задаётся общим переносом всех отрезков. '
                      'Дерево хранится в их локальных координатах.')
        note.setWordWrap(True)
        layout.addWidget(note)
        self.button('Создать 500 000 отрезков',self.load_stress,layout)
        self.moving_window = QCheckBox('Двигать окно')
        self.moving_lines = QCheckBox('Двигать поток отрезков')
        self.moving_window.toggled.connect(self.toggle_animation)
        self.moving_lines.toggled.connect(self.toggle_animation)
        layout.addWidget(self.moving_window)
        layout.addWidget(self.moving_lines)
        self.benchmark_button = self.button('Запустить замеры',self.start_benchmark,layout)
        self.results = QTextEdit()
        self.results.setReadOnly(True)
        layout.addWidget(self.results,1)
        self.save_button = self.button('Сохранить результаты JSON',self.save_results,layout)
        self.save_button.setEnabled(False)
        return page

    def report_error(self,error):
        QMessageBox.warning(self,'Ошибка данных',str(error))

    def change_method(self,index):
        self.view.method = 'cohen' if index == 0 else 'liang'
        self.view.update()

    def load_segment_example(self):
        self.view.set_lines(*read_segments(EXAMPLES/'segments.txt'))
        self.sync_window()

    def open_segments(self):
        path,_ = QFileDialog.getOpenFileName(self,'Отрезки',str(EXAMPLES),'Текст (*.txt);;Все файлы (*)')
        if path:
            try:
                self.view.set_lines(*read_segments(path))
                self.sync_window()
            except (OSError,ValueError,MemoryError) as error:
                self.report_error(error)

    def sync_window(self):
        for field,value in zip(self.window_inputs,self.view.window):
            field.setValue(value)

    def apply_window(self):
        try:
            self.view.window = validate_window([field.value() for field in self.window_inputs])
            self.view.update()
        except ValueError as error:
            self.report_error(error)

    def load_polygon_example(self):
        name = ('concave.json','hole.json','self_intersection.json')[self.polygon_example.currentIndex()]
        self.view.set_polygons(*read_polygons(EXAMPLES/name))
        self.sync_polygons()

    def sync_polygons(self):
        for editor,rings in ((self.subject_text,self.view.subject),(self.clip_text,self.view.clip)):
            editor.setPlainText(json.dumps(rings,ensure_ascii=False))

    def open_polygons(self):
        path,_ = QFileDialog.getOpenFileName(self,'Многоугольники',str(EXAMPLES),'JSON (*.json)')
        if path:
            try:
                self.view.set_polygons(*read_polygons(path))
                self.sync_polygons()
            except (OSError,ValueError,KeyError,TypeError,ArithmeticError) as error:
                self.report_error(error)

    def apply_polygons(self):
        try:
            subject = validate_rings(json.loads(self.subject_text.toPlainText()))
            clip = validate_rings(json.loads(self.clip_text.toPlainText()))
            self.view.set_polygons(subject,clip)
        except (ValueError,TypeError,ArithmeticError) as error:
            self.report_error(error)

    def change_tab(self,index):
        self.timer.stop()
        self.moving_window.setChecked(False)
        self.moving_lines.setChecked(False)
        if index == 1:
            if self.view.subject:
                self.view.mode = 'polygons'
                self.view.fit_window()
            else:
                self.load_polygon_example()
        else:
            self.view.mode = 'segments'
            self.view.method = 'cohen' if index == 0 and self.method.currentIndex() == 0 else 'liang'
            if index == 0 and len(self.view.lines) > 10000:
                self.load_segment_example()
            self.view.fit_window()

    def load_stress(self):
        self.view.set_lines(make_segments(),(-100,-80,100,80))
        self.view.method = 'liang'
        self.animation_time = 0.
        self.frame_times.clear()
        self.last_frame = None
        self.sync_window()

    def toggle_animation(self):
        if self.moving_window.isChecked() or self.moving_lines.isChecked():
            if len(self.view.lines) != 500000:
                self.load_stress()
            self.animation_started = perf_counter()
            self.animation_origin = self.view.window.copy()
            self.offset_origin = self.view.offset.copy()
            self.frame_times.clear()
            self.last_frame = None
            self.timer.start()
        else:
            self.timer.stop()

    def animate(self):
        elapsed = perf_counter()-self.animation_started
        shift = np.array([40*np.sin(elapsed*0.8),25*np.sin(elapsed*0.6)])
        if self.moving_window.isChecked():
            self.view.window = self.animation_origin+np.tile(shift,2)
        if self.moving_lines.isChecked():
            self.view.offset = self.offset_origin+np.array([elapsed*8,elapsed*3])
        self.view.update()

    def frame_ready(self,paint_ms):
        now = perf_counter()
        if self.timer.isActive() and self.last_frame is not None:
            self.frame_times.append((now-self.last_frame)*1000)
            self.frame_times = self.frame_times[-240:]
        self.last_frame = now
        message = f'Расчёт и отрисовка: {paint_ms:.1f} мс'
        if len(self.frame_times) >= 10:
            message += f' · кадров/с: {1000/np.mean(self.frame_times):.1f}'
        self.frame_label.setText(message)

    def start_benchmark(self):
        self.timer.stop()
        self.moving_window.setChecked(False)
        self.moving_lines.setChecked(False)
        self.benchmark_button.setEnabled(False)
        self.results.setPlainText('Выполняются замеры на 500 000 отрезков…')
        self.worker = BenchmarkWorker(self)
        self.worker.completed.connect(self.benchmark_finished)
        self.worker.failed.connect(self.benchmark_failed)
        self.worker.start()

    def benchmark_failed(self,message):
        self.results.setPlainText(message)
        self.benchmark_button.setEnabled(True)

    def benchmark_finished(self,result):
        self.benchmark_result = result
        c = result['comparison']
        text = [f"500 000 отрезков, видимых {c['visible']}.",
                f"Сазерленд–Коэн: {c['cohen_ms']:.1f} мс; × {c['cohen_multiplications']}; ÷ {c['cohen_divisions']}.",
                f"Лианг–Барски: {c['liang_ms']:.1f} мс; × {c['liang_multiplications']}; ÷ {c['liang_divisions']}.",
                'Замеры полного набора, без AABB; Лианг–Барски векторизован NumPy.',
                'Далее: поиск Quadtree + отсечение, без рисования.']
        for row in result['rows']:
            text.append(f"Плотность {row['density']:g}; глубина {row['depth']}: {row['median_ms']:.2f} мс; p95 {row['p95_ms']:.2f} мс")
        self.results.setPlainText('\n'.join(text))
        self.benchmark_button.setEnabled(True)
        self.save_button.setEnabled(True)

    def save_results(self):
        path,_ = QFileDialog.getSaveFileName(self,'Результаты','benchmark.json','JSON (*.json)')
        if path:
            try:
                Path(path).write_text(json.dumps(self.benchmark_result,ensure_ascii=False,indent=2),encoding='utf-8')
            except OSError as error:
                self.report_error(error)

    def closeEvent(self,event):
        self.timer.stop()
        if self.worker is not None and self.worker.isRunning():
            QMessageBox.information(self,'Замер выполняется','Дождитесь окончания замера перед закрытием.')
            event.ignore()
        else:
            event.accept()
