"""The suite's main window: header, tab widget, footer."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QMainWindow, QMessageBox, QTabWidget, QVBoxLayout, QWidget

from reporting_suite.shell.footer import Footer
from reporting_suite.shell.header import Header
from reporting_suite.shell.home_tab import HomeTab
from reporting_suite.shell.theme import PALETTE

APP_TABS = ["Incident Reports", "Resource Matrix", "Weekly Time Ledger", "Report Downloader"]


def _placeholder(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setAlignment(Qt.AlignCenter)
    lab.setStyleSheet(f"color: {PALETTE['muted']}; font-size: 11pt;")
    return lab


class SuiteWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        from reporting_suite import PRODUCT_NAME, SUITE_VERSION
        self.setWindowTitle(f"{PRODUCT_NAME} v{SUITE_VERSION}")
        self.resize(1440, 900)
        root = QWidget()
        lay = QVBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.header = Header()
        self.help_button = self.header.help_button
        self.about_button = self.header.about_button
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.home = HomeTab()
        self.tabs.addTab(self.home, "Home")
        for name in APP_TABS:
            self.tabs.addTab(_placeholder(f"{name} is loading…"), name)
        self.settings_placeholder = _placeholder("Settings")
        self.tabs.addTab(self.settings_placeholder, "Settings")
        self.footer = Footer()
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(16, 12, 16, 8)
        bl.addWidget(self.tabs)
        lay.addWidget(self.header)
        lay.addWidget(body, 1)
        lay.addWidget(self.footer)
        self.setCentralWidget(root)

    def set_app_widget(self, name, widget):
        i = [self.tabs.tabText(k) for k in range(self.tabs.count())].index(name)
        old = self.tabs.widget(i)
        was_current = self.tabs.currentIndex() == i
        self.tabs.removeTab(i)
        self.tabs.insertTab(i, widget, name)
        if was_current:
            self.tabs.setCurrentIndex(i)
        old.deleteLater()

    def attach_report_links(self, name, links) -> None:
        """Show `links` (a ReportLinks) at the top-right of the tab bar while the
        app tab `name` is current. Nothing wraps the tab's own widget."""
        from PySide6.QtWidgets import QHBoxLayout
        host = getattr(self, "_links_host", None)
        if host is None:
            host = self._links_host = QWidget()
            hl = QHBoxLayout(host)
            hl.setContentsMargins(0, 2, 0, 2)
            self._links_by_tab = {}
            self.tabs.setCornerWidget(host, Qt.TopRightCorner)
            self.tabs.currentChanged.connect(lambda _i: self._sync_report_links())
        host.layout().addWidget(links)
        self._links_by_tab[name] = links
        self._sync_report_links()

    def _sync_report_links(self) -> None:
        current = self.tabs.tabText(self.tabs.currentIndex())
        for tab, links in self._links_by_tab.items():
            on = tab == current
            if on:
                links.refresh()
            links.setVisible(on)
        self._links_host.setVisible(current in self._links_by_tab)

    def show_settings(self):
        self.tabs.setCurrentIndex(self.tabs.count() - 1)

    def closeEvent(self, event):
        # An app with a run in progress (Incident Reports) refuses, as its own
        # window did: quitting mid-scrape aborts the worker thread and orphans
        # the headless browser.
        from reporting_suite.auth import hooks
        blockers = hooks.close_blockers()
        if blockers:
            QMessageBox.information(self, "Run in progress", "\n\n".join(blockers))
            event.ignore()
            return
        super().closeEvent(event)
