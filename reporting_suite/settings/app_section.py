"""Presentation helpers for an app's settings widget shown in the Settings tab.

The Settings tab is one long scroll area. An app page that brings its own scroll
area (most do, for their own tab) would otherwise collapse to a few pixels
inside it. Here each inner scroll area grows to its content, so only the
Settings tab scrolls. The widget itself is not changed in any other way.
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QAbstractScrollArea, QLabel, QScrollArea, QWidget


class _Fit(QObject):
    def __init__(self, area: QScrollArea):
        super().__init__(area)
        self._area = area
        self._busy = False

    def fit(self) -> None:
        content = self._area.widget()
        if content is None or self._busy:
            return
        self._busy = True
        try:
            width = self._area.viewport().width()
            lay = content.layout()
            if lay is not None and lay.hasHeightForWidth() and width > 50:
                h = lay.totalHeightForWidth(width)
            else:
                h = content.sizeHint().height()
            h += 2 * self._area.frameWidth()
            if self._area.minimumHeight() != h or self._area.maximumHeight() != h:
                self._area.setFixedHeight(h)
        finally:
            self._busy = False

    def eventFilter(self, obj, event):  # noqa: N802 - Qt API
        if event.type() in (QEvent.LayoutRequest, QEvent.Resize, QEvent.Show):
            self.fit()
        return False


def unnest_scrolls(root: QWidget) -> QWidget:
    """Make every QScrollArea in `root` (and `root` itself) exactly as tall as its content."""
    areas = list(root.findChildren(QScrollArea))
    if isinstance(root, QScrollArea):
        areas.insert(0, root)
    for area in areas:
        if area.widget() is None:
            continue
        area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setSizeAdjustPolicy(QAbstractScrollArea.AdjustIgnored)
        fit = _Fit(area)
        area.widget().installEventFilter(fit)
        area.viewport().installEventFilter(fit)
        fit.fit()
    return root


def note(text: str) -> QLabel:
    """A muted line above an app's settings in the Settings tab."""
    from reporting_suite.shell.theme import PALETTE
    lab = QLabel(text)
    lab.setWordWrap(True)
    lab.setStyleSheet(f"color: {PALETTE['muted']};")
    return lab


class SubTabs(QWidget):
    """Sub-tabs for an app section: a tab bar over pages, as tall as the current page.

    A QTabWidget (or QStackedWidget) sizes itself to its tallest page, so a short
    page (WTR's Email) would sit above a long empty space sized for a long one
    (WTR's Rules). Here the pages share one box layout and only the current one is
    visible, and a box layout skips hidden widgets."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        from PySide6.QtWidgets import QTabBar, QVBoxLayout
        self.bar = QTabBar()
        self.bar.setDrawBase(False)
        self._pages: list[QWidget] = []
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(0)
        self._lay.addWidget(self.bar, 0, Qt.AlignLeft)
        self.bar.currentChanged.connect(self.setCurrentIndex)

    def addTab(self, page: QWidget, title: str) -> int:  # noqa: N802 - Qt naming
        self._pages.append(page)
        self._lay.addWidget(page)
        index = self.bar.addTab(title)
        self.setCurrentIndex(self.bar.currentIndex())
        return index

    def count(self) -> int:
        return len(self._pages)

    def widget(self, index: int) -> QWidget:
        return self._pages[index]

    def tabText(self, index: int) -> str:  # noqa: N802 - Qt naming
        return self.bar.tabText(index)

    def currentIndex(self) -> int:  # noqa: N802 - Qt naming
        return self.bar.currentIndex()

    def setCurrentIndex(self, index: int) -> None:  # noqa: N802 - Qt naming
        if self.bar.currentIndex() != index:
            self.bar.setCurrentIndex(index)
        for k, page in enumerate(self._pages):
            page.setVisible(k == index)
