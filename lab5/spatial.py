import numpy as np

from clipping import EPS


class Quadtree:
    def __init__(self, lines, depth=7, capacity=128):
        self.lines = np.asarray(lines, dtype=float).reshape(-1, 4)
        self.low = np.minimum(self.lines[:, :2], self.lines[:, 2:])
        self.high = np.maximum(self.lines[:, :2], self.lines[:, 2:])
        self.depth = depth
        self.capacity = capacity
        self.nodes = 0
        if len(self.lines):
            bounds = (*self.low.min(axis=0), *self.high.max(axis=0))
            self.root = self.build(np.arange(len(self.lines)), bounds, 0)
        else:
            self.root = None

    def build(self, ids, bounds, level):
        self.nodes += 1
        left, bottom, right, top = bounds
        if level >= self.depth or len(ids) <= self.capacity or max(right-left, top-bottom) <= EPS:
            return bounds, ids, []
        mx, my = (left + right) / 2, (bottom + top) / 2
        children = []
        remaining = np.ones(len(ids), dtype=bool)
        boxes = ((left, bottom, mx, my), (mx, bottom, right, my),
                 (left, my, mx, top), (mx, my, right, top))
        for box in boxes:
            x0, y0, x1, y1 = box
            fits = (remaining & (self.low[ids, 0] >= x0) & (self.low[ids, 1] >= y0)
                    & (self.high[ids, 0] <= x1) & (self.high[ids, 1] <= y1))
            if np.any(fits):
                children.append(self.build(ids[fits], box, level + 1))
                remaining[fits] = False
        return bounds, ids[remaining], children

    def query(self, window):
        found = []
        visited = 0
        left, bottom, right, top = window

        def visit(node):
            nonlocal visited
            if node is None:
                return
            visited += 1
            bounds, ids, children = node
            x0, y0, x1, y1 = bounds
            if x1 < left - EPS or x0 > right + EPS or y1 < bottom - EPS or y0 > top + EPS:
                return
            if len(ids):
                keep = ((self.high[ids, 0] >= left - EPS) & (self.low[ids, 0] <= right + EPS)
                        & (self.high[ids, 1] >= bottom - EPS) & (self.low[ids, 1] <= top + EPS))
                found.append(ids[keep])
            for child in children:
                visit(child)

        visit(self.root)
        return (np.concatenate(found) if found else np.empty(0, dtype=int)), visited
