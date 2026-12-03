from math import ceil, floor, log10
from time import perf_counter

import numpy as np
from PySide6.QtCore import QLineF, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from clipping import EPS, Operations, cohen_sutherland, liang_barsky
from polygons import contains, weiler_atherton
from spatial import Quadtree


class GeometryView(QWidget):
    changed = Signal(str)
    frame = Signal(float)

    def __init__(self):
        super().__init__()
        self.setMinimumSize(500, 400)
        self.setMouseTracking(True)
        self.lines = np.empty((0, 4))
        self.window = np.array([-7., -5., 7., 5.])
        self.subject = []
        self.clip = []
        self.mode = 'segments'
        self.method = 'cohen'
        self.center = np.zeros(2)
        self.scale = 25.
        self.tree = Quadtree(self.lines)
        self.drag = None
        self.last_position = None
        self.visible_ids = np.empty(0, dtype=int)
        self.offset = np.zeros(2)
        self.error = None

    def set_lines(self, lines, window):
        tree = Quadtree(lines)
        self.lines = np.asarray(lines, dtype=float).copy()
        self.tree = tree
        self.offset[:] = 0
        self.window = np.asarray(window, dtype=float).copy()
        self.mode = 'segments'
        self.error = None
        self.fit_window()

    def set_polygons(self, subject, clip):
        result = weiler_atherton(subject, clip)
        self.subject, self.clip = subject, clip
        self.result = result
        self.mode = 'polygons'
        self.error = None
        self.fit_window()

    def fit_window(self):
        if self.mode == 'segments':
            x0, y0, x1, y1 = self.window
        else:
            points = np.array([p for ring in self.subject + self.clip for p in ring])
            x0, y0 = points.min(axis=0)
            x1, y1 = points.max(axis=0)
        self.center = np.array([(x0+x1)/2, (y0+y1)/2])
        self.scale = min((self.width()-100)/max(x1-x0, 1), (self.height()-100)/max(y1-y0, 1)) / 1.3
        self.scale = float(np.clip(self.scale, 1e-4, 1e5))
        self.update()

    def screen(self, point):
        return QPointF(self.width()/2 + (point[0]-self.center[0])*self.scale,
                       self.height()/2 - (point[1]-self.center[1])*self.scale)

    def world(self, point):
        return np.array([self.center[0]+(point.x()-self.width()/2)/self.scale,
                         self.center[1]-(point.y()-self.height()/2)/self.scale])

    def bounds(self):
        a = self.world(QPointF(0, self.height()))
        b = self.world(QPointF(self.width(), 0))
        return np.r_[a, b]

    def shifted_window(self, bounds):
        return np.asarray(bounds) - np.tile(self.offset, 2)

    def path(self, rings):
        path = QPainterPath()
        path.setFillRule(Qt.FillRule.OddEvenFill)
        for ring in rings:
            if ring:
                path.moveTo(self.screen(ring[0]))
                for point in ring[1:]:
                    path.lineTo(self.screen(point))
                path.closeSubpath()
        return path

    def draw_lines(self, painter, lines, color, width):
        painter.setPen(QPen(QColor(color), width))
        batch = [QLineF(self.screen(a), self.screen(b)) for a, b in np.asarray(lines).reshape(-1, 2, 2)]
        if batch:
            painter.drawLines(batch)
        if len(lines) <= 100:
            painter.setBrush(QColor(color))
            for x1, y1, x2, y2 in lines:
                if max(abs(x1-x2), abs(y1-y2)) <= EPS:
                    painter.drawEllipse(self.screen((x1,y1)), 3, 3)

    def draw_grid(self, painter):
        x0, y0, x1, y1 = self.bounds()
        raw = 70 / self.scale
        power = 10 ** floor(log10(max(raw, EPS)))
        step = next(k * power for k in (1, 2, 5, 10) if k*power >= raw)
        painter.setPen(QPen(QColor('#e4e7eb'), 1))
        xs = np.arange(ceil(x0/step), floor(x1/step)+1) * step
        ys = np.arange(ceil(y0/step), floor(y1/step)+1) * step
        for x in xs:
            painter.drawLine(self.screen((x,y0)), self.screen((x,y1)))
        for y in ys:
            painter.drawLine(self.screen((x0,y)), self.screen((x1,y)))
        painter.setPen(QPen(QColor('#89929e'), 1))
        painter.drawLine(self.screen((0,y0)), self.screen((0,y1)))
        painter.drawLine(self.screen((x0,0)), self.screen((x1,0)))
        painter.setPen(QColor('#5d6570'))
        label_y = min(self.height()-8, max(16., self.screen((0,0)).y()+16))
        label_x = min(self.width()-75, max(4., self.screen((0,0)).x()+5))
        for x in xs:
            painter.drawText(QPointF(self.screen((x,0)).x()+3,label_y), f'{x:g}')
        for y in ys:
            if abs(y) <= EPS:
                continue
            painter.drawText(QPointF(label_x,self.screen((0,y)).y()-4),f'{y:g}')
        painter.drawText(self.width()-20, int(label_y), 'X')
        painter.drawText(int(label_x), 15, 'Y')

    def paintEvent(self, event):
        started = perf_counter()
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor('white'))
        self.draw_grid(painter)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, len(self.lines) < 10000 or self.mode == 'polygons')
        try:
            if self.mode == 'segments':
                self.visible_ids, _ = self.tree.query(self.shifted_window(self.bounds()))
                original = self.lines[self.visible_ids] + np.tile(self.offset,2)
                self.draw_lines(painter, original, '#9aa4b1', 1)
                ids, visited = self.tree.query(self.shifted_window(self.window))
                source = self.lines[ids] + np.tile(self.offset,2)
                operations = Operations()
                if self.method == 'cohen':
                    clipped = [value for line in source
                               if (value := cohen_sutherland(line,self.window,operations)) is not None]
                    clipped = np.asarray(clipped).reshape(-1,4)
                else:
                    clipped, _, operations = liang_barsky(source,self.window)
                x0,y0,x1,y1 = self.window
                painter.setPen(QPen(QColor('#d08420'), 2))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRect(QRectF(self.screen((x0,y1)), self.screen((x1,y0))))
                self.draw_lines(painter,clipped,'#1568c4',2)
                painter.setPen(QPen(QColor('#d08420'), 1.5, Qt.PenStyle.DashLine))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRect(QRectF(self.screen((x0,y1)), self.screen((x1,y0))))
                status = (f'Всего {len(self.lines):,} · кандидатов {len(ids):,} · видимых {len(clipped):,}'
                          f' · узлов {visited} · × {operations.multiplications:,} · ÷ {operations.divisions:,}')
            else:
                painter.setPen(QPen(QColor('#9aa4b1'),1.5))
                painter.setBrush(QColor(150,160,175,25))
                painter.drawPath(self.path(self.subject))
                painter.setPen(QPen(QColor('#d08420'),2))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawPath(self.path(self.clip))
                painter.setPen(QPen(QColor('#1568c4'),2))
                painter.setBrush(QColor(21,104,196,65))
                painter.drawPath(self.path(self.result))
                for rings,color in ((self.subject,'#7b8795'),(self.clip,'#d08420')):
                    painter.setBrush(QColor(color))
                    painter.setPen(QPen(QColor(color),1))
                    for ring in rings:
                        for point in ring:
                            painter.drawEllipse(self.screen(point),3,3)
                status = self.error or f'Контуров результата: {len(self.result)} · заполнение по правилу чётности'
            self.changed.emit(status)
        except (ArithmeticError, ValueError) as error:
            self.error = str(error)
            self.changed.emit(str(error))
        painter.end()
        self.frame.emit((perf_counter()-started)*1000)

    def mousePressEvent(self,event):
        self.last_position = self.world(event.position())
        if event.button() == Qt.MouseButton.RightButton:
            self.drag = ('pan',)
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        point = self.last_position
        tolerance = 8/self.scale
        if self.mode == 'polygons':
            for name,rings in (('clip',self.clip),('subject',self.subject)):
                for i,ring in enumerate(rings):
                    for j,p in enumerate(ring):
                        if np.linalg.norm(point-p) <= tolerance:
                            self.drag = ('vertex',name,i,j)
                            return
            if contains(point,self.clip):
                self.drag = ('polygon','clip')
            elif contains(point,self.subject):
                self.drag = ('polygon','subject')
            return
        x0,y0,x1,y1 = self.window
        for i,corner in enumerate(((x0,y0),(x1,y0),(x1,y1),(x0,y1))):
            if np.linalg.norm(point-corner) <= tolerance:
                self.drag = ('corner',i)
                return
        if len(self.visible_ids):
            source = self.lines[self.visible_ids].reshape(-1,2,2)+self.offset
            distances = np.linalg.norm(source-point,axis=2)
            i,j = np.unravel_index(distances.argmin(),distances.shape)
            if distances[i,j] <= tolerance:
                self.drag = ('endpoint',int(self.visible_ids[i]),int(j))
                return
            delta = source[:,1]-source[:,0]
            squared = np.sum(delta*delta,axis=1)
            t = np.divide(np.sum((point-source[:,0])*delta,axis=1),squared,
                          out=np.zeros(len(source)),where=squared>EPS*EPS)
            nearest = source[:,0]+delta*np.clip(t,0,1)[:,None]
            distances = np.linalg.norm(nearest-point,axis=1)
            i = distances.argmin()
            if distances[i] <= tolerance:
                self.drag = ('line',int(self.visible_ids[i]))
                return
        if x0-EPS <= point[0] <= x1+EPS and y0-EPS <= point[1] <= y1+EPS:
            self.drag = ('window',)

    def mouseMoveEvent(self,event):
        if not self.drag:
            return
        point = self.world(event.position())
        delta = point-self.last_position
        kind = self.drag[0]
        if kind == 'pan':
            self.center -= delta
            self.last_position = self.world(event.position())
            self.update()
            return
        self.last_position = point
        if kind == 'window':
            self.window += np.tile(delta,2)
        elif kind == 'corner':
            i = self.drag[1]
            x_index = 0 if i in (0,3) else 2
            y_index = 1 if i in (0,1) else 3
            candidate = self.window.copy()
            candidate[x_index],candidate[y_index] = point
            if candidate[2]-candidate[0]>EPS and candidate[3]-candidate[1]>EPS:
                self.window = candidate
        elif kind in ('line','endpoint'):
            index = self.drag[1]
            if kind == 'line':
                self.lines[index] += np.tile(delta,2)
            else:
                j = self.drag[2]*2
                self.lines[index,j:j+2] = point-self.offset
            self.tree = Quadtree(self.lines)
        else:
            rings = getattr(self,self.drag[1])
            if kind == 'vertex':
                rings[self.drag[2]][self.drag[3]] = point.tolist()
            else:
                for ring in rings:
                    for j,p in enumerate(ring):
                        ring[j] = (np.asarray(p)+delta).tolist()
            try:
                self.result = weiler_atherton(self.subject,self.clip)
                self.error = None
            except ArithmeticError as error:
                self.result = []
                self.error = str(error)
        self.update()

    def mouseReleaseEvent(self,event):
        self.drag = None

    def wheelEvent(self,event):
        before = self.world(event.position())
        self.scale = float(np.clip(self.scale*1.2**(event.angleDelta().y()/120),1e-4,1e5))
        after = self.world(event.position())
        self.center += before-after
        self.update()
