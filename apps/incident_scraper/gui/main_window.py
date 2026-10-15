"""Main window: a two-pane scrape/report console over the Plan 1/2 pipeline.

Left pane  = what to do (credentials, report scope, actions, progress).
Right pane = what is happening (the live per-incident log).
Bottom bar = what already exists (the last report, openable immediately).

`embedded=True` is the Contoso Reporting Suite's "Run & report" sub-tab: the
logo/title/version branding is hidden (the suite header carries it), the status
chip and Settings button stay, Settings switches to the "Weights & settings"
sub-tab (`show_settings_page`), and a missing sign-in links to the suite's
Settings tab (`suite_show_settings`). Styling comes from the suite theme.
"""
from __future__ import annotations
import os
import re
from html import escape

from PySide6.QtCore import Qt, QPoint, QThread, QTimer, QElapsedTimer
from PySide6.QtGui import QPixmap, QIcon, QGuiApplication
from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                               QPushButton, QProgressBar, QPlainTextEdit, QMessageBox,
                               QSplitter, QGroupBox, QRadioButton, QComboBox, QFrame,
                               QButtonGroup)

import incident_scraper
from .. import appconfig, theme
from ..analysis import slices as _slices
from ..creds import load_credentials
from .lastreport import read_last_report
from .settings_dialog import SettingsDialog
from .worker import ReportWorker

# The live log marks each incident with " -> <outcome>" (ASCII, so a legacy Windows
# console code page cannot raise UnicodeEncodeError on it). Colour follows that marker.
_OUTCOME_RE = re.compile(r"-> (new|updated|unchanged|failed)\b")
_OUTCOME_COLOURS = {"new": "#1f7a4d", "updated": "#8a5a12",
                    "unchanged": "#6b7480", "failed": "#a32222"}
_STATUS = {"idle": ("Idle", "#6b7480"), "running": ("Running", "#8a5a12"),
           "done": ("Done", "#1f7a4d"), "failed": ("Failed", "#a32222")}
_ZERO_COUNTS = "new 0 · updated 0 · unchanged 0 · failed 0"
_NO_CREDS = "No portal credentials found - open Settings to enter them."
# Shown when closing mid-run; the suite's close veto reuses it (ruling R17).
RUN_IN_PROGRESS = ("A scrape/report run is still in progress. Please wait for it to "
                   "finish before closing.")
_NO_CREDS_EMBEDDED = ('No portal credentials found - open '
                      '<a href="settings">Settings</a> to enter them.')
# Both hints live up here because the swap between them has to go BOTH ways:
# the first-ever scrape turns an empty store into a populated one without a
# restart, and a hint that still says "run a scrape first" beside working combos
# contradicts the controls next to it.
_SCOPE_HINT = "Scopes the report and the Excel. Scraping always covers every incident."
_EMPTY_SCOPE_HINT = "Run a scrape first to scope by date."
# One Windows mouse-wheel notch is three lines, so the "still following the tail"
# tolerance has to be smaller than that or a single notch does not pause the log.
# 1 keeps a line of slack for rounding without swallowing a deliberate scroll.
_FOLLOW_TOLERANCE = 1


def _load_credentials_safe():
    try:
        return load_credentials(str(appconfig.config_path()))
    except Exception:
        return None


def _open_path(p: str) -> bool:
    """Hand a path to the shell. Returns False if the shell refused it."""
    try:
        os.startfile(p)  # Windows
        return True
    except Exception:
        return False


def _clamp_to_screen(x, y, w, h, avail=None):
    """Keep a restored window somewhere the user can actually reach it.

    A window last closed on a second monitor that has since been unplugged would
    otherwise come back at coordinates no screen covers - offscreen, with no
    title bar to drag it home by.
    """
    if avail is None:
        screen = (QGuiApplication.screenAt(QPoint(x, y))
                  or QGuiApplication.primaryScreen())
        if screen is None:
            return x, y, w, h
        avail = screen.availableGeometry()
    w = max(1, min(w, avail.width()))
    h = max(1, min(h, avail.height()))
    x = min(max(x, avail.x()), avail.x() + avail.width() - w)
    y = min(max(y, avail.y()), avail.y() + avail.height() - h)
    return x, y, w, h


def _hint(label):
    """Small muted helper text (was the old app stylesheet's QLabel#Hint)."""
    label.setObjectName("Hint")
    label.setStyleSheet(f"color: {theme.PALETTE['muted']}; font-size: 9pt;")


def _colour_for(msg: str):
    m = _OUTCOME_RE.search(msg)
    return _OUTCOME_COLOURS.get(m.group(1)) if m else None


class MainWindow(QMainWindow):
    def __init__(self, cfg: dict | None = None, embedded: bool = False):
        super().__init__()
        self._embedded = embedded
        # Set by the suite adapter; None in the standalone app.
        self.show_settings_page = None
        self.suite_show_settings = lambda: None
        self.setWindowTitle("Contoso Incident Report Scraper")
        ico = theme.asset_path("incident_icon.ico")
        if ico:
            self.setWindowIcon(QIcon(str(ico)))
        # cfg is injectable so tests can point output_dir at a tmp_path rather than
        # at whatever happens to live in ~/.contoso.
        self.cfg = cfg if cfg is not None else appconfig.load()
        self._thread = None
        self._worker = None
        self._last = {}
        self._tree = {}
        self._elapsed = QElapsedTimer()
        self._tick = QTimer(self)
        self._tick.setInterval(1000)
        self._tick.timeout.connect(self._update_elapsed)

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        root.addLayout(self._build_header())
        split = QSplitter(Qt.Horizontal)
        split.addWidget(self._build_left())
        split.addWidget(self._build_right())
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        # Without this the left pane can be dragged to zero width and the log
        # takes the whole window; setSizes below is only a starting point.
        split.setChildrenCollapsible(False)
        split.setSizes([340, 600])
        root.addWidget(split, 1)
        root.addWidget(self._build_bottom())

        if not embedded:
            self.resize(980, 620)
            self.setMinimumSize(820, 520)
            self._restore_geometry()
        self.refresh_creds_status()
        self.refresh_scope_options()
        self.refresh_last_report()
        self._set_status("idle")

        legacy = self.cfg.get("_legacy_output_dir")
        if legacy:
            # appconfig set a relative folder aside (ruling R19); say so once.
            where = ("Weights & settings → Output folder" if embedded
                     else "Settings → Output folder")
            self._append(f'Reports now go to {self.output_dir()}. The earlier folder setting '
                         f'"{legacy}" was relative and has not been moved; to keep using an '
                         f'old report store, choose it under {where}.')

        if self.cfg.get("open_last_on_startup"):
            target = self._last.get("html")
            if target:                  # nothing generated yet -> skip silently
                self._open(target)

    # ---------- construction ----------

    def _build_header(self):
        header = QHBoxLayout()
        self.brand_header = QWidget()
        brand = QHBoxLayout(self.brand_header)
        brand.setContentsMargins(0, 0, 0, 0)
        logo = theme.asset_path("contoso_logo.png")
        if logo:
            lbl = QLabel()
            lbl.setPixmap(QPixmap(str(logo)).scaledToHeight(26, Qt.SmoothTransformation))
            brand.addWidget(lbl)
        title = QLabel("Contoso Incident Report Scraper")
        title.setObjectName("H1")
        title.setStyleSheet(f"font-size: 13pt; font-weight: 600; color: {theme.PALETTE['brand_deep']};")
        brand.addWidget(title)
        self.version_pill = QLabel(f"v{incident_scraper.APP_VERSION}")
        self.version_pill.setObjectName("Pill")
        self.version_pill.setProperty("pill", True)
        brand.addWidget(self.version_pill)
        header.addWidget(self.brand_header)
        if self._embedded:
            self.brand_header.hide()
        header.addStretch(1)
        self.status_chip = QLabel()
        header.addWidget(self.status_chip)
        gear = QPushButton("Settings")
        gear.setProperty("secondary", True)
        gear.clicked.connect(self.open_settings)
        self.settings_btn = gear
        header.addWidget(gear)
        return header

    def _build_left(self):
        left = QWidget()
        # Spec 9.1 asks for a ~320 px control column. Every child here word-wraps,
        # so nothing inside can push the column wider than this floor.
        left.setMinimumWidth(320)
        lay = QVBoxLayout(left)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        self.creds_label = QLabel()
        self.creds_label.setWordWrap(True)
        self.creds_label.linkActivated.connect(lambda _href: self.suite_show_settings())
        lay.addWidget(self.creds_label)

        scope = QGroupBox("Report scope")
        sl = QVBoxLayout(scope)
        self.rb_all = QRadioButton("All time")
        self.rb_all.setChecked(True)
        self.rb_year = QRadioButton("Year")
        self.rb_month = QRadioButton("Month")
        self.rb_day = QRadioButton("Day")
        # Each radio button below ends up parented to its own row widget (so it can
        # sit beside its combo), which defeats Qt's same-parent auto-exclusivity.
        # An explicit QButtonGroup keeps all four mutually exclusive regardless of
        # which widget each one is parented to.
        self._scope_group = QButtonGroup(self)
        for rb in (self.rb_all, self.rb_year, self.rb_month, self.rb_day):
            self._scope_group.addButton(rb)
        self.year_combo = QComboBox()
        self.month_combo = QComboBox()
        self.day_combo = QComboBox()
        self.year_combo.currentIndexChanged.connect(self._on_year_changed)
        self.month_combo.currentIndexChanged.connect(self._on_month_changed)
        sl.addWidget(self.rb_all)
        for rb, combo in ((self.rb_year, self.year_combo),
                          (self.rb_month, self.month_combo),
                          (self.rb_day, self.day_combo)):
            row = QWidget()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.addWidget(rb)
            rl.addWidget(combo, 1)
            sl.addWidget(row)
        self.scope_hint = QLabel(_SCOPE_HINT)
        self.scope_hint.setWordWrap(True)
        _hint(self.scope_hint)
        sl.addWidget(self.scope_hint)
        lay.addWidget(scope)

        self.run_btn = QPushButton("Run scrape + report")
        self.run_btn.setObjectName("PrimaryButton")
        self.run_btn.clicked.connect(lambda: self.start(do_report=True))
        self.report_btn = QPushButton("Build report only")
        self.report_btn.setProperty("secondary", True)
        self.report_btn.clicked.connect(lambda: self.start(do_report=True, do_scrape=False))
        lay.addWidget(self.run_btn)
        lay.addWidget(self.report_btn)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        lay.addWidget(self.progress)
        self.counts_label = QLabel(_ZERO_COUNTS)
        # Without wrapping, this one label's unbroken width becomes the minimum
        # width of the whole left pane (504 px at rest, wider once the counters
        # fill), which silently overrides the splitter's sizes and leaves the
        # "full-height live log" narrower than the controls beside it.
        self.counts_label.setWordWrap(True)
        _hint(self.counts_label)
        lay.addWidget(self.counts_label)
        self.elapsed_label = QLabel("")
        _hint(self.elapsed_label)
        lay.addWidget(self.elapsed_label)
        lay.addStretch(1)
        return left

    def _build_right(self):
        right = QWidget()
        lay = QVBoxLayout(right)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        head = QHBoxLayout()
        cap = QLabel("Live log")
        cap.setObjectName("H2")
        cap.setStyleSheet(f"font-weight: 600; color: {theme.PALETTE['brand_deep']};")
        head.addWidget(cap)
        head.addStretch(1)
        clear = QPushButton("Clear")
        clear.setProperty("secondary", True)
        clear.clicked.connect(lambda: self.log.clear())
        head.addWidget(clear)
        lay.addLayout(head)
        self.log = QPlainTextEdit()
        self.log.setProperty("pii", True)  # blurred in user-guide screenshots
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(5000)
        self.log.setObjectName("LogPane")
        self.log.setStyleSheet("font-family: Consolas, 'Cascadia Mono', monospace; font-size: 9pt;")
        lay.addWidget(self.log, 1)
        return right

    def _build_bottom(self):
        bar = QFrame()
        bar.setObjectName("Card")
        bar.setProperty("card", True)
        lay = QHBoxLayout(bar)
        self.last_label = QLabel()
        self.last_label.setWordWrap(True)
        lay.addWidget(self.last_label, 1)
        self.open_html_btn = QPushButton("Open dashboard")
        self.open_html_btn.clicked.connect(lambda: self._open(self._last.get("html", "")))
        self.open_xlsx_btn = QPushButton("Open Excel")
        self.open_xlsx_btn.clicked.connect(lambda: self._open(self._last.get("xlsx", "")))
        self.open_dir_btn = QPushButton("Open folder")
        self.open_dir_btn.clicked.connect(lambda: self._open(self._last.get("dir", "")))
        for b in (self.open_html_btn, self.open_xlsx_btn, self.open_dir_btn):
            b.setProperty("secondary", True)
            lay.addWidget(b)
        return bar

    # ---------- state ----------

    def output_dir(self) -> str:
        return self.cfg.get("output_dir", "output")

    def _set_status(self, key):
        text, colour = _STATUS[key]
        self.status_chip.setText(text)
        self.status_chip.setStyleSheet(
            f"color:{colour};border:1px solid {colour};border-radius:9px;"
            f"padding:1px 8px;font-size:11px;font-weight:bold;")

    def refresh_creds_status(self):
        if _load_credentials_safe() is not None:
            self.creds_label.setText("Using saved portal credentials.")
            self.run_btn.setEnabled(True)
        else:
            self.creds_label.setText(_NO_CREDS_EMBEDDED if self._embedded else _NO_CREDS)
            self.run_btn.setEnabled(False)

    def refresh_scope_options(self):
        """Populate the scope combos from the scrape store. Degrades to
        All-time-only when the store is missing or unreadable."""
        self._tree = _slices.available_tree(self.output_dir())
        self.year_combo.blockSignals(True)
        self.year_combo.clear()
        for year in self._tree:
            self.year_combo.addItem(year, year)
        self.year_combo.blockSignals(False)
        has = bool(self._tree)
        for rb in (self.rb_year, self.rb_month, self.rb_day):
            rb.setEnabled(has)
        if not has:
            self.rb_all.setChecked(True)
            self.month_combo.clear()
            self.day_combo.clear()
            self.scope_hint.setText(_EMPTY_SCOPE_HINT)
            return
        # Restore the normal hint: the first scrape populates an empty store
        # without a restart, and this method runs again right after it.
        self.scope_hint.setText(_SCOPE_HINT)
        self.year_combo.setCurrentIndex(self.year_combo.count() - 1)
        # setCurrentIndex already emits currentIndexChanged, so this call is the
        # second one - but it is NOT redundant: with a single year in the store the
        # index doesn't change, no signal fires, and the months would stay empty.
        self._on_year_changed()

    def _on_year_changed(self, *_):
        year = self.year_combo.currentData()
        months = (self._tree.get(year) or {}) if year else {}
        self.month_combo.blockSignals(True)
        self.month_combo.clear()
        for key in months:
            self.month_combo.addItem(_slices.label_for(key), key)
        self.month_combo.blockSignals(False)
        if self.month_combo.count():
            self.month_combo.setCurrentIndex(self.month_combo.count() - 1)
        # Same as in refresh_scope_options: load-bearing for the single-month case,
        # where setCurrentIndex emits nothing and the days would stay empty.
        self._on_month_changed()

    def _on_month_changed(self, *_):
        year = self.year_combo.currentData()
        month = self.month_combo.currentData()
        days = ((self._tree.get(year) or {}).get(month) or []) if (year and month) else []
        self.day_combo.clear()
        for key in days:
            self.day_combo.addItem(_slices.label_for(key), key)
        if self.day_combo.count():
            self.day_combo.setCurrentIndex(self.day_combo.count() - 1)

    def scope_key(self) -> str:
        if self.rb_year.isChecked():
            return self.year_combo.currentData() or "all"
        if self.rb_month.isChecked():
            return self.month_combo.currentData() or "all"
        if self.rb_day.isChecked():
            return self.day_combo.currentData() or "all"
        return "all"

    def refresh_last_report(self):
        info = read_last_report(self.output_dir())
        self._last = info or {}
        if not info:
            self.last_label.setText("No report generated yet.")
            for b in (self.open_html_btn, self.open_xlsx_btn, self.open_dir_btn):
                b.setEnabled(False)
            return
        bits = [f"Last report: <b>{escape(info['label'])}</b>"]
        if info.get("records") is not None:
            # escaped like its two neighbours: the <b> above makes this label
            # rich text, so an odd manifest value would otherwise render as markup.
            bits.append(f"{escape(str(info['records']))} incidents")
        bits.append(f"scope {escape(info.get('scope_label') or 'All time')}")
        self.last_label.setText(" · ".join(bits))
        self.open_html_btn.setEnabled(bool(info.get("html")))
        self.open_xlsx_btn.setEnabled(bool(info.get("xlsx")))
        self.open_dir_btn.setEnabled(True)

    def open_settings(self):
        if self.show_settings_page is not None:      # embedded: the sub-tab
            self.show_settings_page()
            return
        dlg = SettingsDialog(appconfig.load(), self)
        if dlg.exec():
            self.reload_settings()

    def reload_settings(self):
        """Re-read saved settings, as after the standalone Settings dialog."""
        self.cfg = appconfig.load()
        self.refresh_creds_status()
        self.refresh_scope_options()
        self.refresh_last_report()

    # ---------- logging ----------

    def _append(self, msg: str):
        bar = self.log.verticalScrollBar()
        following = bar.value() >= bar.maximum() - _FOLLOW_TOLERANCE
        colour = _colour_for(msg)
        if colour:
            self.log.appendHtml(f"<span style='color:{colour}'>{escape(msg)}</span>")
        else:
            self.log.appendPlainText(msg)
        if following:
            bar.setValue(bar.maximum())

    def _open(self, path: str):
        """Open a path in the shell, saying so in the log if it doesn't work.

        The whole point of this release's last-report bar is that "the report
        doesn't open" stops happening, so a dead button that reports nothing is
        the one failure mode worth spending a line on.
        """
        if not path:
            self._append("Nothing to open yet - build a report first.")
            return
        # Strict `is False`: only _open_path itself reports a verdict. A stub that
        # returns None is saying "no information", not "it failed".
        if _open_path(path) is False:
            self._append(f"Windows could not open {path}")

    # ---------- run ----------

    def start(self, do_report=True, do_scrape=True):
        if self._thread:
            return
        self.progress.setValue(0)
        self.counts_label.setText(_ZERO_COUNTS)
        self.elapsed_label.setText("00:00 elapsed")
        self.run_btn.setEnabled(False)
        self.report_btn.setEnabled(False)
        self._set_status("running")
        self._elapsed.restart()
        self._tick.start()
        # self._thread doubles as the "a run is in progress" flag, and closeEvent
        # refuses to close while it is set. So anything that can raise between
        # assigning it and actually starting the thread has to put it back, or the
        # window is left permanently unusable AND unclosable - only Task Manager
        # gets out. int() on a hand-edited non-numeric "workers" is one such raise.
        self._thread = QThread()
        try:
            self._worker = ReportWorker(
                output_dir=self.output_dir(),
                workers=int(self.cfg.get("workers", 4)),
                do_report=do_report, do_scrape=do_scrape,
                pseudonymize=bool(self.cfg.get("pseudonymize")),
                version=incident_scraper.APP_VERSION,
                weights=self.cfg.get("effort_weights"),
                reason_weights=self.cfg.get("reason_weights"),
                sentiment_weights=self.cfg.get("sentiment_weights"),
                scope=self.scope_key())
        except Exception as exc:
            self._append(f"ERROR: could not start the run: {exc}")
            self._set_status("failed")
            self._teardown()
            return
        # "Build report only" (do_scrape=False) rebuilds from the existing store
        # without re-scraping the portal; "Run scrape + report" does both.
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self._on_progress)
        self._worker.message.connect(self._append)
        self._worker.finished.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)
        self._thread.start()

    def _on_progress(self, done, total, stats=None):
        self.progress.setRange(0, max(1, total))
        self.progress.setValue(done)
        if stats:
            self.counts_label.setText(
                " · ".join(f"{k} {stats.get(k, 0)}"
                           for k in ("new", "updated", "unchanged", "failed")))

    def _update_elapsed(self):
        secs = self._elapsed.elapsed() // 1000
        self.elapsed_label.setText(f"{secs // 60:02d}:{secs % 60:02d} elapsed")

    def _on_finished(self, result):
        summ = result.get("summary")
        if summ:
            self._append(f"Discovered {summ.get('discovered', 0)} | new {summ.get('new', 0)} | "
                         f"updated {summ.get('updated', 0)} | failed {summ.get('failed', 0)}")
        self._set_status("done")
        self._teardown()
        self.refresh_scope_options()
        self.refresh_last_report()

    def _on_failed(self, msg):
        self._append(f"ERROR: {msg}")
        QMessageBox.warning(self, "Run failed", msg)
        self._set_status("failed")
        self._teardown()

    def _teardown(self):
        # One last read before the timer stops, or the displayed figure is up to a
        # second stale and a sub-second run never leaves "00:00 elapsed".
        self._update_elapsed()
        self._tick.stop()
        if self._thread:
            self._thread.quit()
            self._thread.wait()
        self._thread = None
        self._worker = None
        self.run_btn.setEnabled(True)
        self.report_btn.setEnabled(True)
        self.refresh_creds_status()

    # ---------- geometry ----------

    def _restore_geometry(self):
        geo = self.cfg.get("window_geometry")
        if isinstance(geo, list) and len(geo) == 4:
            try:
                # Clamped, not trusted: the try/except below only catches values
                # that are malformed, not values that are merely unreachable.
                self.setGeometry(*_clamp_to_screen(*[int(v) for v in geo]))
            except Exception:
                pass

    def closeEvent(self, event):
        # Don't let the window close mid-run: the worker QThread is executing a
        # blocking asyncio.run(scrape) and tearing down now would abort the process
        # ("QThread destroyed while running") and orphan the headless Chromium.
        if self._thread is not None:
            QMessageBox.information(self, "Run in progress", RUN_IN_PROGRESS)
            event.ignore()
            return
        try:
            g = self.geometry()
            cfg = appconfig.load()
            cfg["window_geometry"] = [g.x(), g.y(), g.width(), g.height()]
            appconfig.save(cfg)
        except Exception:
            pass
        event.accept()
