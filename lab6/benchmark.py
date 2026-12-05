import json
import platform
import statistics
import sys
from pathlib import Path
from time import perf_counter

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from main_window import MainWindow
from math3d import identity, multiply, rotation
from mesh import generate


def main():
    destination = (
        Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "docs/verification.json"
    )
    app = QApplication([])
    window = MainWindow()
    window.resize(1460, 930)
    window.show()

    def measure():
        rows = []
        for level in range(3):
            window.mesh = generate(0, level)
            window.matrix = identity()
            window.refresh()
            app.processEvents()
            orbit, all_views = [], []
            for _ in range(24):
                start = perf_counter()
                window.views[0].yaw += 1
                window.views[0].invalidate()
                window.views[0].repaint()
                orbit.append((perf_counter() - start) * 1000)
                start = perf_counter()
                window.matrix = multiply(rotation((0, 0, 1), 1), window.matrix)
                window.refresh()
                for view in window.views:
                    view.repaint()
                all_views.append((perf_counter() - start) * 1000)
            rows.append(
                dict(
                    level=level,
                    seed=0,
                    V=len(window.mesh.vertices),
                    F=len(window.mesh.triangles),
                    viewport=[window.views[0].width(), window.views[0].height()],
                    orbit_median_ms=statistics.median(orbit),
                    all_views_median_ms=statistics.median(all_views),
                )
            )
        result = dict(
            python=sys.version.split()[0],
            platform=platform.platform(),
            qt_platform=app.platformName(),
            frames_per_level=24,
            rows=rows,
        )
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        app.quit()

    QTimer.singleShot(300, measure)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
