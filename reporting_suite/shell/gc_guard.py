"""Run Python's cyclic garbage collector on the GUI thread only.

Left to itself, the collector runs on whichever thread happens to allocate when a
threshold is crossed: a worker, a home-refresh thread, an asyncio executor. If it
frees a Qt object there, Qt crashes with an access violation. install() switches
automatic collection off and lets a GUI-thread timer do the same work every
500 ms, collecting the highest generation that is over its threshold (the
standard PySide pattern). Reference counting is unaffected; only the cycle
collector moves.
"""
from __future__ import annotations

import gc

from PySide6.QtCore import QObject, QTimer

INTERVAL_MS = 500


class GcGuard(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.timer = QTimer(self)
        self.timer.setInterval(INTERVAL_MS)
        self.timer.timeout.connect(self._tick)

    def start(self) -> None:
        gc.disable()
        self.timer.start()

    def _tick(self) -> int | None:
        """Collect the highest generation whose count exceeds its threshold."""
        counts = gc.get_count()
        thresholds = gc.get_threshold()
        for gen in (2, 1, 0):
            if gen < len(counts) and gen < len(thresholds) \
                    and thresholds[gen] and counts[gen] > thresholds[gen]:
                gc.collect(gen)
                return gen
        return None


def install(app) -> GcGuard:
    """Disable automatic GC and start the GUI-thread collector. Idempotent per app."""
    guard = getattr(app, "_suite_gc_guard", None)
    if guard is None:
        guard = GcGuard(app)
        app._suite_gc_guard = guard
    guard.start()
    return guard
