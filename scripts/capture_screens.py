"""Capture the suite's screens for the user guide (Task 20).

Runs the suite in-process (portal auto-refresh patched out) and grabs ONLY the suite's own
widgets (QWidget.grab), never the desktop. Every window is shown with
WA_DontShowOnScreen, so nothing appears on screen while this runs.

For each screen it writes, to docs/user-guide/raw-screens/ (gitignored):
  <id>.png   the raw capture (contains real data: never commit it)
  <id>.json  {"size": [w, h],
              "rects": {name: [x, y, w, h]},   every named widget, plus guide aliases
              "blur":  [[x, y, w, h], ...]}    widgets tagged setProperty("pii", True)

Real data, read only: the user's own settings and keyring (passwords are never
read into a widget), a temp COPY of the incident store, the Resource Matrix
exports, the Weekly Time Ledger last-run snapshot and the Report Downloader
roster. Every save function the apps call on their own is replaced by a no-op
for the run, and the process ends with os._exit so no closeEvent writes back.

Usage:  .venv/Scripts/python scripts/capture_screens.py [screen-id ...]
Then:   .venv/Scripts/python scripts/annotate.py
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "0"       # 1 logical px == 1 image px

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "docs" / "user-guide" / "raw-screens"
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QPoint, QRect, Qt  # noqa: E402
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QTreeWidget,  # noqa: E402
                               QTreeWidgetItemIterator, QWidget)

APP = None
PAD = 3                     # blur rects grow by this much on every side


# ---------------------------------------------------------------- helpers
def settle(ms: int = 300) -> None:
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        APP.processEvents()
        time.sleep(0.01)


def wait_for(pred, timeout_s: float = 60.0, what: str = "") -> bool:
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        APP.processEvents()
        if pred():
            return True
        time.sleep(0.02)
    print(f"  timed out waiting for {what}")
    return False


def offscreen_show(w: QWidget) -> None:
    w.setAttribute(Qt.WA_DontShowOnScreen, True)
    w.show()


def _visible_rect(w: QWidget, root: QWidget) -> QRect:
    """w's rect in root coordinates, clipped by every ancestor (scroll areas)."""
    r = QRect(w.mapTo(root, QPoint(0, 0)), w.size())
    p = w.parentWidget()
    while p is not None and p is not root:
        r = r.intersected(QRect(p.mapTo(root, QPoint(0, 0)), p.size()))
        p = p.parentWidget()
    return r.intersected(root.rect())


def _to_list(r: QRect) -> list[int]:
    return [r.x(), r.y(), r.width(), r.height()]


def _pii_rects(root: QWidget, keep: tuple = ()) -> list[QRect]:
    out: list[QRect] = []
    for w in [root] + root.findChildren(QWidget):
        if not w.property("pii") or not (w is root or w.isVisibleTo(root)):
            continue
        if any(w is k for k in keep):
            continue
        if isinstance(w, QAbstractItemView):
            vp = w.viewport()
            clip = _visible_rect(vp, root)
            if w.property("pii_scope") == "members" and isinstance(w, QTreeWidget):
                it = QTreeWidgetItemIterator(w)
                while it.value():
                    item = it.value()
                    if item.parent() is not None:
                        ir = w.visualItemRect(item)
                        if ir.isValid() and not ir.isEmpty():
                            row = QRect(vp.mapTo(root, QPoint(0, ir.y())),
                                        QPoint(vp.mapTo(root, QPoint(vp.width() - 1,
                                                                     ir.bottom()))))
                            out.append(row.intersected(clip))
                    it += 1
            else:
                out.append(clip)
        else:
            out.append(_visible_rect(w, root))
    big = root.rect()
    return [r.adjusted(-PAD, -PAD, PAD, PAD).intersected(big) for r in out if not r.isEmpty()]


def capture(sid: str, root: QWidget, aliases: dict | None = None,
            extra_blur: list | None = None, pixmap=None, keep: tuple = ()) -> None:
    """Grab root and write <sid>.png + <sid>.json to RAW.

    `keep` lists pii-tagged widgets left sharp for THIS screen only, after their
    content was checked to hold no personal data (e.g. a log of step names)."""
    APP.processEvents()
    pix = pixmap if pixmap is not None else root.grab()
    RAW.mkdir(parents=True, exist_ok=True)
    pix.save(str(RAW / f"{sid}.png"))
    rects: dict[str, list[int]] = {}
    for w in root.findChildren(QWidget):
        name = w.objectName()
        if not name or name.startswith("qt_") or not w.isVisibleTo(root):
            continue
        r = _visible_rect(w, root)
        if not r.isEmpty():
            rects.setdefault(name, _to_list(r))
    for name, target in (aliases or {}).items():
        if isinstance(target, QRect):
            r = target
        elif isinstance(target, QWidget):
            r = _visible_rect(target, root)
        else:
            r = QRect(*target)
        rects[name] = _to_list(r)
    blur = [_to_list(r) for r in _pii_rects(root, keep)]
    blur += [list(b) for b in (extra_blur or [])]
    meta = {"size": [pix.width(), pix.height()], "rects": rects, "blur": blur}
    (RAW / f"{sid}.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(f"  captured {sid}  ({pix.width()}x{pix.height()}, {len(blur)} blur rects)")


def tab_rect(tabs, index: int, root: QWidget) -> QRect:
    bar = tabs.tabBar()
    r = bar.tabRect(index)
    return QRect(bar.mapTo(root, r.topLeft()), r.size())


def tab_index(tabs, text: str) -> int:
    for i in range(tabs.count()):
        if tabs.tabText(i).replace("&&", "&") == text:
            return i
    raise KeyError(text)


def child_rect(w: QWidget, local: QRect, root: QWidget) -> QRect:
    return QRect(w.mapTo(root, local.topLeft()), local.size())


# --------------------------------------------------------- read-only guards
def install_read_only_guards() -> None:
    """Replace every write the apps make on their own with a no-op."""
    def noop(*_a, **_k):
        return None

    import reporting_suite.settings.store as suite_store
    import incident_scraper.appconfig as inc_cfg
    import report_downloader.config as rd_cfg
    import report_downloader.roster as rd_roster
    import rmx.gui.main_window as rmx_mw
    import rmx.store.calendar_store as rmx_cal
    import rmx.store.roster as rmx_roster
    import rmx.store.settings as rmx_settings
    import wtr.gui.state as wtr_state
    import wtr.store.config as wtr_cfg
    import wtr.store.last_run as wtr_last
    import wtr.store.roster as wtr_roster

    suite_store.save = noop
    inc_cfg.save = noop
    rd_cfg.save = noop
    rd_roster.save_roster = noop
    rmx_settings.save = noop
    rmx_roster.save_roster = noop
    rmx_cal.save_holidays = rmx_cal.save_leave = noop
    for name in ("save_roster", "save_holidays", "save_leave"):
        setattr(rmx_mw, name, noop)
    rmx_mw.MainWindow._maybe_auto_refresh = lambda self: None   # never touch the portal
    wtr_state.AppState.save = noop
    wtr_cfg.save = noop
    wtr_last.save_snapshot = noop
    wtr_roster.save_roster = noop
    try:
        import wtr.store.holidays as wtr_hol
        wtr_hol.record = noop
    except Exception:       # noqa: BLE001
        pass


def incident_store_copy(tmp: Path) -> tuple[Path, Path]:
    """Copy the configured incident store to tmp/store; also an empty tmp/empty.
    Point appconfig.load() at the copy, so nothing reads or writes the real one."""
    import incident_scraper.appconfig as inc_cfg
    real = Path(inc_cfg.load()["output_dir"])
    copy = tmp / "store"
    if real.is_dir():
        shutil.copytree(real, copy, ignore=shutil.ignore_patterns("logs"))
    else:
        copy.mkdir(parents=True)
    empty = tmp / "empty"
    empty.mkdir()
    original = inc_cfg.load

    def load(path=None):
        cfg = original(path)
        cfg["output_dir"] = str(copy)
        cfg.pop("_legacy_output_dir", None)
        return cfg
    inc_cfg.load = load
    return copy, empty


# ------------------------------------------------------------------ screens
class Ctx:
    pass


def shot_splash(c: Ctx) -> None:
    from reporting_suite.shell.splash import AnimatedSplash
    s = AnimatedSplash()
    anim = s._build()
    offscreen_show(s)
    anim.start()
    anim.pause()
    anim.setCurrentTime(1700)               # about 1.5 s in: logo assembled, banner rising
    settle(200)
    capture("splash", s, {"splashLogo": QRect(s._card.x() + s._lx, s._card.y() + 40, 300, 150),
                          "splashBanner": s._banner})
    s.hide()


def shot_home(c: Ctx) -> None:
    w = c.w
    w.tabs.setCurrentWidget(w.home)
    from reporting_suite.shell.home_tab import PortalDiagram
    from PySide6.QtWidgets import QPushButton
    settle(1500)
    home = w.home
    sup_card = home.status_label("support").parentWidget()
    rep_card = home.status_label("reports").parentWidget()
    inc_card = home.last_run_label("Incident Reports").parentWidget()
    al = {
        "tabBar": w.tabs.tabBar(),
        "helpButton": w.help_button,
        "supportCard": sup_card, "reportsCard": rep_card,
        "supportSignIn": sup_card.findChild(QPushButton),
        "incidentCard": inc_card,
        "incidentLastRun": home.last_run_label("Incident Reports"),
        "incidentOpenOutput": home._open["Incident Reports"],
        "diagram": home.findChild(PortalDiagram),
    }
    for i in range(w.tabs.count()):
        al[f"tab{i}"] = tab_rect(w.tabs, i, w)
    capture("home", w, al)


def _settings_aliases(w) -> dict:
    s = w.settings
    sup, rep = s.section("support"), s.section("reports")
    return {
        "settingsTab": tab_rect(w.tabs, w.tabs.count() - 1, w),
        "welcomeBanner": s.banner,
        "supportSection": sup, "reportsSection": rep,
        "supportUrl": sup.url, "supportUsername": sup.username,
        "supportPassword": sup.password, "supportSave": sup.save_button,
        "supportTest": sup.test_button, "supportSignOut": sup.signout_button,
        "supportStatus": sup.status, "supportSession": sup.session,
        "reportsUsername": rep.username, "reportsPassword": rep.password,
        "reportsSession": rep.session, "reportsStatus": rep.status,
        "importButton": s.import_button,
    }


def shot_settings(c: Ctx) -> None:
    from reporting_suite.settings import store
    w = c.w
    w.show_settings()
    s = w.settings
    scroll = s.findChild(QWidget, "settingsScroll")
    cfg = store.load()
    # Empty: what a first start looks like (UI only; nothing is saved).
    for p in ("support", "reports"):
        s.section(p).load_from({f"{p}_url": cfg.get(f"{p}_url", ""), f"{p}_username": ""})
    s.show_welcome()
    scroll.verticalScrollBar().setValue(0)
    settle(400)
    capture("settings-empty", w, _settings_aliases(w))
    # Filled: the user's real settings (usernames blurred, password masked).
    for p in ("support", "reports"):
        s.section(p).load_from(cfg)
    s.banner.hide()
    settle(400)
    capture("settings-filled", w, _settings_aliases(w))
    # The app notes further down, in two pictures so every numbered card is on screen:
    # the first two cards (top), then the last two (bottom; callouts numbered on from 3).
    cards = list(s.app_sections.values())
    al = {f"app{i}": card for i, card in enumerate(cards)}
    al["importButton"] = s.import_button
    scroll.verticalScrollBar().setValue(max(0, cards[0].mapTo(scroll.widget(), QPoint(0, 0)).y() - 30))
    settle(400)
    capture("settings-apps", w, al)
    scroll.verticalScrollBar().setValue(scroll.verticalScrollBar().maximum())
    settle(400)
    capture("settings-apps-2", w, al)
    scroll.verticalScrollBar().setValue(0)


def shot_code_dialog(c: Ctx) -> None:
    from reporting_suite.auth.code_prompt import CodeDialog
    d = CodeDialog(1, "", c.w)
    d.code.setText("123456")
    offscreen_show(d)
    settle(300)
    capture("code-dialog", d, {"codeHeading": d.heading, "codeField": d.code,
                               "codeVerify": d.verify_button, "codeCancel": d.cancel_button,
                               "codePrompt": d.prompt})
    d.hide()


def shot_about(c: Ctx) -> None:
    from reporting_suite.shell.about import AboutDialog
    d = AboutDialog(c.w)
    offscreen_show(d)
    settle(300)
    card = next(iter(d.app_labels.values())).parentWidget()
    capture("about", d, {"aboutVersion": d.version_label, "aboutCredit": d.credit_label,
                         "aboutApps": card, "aboutSecurity": d.security_button})
    d.hide()


def _incident_aliases(c) -> dict:
    w, t = c.w, c.inc_tabs
    inner = t.run_page
    return {
        "appTab": tab_rect(w.tabs, tab_index(w.tabs, "Incident Reports"), w),
        "runSubTab": tab_rect(t, 0, w), "settingsSubTab": tab_rect(t, 1, w),
        "credsLabel": inner.creds_label, "scopeAll": inner.rb_all,
        "scopeYear": inner.rb_year, "yearCombo": inner.year_combo,
        "runButton": inner.run_btn, "reportButton": inner.report_btn,
        "progress": inner.progress, "counts": inner.counts_label,
        "statusChip": inner.status_chip, "logPane": inner.log,
        "lastReport": inner.last_label, "openDashboard": inner.open_html_btn,
        "openExcel": inner.open_xlsx_btn, "openFolder": inner.open_dir_btn,
    }


def shot_incident(c: Ctx) -> None:
    w, t = c.w, c.inc_tabs
    inner = t.run_page
    w.tabs.setCurrentWidget(t)
    t.setCurrentIndex(0)
    # Before: an empty store (as on a new PC).
    inner.cfg["output_dir"] = str(c.inc_empty)
    inner.refresh_scope_options()
    inner.refresh_last_report()
    inner.log.clear()
    settle(400)
    capture("incident-before", w, _incident_aliases(c), keep=(inner.log,))
    # Real "Build report only" run on the COPY of the store.
    inner.cfg["output_dir"] = str(c.inc_store)
    inner.refresh_scope_options()
    inner.refresh_last_report()
    state = {"grabbed": False}

    def on_msg(msg: str) -> None:
        if not state["grabbed"] and msg.startswith("Building report"):
            state["grabbed"] = True
            settle(50)
            capture("incident-running", w, _incident_aliases(c), keep=(inner.log,))
    inner.start(do_report=True, do_scrape=False)
    if inner._worker is not None:
        inner._worker.message.connect(on_msg)
    wait_for(lambda: inner._thread is None, 300, "the incident report build")
    settle(500)
    capture("incident-after", w, _incident_aliases(c), keep=(inner.log,))
    # Weights & settings sub-tab.
    t.setCurrentIndex(1)
    settle(400)
    page = t.settings_page
    al = {"settingsSubTab": tab_rect(t, 1, w), "runSubTab": tab_rect(t, 0, w)}
    for name in ("out_edit", "workers_spin", "pseudo_check", "open_last_check",
                 "reason_table", "save_button"):
        if hasattr(page, name):
            al[name] = getattr(page, name)
    capture("incident-settings", w, al)
    t.setCurrentIndex(0)


def _rmx_aliases(c) -> dict:
    w, inner = c.w, c.rmx
    from PySide6.QtWidgets import QPushButton
    al = {"appTab": tab_rect(w.tabs, tab_index(w.tabs, "Resource Matrix"), w),
          "matrixSubTab": tab_rect(inner.tabs, 0, w), "rosterSubTab": tab_rect(inner.tabs, 1, w),
          "monthBox": inner.month_box, "wholeMonth": inner.full_month,
          "monthSoFar": inner.month_so_far, "customDates": inner.custom,
          "legend": inner.legend, "status": inner.status, "matrix": inner.matrix_view,
          "roster": inner.roster_panel}
    for b in inner.findChildren(QPushButton):
        key = {"Refresh from portal": "refreshButton", "Reload exports": "reloadButton",
               "Save as PDF…": "pdfButton"}.get(b.text())
        if key and b.isVisibleTo(w):
            al[key] = b
    return al


def shot_rmx(c: Ctx) -> None:
    w, inner = c.w, c.rmx
    w.tabs.setCurrentWidget(inner)
    inner.tabs.setCurrentIndex(0)
    wait_for(lambda: inner.matrix is not None or inner.banner.isVisible(), 120,
             "the Resource Matrix exports to load")
    settle(500)
    mv = inner.matrix_view
    # Open the first department so the guide shows where people appear (blurred).
    for i in range(mv.topLevelItemCount()):
        top = mv.topLevelItem(i)
        if top.childCount() > 0:
            top.setExpanded(True)
            break
    settle(300)
    al = _rmx_aliases(c)
    hdr = mv.header()
    al["matrixHeader"] = QRect(hdr.mapTo(w, QPoint(0, 0)), hdr.size())
    if mv.topLevelItemCount():
        r = mv.visualItemRect(mv.topLevelItem(0))
        al["departmentRow"] = child_rect(mv.viewport(), QRect(0, r.y(), mv.viewport().width(), r.height()), w)
        top = mv.topLevelItem(0)
        if top.childCount():
            r = mv.visualItemRect(top.child(0))
            al["personRow"] = child_rect(mv.viewport(), QRect(0, r.y(), mv.viewport().width(), r.height()), w)
    capture("rmx-matrix", w, al)
    inner.tabs.setCurrentIndex(1)
    settle(400)
    al = _rmx_aliases(c)
    rp = inner.roster_panel
    al.update({"rosterFilter": rp.filter_box, "rosterTree": rp.tree, "rosterSummary": rp.summary})
    capture("rmx-roster", w, al)
    inner.tabs.setCurrentIndex(0)


def _wtr_aliases(c, inner) -> dict:
    w = c.w
    return {
        "appTab": tab_rect(w.tabs, tab_index(w.tabs, "Weekly Time Ledger"), w),
        "homeSubTab": tab_rect(inner.top_tabs, 0, w), "rulesSubTab": tab_rect(inner.top_tabs, 1, w),
        "emailSubTab": tab_rect(inner.top_tabs, 2, w),
        "weekEdit": inner.week_edit, "lastWeek": inner.last_week_button,
        "windowLabel": inner.window_label, "runButton": inner.run_button,
        "saveExcel": inner.save_button, "savePdf": inner.save_pdf_button,
        "emailButton": inner.email_button, "peopleTree": inner.selection_tree,
        "peopleSubTab": tab_rect(inner.tabs, 0, w), "rosterSubTab": tab_rect(inner.tabs, 1, w),
        "saveRoster": inner.save_roster_button, "results": inner.results,
        "membersTab": tab_rect(inner.results, 0, w), "departmentsTab": tab_rect(inner.results, 1, w),
        "billableTab": tab_rect(inner.results, 2, w), "focusMembers": inner.popout_members,
        "totalBox": inner.preview.total_box, "billableBox": inner.preview.billable_box,
        "nonbillableBox": inner.preview.nonbillable_box, "membersTable": inner.preview.members,
        "deviations": inner.preview.deviations, "log": inner.log, "progress": inner.progress,
    }


def shot_wtr(c: Ctx) -> None:
    w, inner = c.w, c.wtr
    i = tab_index(w.tabs, "Weekly Time Ledger")
    # Before a run: a fresh window with no cached report, swapped in for the shot.
    import wtr.gui.main_window as wtr_mw
    import wtr.store.last_run as wtr_last
    real_load = wtr_last.load_snapshot
    wtr_last.load_snapshot = lambda *a, **k: None
    try:
        fresh = wtr_mw.MainWindow(embedded=True)
    finally:
        wtr_last.load_snapshot = real_load
    fresh.setWindowFlags(Qt.Widget)
    w.tabs.removeTab(i)
    w.tabs.insertTab(i, fresh, "Weekly Time Ledger")
    w.tabs.setCurrentIndex(i)
    settle(600)
    capture("wtr-before", w, _wtr_aliases(c, fresh), keep=(fresh.log,))
    w.tabs.removeTab(i)
    w.tabs.insertTab(i, inner, "Weekly Time Ledger")
    w.tabs.setCurrentIndex(i)
    fresh.setParent(None)
    fresh.deleteLater()

    inner.top_tabs.setCurrentIndex(0)
    inner.tabs.setCurrentIndex(0)
    inner.results.setCurrentIndex(0)
    settle(600)
    if inner._result is None:
        print("  WTR: no last-run snapshot -> wtr-after needs live")
        c.needs_live.append("wtr-after (no Weekly Time Ledger snapshot)")
    else:
        capture("wtr-after", w, _wtr_aliases(c, inner), keep=(inner.log,))
    # Progress: the run's own progress slot, driven by hand (illustration only).
    log_before = inner.log.toPlainText()
    inner.run_button.setEnabled(False)
    inner.progress.setVisible(True)
    inner._on_progress("Fetching from the portal", 0, 9)
    inner._on_progress("Reading the time ledger", 3, 9)
    settle(300)
    capture("wtr-running", w, _wtr_aliases(c, inner), keep=(inner.log,))
    inner.progress.setVisible(False)
    inner.run_button.setEnabled(True)
    inner.log.setPlainText(log_before)
    # Departments results tab.
    inner.results.setCurrentIndex(1)
    settle(300)
    al = _wtr_aliases(c, inner)
    al["departmentsTable"] = inner.departments.table
    capture("wtr-departments", w, al, keep=(inner.log,))
    inner.results.setCurrentIndex(0)
    # Roster sub-tab.
    inner.tabs.setCurrentIndex(1)
    settle(300)
    al = _wtr_aliases(c, inner)
    al["rosterTable"] = inner.roster_editor.table
    capture("wtr-roster", w, al, keep=(inner.log,))
    inner.tabs.setCurrentIndex(0)
    # Rules and Email top tabs.
    inner.top_tabs.setCurrentIndex(1)
    settle(400)
    capture("wtr-rules", w, _wtr_aliases(c, inner), keep=(inner.log,))
    inner.top_tabs.setCurrentIndex(2)
    settle(400)
    al = _wtr_aliases(c, inner)
    ep = inner.email_panel
    al.update({"emailSender": ep.sender, "emailSubject": ep.subject,
               "emailRecipients": ep.recipients, "emailTest": ep.send_button,
               "emailValidate": ep.validate_button})
    capture("wtr-email", w, al, keep=(inner.log,))
    inner.top_tabs.setCurrentIndex(0)


def shot_wtr_pdf(c: Ctx) -> None:
    """Page 1 of the WTR PDF for the cached report, rendered with QtPdf."""
    inner = c.wtr
    if inner._result is None:
        c.needs_live.append("wtr-report-pdf (no Weekly Time Ledger snapshot)")
        return
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
    from PySide6.QtPdf import QPdfDocument
    from wtr.report.pdf_writer import write_pdf
    out = write_pdf(inner._result.report, c.tmp / "wtr-report.pdf")
    doc = QPdfDocument()
    doc.load(str(out))
    size = doc.pagePointSize(0)
    scale = 1400 / size.width()
    img = doc.render(0, QSize(int(size.width() * scale), int(size.height() * scale)))
    bg = QImage(img.size(), QImage.Format_ARGB32)
    bg.fill(QColor("white"))
    p = QPainter(bg)
    p.drawImage(0, 0, img)
    p.end()
    pm = QPixmap.fromImage(bg)
    holder = QWidget()
    holder.resize(pm.size())
    blur, al = _pdf_person_rows(bg)
    capture("wtr-report-pdf", holder, al, pixmap=pm, extra_blur=blur)
    print(f"  wtr pdf pages: {doc.pageCount()}")


def _pdf_person_rows(img) -> tuple[list, dict]:
    """Blur rects for the person rows of the WTR PDF's tables.

    Department bands and the column header are the report's dark blue; every
    other row inside the table frame is one person. The frame's left border is
    the same blue, so it gives the table's extent."""
    from PySide6.QtGui import QColor
    w, h = img.width(), img.height()

    def blue(x, y) -> bool:
        c = QColor(img.pixel(x, y))
        return c.blue() > 110 and c.red() < 120 and c.blue() - c.red() > 40

    mid = h // 2
    left = next(x for x in range(w // 3) if blue(x, mid) or blue(x, mid + 7))
    right = next(x for x in range(w - 1, w * 2 // 3, -1) if blue(x, mid) or blue(x, mid + 7))
    xs = [left + 3 + k * (right - left - 6) // 40 for k in range(41)]
    # A band row is mostly blue across the table (its white text is a minority).
    raw = [sum(blue(x, y) for x in xs) >= 25 for y in range(h)]
    bands, y = [], 0                        # runs of band rows, rules (1-2 px) dropped
    while y < h:
        if raw[y]:
            s0 = y
            while y < h and raw[y]:
                y += 1
            if y - s0 >= 8:
                bands.append((s0, y))
        else:
            y += 1
    top, header_end = bands[0]
    edge = [blue(left, y) for y in range(h)]
    bottom = max(y for y in range(h) if edge[y])
    blur = []
    edges = [b for b in bands[1:]] + [(bottom, bottom)]
    prev = header_end
    for s0, e0 in edges:
        if s0 - prev >= 4:
            blur.append([left - PAD, prev - PAD, right - left + 2 * PAD, s0 - prev + 2 * PAD])
        prev = e0
    al = {"pdfHeader": [left, top, right - left, header_end - top],
          "pdfTable": [left, top, right - left, bottom - top],
          "pdfSummary": [left, max(0, top - 70), right - left, 52],
          "pdfTitle": [right - 400, 40, 400, 70]}
    return blur, al


def _rd_aliases(c) -> dict:
    w, t = c.w, c.rd_tabs
    p = t.panel
    return {
        "appTab": tab_rect(w.tabs, tab_index(w.tabs, "Report Downloader"), w),
        "runSubTab": tab_rect(t, 0, w), "clientsSubTab": tab_rect(t, 1, w),
        "foldersSubTab": tab_rect(t, 2, w),
        "signinUrl": p.url_display, "signinUser": p.username_display,
        "signinPassword": p.password_display, "changeInSettings": p.open_settings_button,
        "reportsGroup": p.reports_group, "totalEffort": p.total_effort_check,
        "momentum": p.momentum_check, "showBrowser": p.show_browser_check,
        "startButton": p.start_button, "stopButton": p.stop_button,
        "progressBar": p.progress_bar, "progressReport": p.progress_report_label,
        "progressClient": p.progress_client_label, "logGroup": p.log_group,
        "copyLog": p.copy_button, "saveLog": p.save_log_button,
    }


def shot_rd(c: Ctx) -> None:
    from report_downloader.events import LogEvent, LogLevel, ProgressEvent
    w, t = c.w, c.rd_tabs
    p = t.panel
    w.tabs.setCurrentWidget(t)
    t.setCurrentIndex(0)
    settle(500)
    al = _rd_aliases(c)
    from PySide6.QtWidgets import QDateEdit
    dates = [d for d in t.findChildren(QDateEdit) if d.isVisibleTo(w)]
    for k, d in enumerate(dates[:2]):
        al[f"date{k}"] = d
    capture("rd-run", w, al)
    # Progress: the app's own events, injected (no browser runs).
    clients = p.client_list.selected_names() or ["Client"]
    n = len(clients)
    cur = min(3, n)
    p.start_button.setEnabled(False)
    p.stop_button.setEnabled(True)
    url = p.url_display.text()
    for ev in [LogEvent(LogLevel.INFO, "Launching browser..."),
               LogEvent(LogLevel.INFO, f"Navigating to {url}"),
               LogEvent(LogLevel.INFO, "Login screen detected. Logging in."),
               LogEvent(LogLevel.INFO, "▶ Report 1 of 2: Total Effort"),
               LogEvent(LogLevel.INFO, "Report is ready.")]:
        p.events.put(ev)
    for k in range(1, cur + 1):
        name = clients[k - 1]
        p.events.put(ProgressEvent(k, n, name, 1, 2, "Total Effort"))
        p.events.put(LogEvent(LogLevel.INFO, f"[{k}/{n}] {name} (Total Effort) — preparing."))
        p.events.put(LogEvent(LogLevel.INFO, f"[{k}/{n}] {name} (Total Effort) — Execute pressed."))
        if k < cur:
            p.events.put(LogEvent(LogLevel.INFO, f"[{k}/{n}] {name} (Total Effort) — saved."))
    settle(800)
    capture("rd-running", w, _rd_aliases(c))
    p.log_text.clear()
    p._on_done()
    p.progress_bar.setValue(0)
    # Clients and Save folders pages.
    t.setCurrentIndex(1)
    settle(400)
    cl = p.client_list
    al = {"clientsSubTab": tab_rect(t, 1, w), "clientList": cl}
    from PySide6.QtWidgets import QPushButton
    for b in cl.findChildren(QPushButton):
        if b.isVisibleTo(w) and b.text():
            al["btn_" + "".join(ch for ch in b.text() if ch.isalnum())] = b
    capture("rd-clients", w, al)
    t.setCurrentIndex(2)
    settle(400)
    al = {"foldersSubTab": tab_rect(t, 2, w), "parentEdit": p.output_parent_edit,
          "chooseParent": p.choose_parent_button, "effortPdf": p.output_effort_pdf_edit,
          "effortExcel": p.output_effort_excel_edit, "momentumEdit": p.output_momentum_edit,
          "billingEdit": p.output_billing_edit, "saveLocations": p.save_locations_group}
    capture("rd-folders", w, al)
    t.setCurrentIndex(0)


def shot_incident_dashboard(c: Ctx) -> None:
    """report.html from the copied store, rendered in Playwright Chromium (page only)."""
    html = c.inc_store / "report.html"
    if not html.is_file():
        c.needs_live.append("incident-dashboard (no report.html was built)")
        return
    from playwright.sync_api import sync_playwright
    out = RAW / "incident-dashboard.png"
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True)
        page = b.new_page(viewport={"width": 1440, "height": 900})
        page.goto(html.as_uri(), wait_until="load")
        page.wait_for_timeout(1500)
        page.screenshot(path=str(out), full_page=False)
        rects, blur = page.evaluate(DASHBOARD_JS)
        b.close()
    meta = {"size": [1440, 900], "rects": rects,
            "blur": [[int(x) - PAD, int(y) - PAD, int(w) + 2 * PAD, int(h) + 2 * PAD]
                     for x, y, w, h in blur]}
    (RAW / "incident-dashboard.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(f"  captured incident-dashboard ({len(meta['blur'])} blur rects)")


# Blur rects for the dashboard come from the DOM: every element marked as
# person/client/title data, every table body cell in a name-like column, and
# chart labels. Filled in after looking at the page (see DASHBOARD_PII below).
DASHBOARD_JS = """
() => {
  const vis = r => r.width > 0 && r.height > 0 && r.bottom > 0 && r.top < innerHeight;
  const box = el => { const r = el.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; };
  const rects = {}, blur = [];
  const named = window.__guideNamed || {};
  for (const [k, sel] of Object.entries(named)) {
    const el = document.querySelector(sel); if (el && vis(el.getBoundingClientRect())) rects[k] = box(el);
  }
  for (const sel of (window.__guidePii || [])) {
    for (const el of document.querySelectorAll(sel)) {
      const r = el.getBoundingClientRect(); if (vis(r)) blur.push(box(el));
    }
  }
  return [rects, blur];
}
"""


def shot_incident_excel(c: Ctx) -> None:
    """First sheet of incidents.xlsx in a plain table, PII columns blurred."""
    xlsx = c.inc_store / "incidents.xlsx"
    if not xlsx.is_file():
        return
    import openpyxl
    from PySide6.QtWidgets import QHeaderView, QTableWidget, QTableWidgetItem, QTabBar, QVBoxLayout
    wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    names = wb.sheetnames
    sheet = "Raw Incidents" if "Raw Incidents" in names else names[0]
    ws = wb[sheet]
    rows = []
    for k, row in enumerate(ws.iter_rows(values_only=True)):
        rows.append(["" if v is None else str(v) for v in row])
        if k >= 40:
            break
    wb.close()
    holder = QWidget()
    holder.resize(1440, 900)
    lay = QVBoxLayout(holder)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(0)
    tbl = QTableWidget(max(0, len(rows) - 1), len(rows[0]) if rows else 0)
    head = rows[0] if rows else []
    tbl.setHorizontalHeaderLabels(head)
    for r, row in enumerate(rows[1:]):
        for col, v in enumerate(row):
            tbl.setItem(r, col, QTableWidgetItem(v[:60]))
    tbl.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
    tbl.resizeColumnsToContents()
    for col in range(tbl.columnCount()):
        tbl.setColumnWidth(col, min(tbl.columnWidth(col), 260))
    bar = QTabBar()
    for n in names:
        bar.addTab(n)
    bar.setCurrentIndex(names.index(sheet))
    lay.addWidget(tbl, 1)
    lay.addWidget(bar)
    offscreen_show(holder)
    settle(300)
    # PII columns by header name.
    pii_words = ("name", "client", "title", "description", "assignee", "assigned", "owner",
                 "reported", "agent", "user", "staff", "employee", "customer", "contact",
                 "email", "comment", "resolution", "review", "subject", "summary", "by")
    blur = []
    vp = tbl.viewport()
    for col, h in enumerate(head):
        if any(wd in h.lower() for wd in pii_words):
            x = tbl.columnViewportPosition(col)
            r = QRect(vp.mapTo(holder, QPoint(x, 0)), QPoint(vp.mapTo(holder, QPoint(x + tbl.columnWidth(col) - 1, vp.height() - 1))))
            r = r.intersected(QRect(vp.mapTo(holder, QPoint(0, 0)), vp.size()))
            if not r.isEmpty():
                blur.append(_to_list(r.adjusted(-PAD, -PAD, PAD, PAD)))
    print("  excel columns:", head)
    al = {"sheetTabs": bar, "headerRow": tbl.horizontalHeader(),
          "sheetTab": QRect(bar.mapTo(holder, bar.tabRect(names.index(sheet)).topLeft()),
                            bar.tabRect(names.index(sheet)).size())}
    for col, h in enumerate(head):
        if h in ("status", "severity", "created_date", "incident_id"):
            x = tbl.columnViewportPosition(col)
            al["col_" + h] = QRect(tbl.horizontalHeader().mapTo(holder, QPoint(x, 0)),
                                   QPoint(tbl.horizontalHeader().mapTo(
                                       holder, QPoint(x + tbl.columnWidth(col) - 1,
                                                      tbl.horizontalHeader().height() - 1))))
    capture("incident-excel", holder, al,
            extra_blur=blur)
    holder.hide()


SCREENS = {
    "splash": shot_splash, "home": shot_home, "settings": shot_settings,
    "code-dialog": shot_code_dialog, "about": shot_about, "incident": shot_incident,
    "incident-dashboard": shot_incident_dashboard, "incident-excel": shot_incident_excel,
    "rmx": shot_rmx, "wtr": shot_wtr, "wtr-pdf": shot_wtr_pdf, "rd": shot_rd,
}


def main(argv: list[str]) -> int:
    global APP
    from reporting_suite.__main__ import ensure_apps_on_path
    ensure_apps_on_path()
    install_read_only_guards()
    c = Ctx()
    c.needs_live = []
    c.tmp = Path(tempfile.mkdtemp(prefix="suite-capture-"))
    c.inc_store, c.inc_empty = incident_store_copy(c.tmp)

    from reporting_suite.shell import theme
    APP = QApplication.instance() or QApplication(sys.argv[:1])
    theme.apply(APP)
    from reporting_suite.__main__ import build_window
    w = build_window(show_splash=False)
    w.resize(1440, 1000)            # widens to the tabs' own minimum
    offscreen_show(w)
    c.w = w
    for i in range(w.tabs.count()):
        page = w.tabs.widget(i)
        name = w.tabs.tabText(i)
        if name == "Incident Reports":
            c.inc_tabs = page
        elif name == "Resource Matrix":
            c.rmx = page
            page._auto_refresh_done = True      # belt and braces: never auto-refresh
        elif name == "Weekly Time Ledger":
            c.wtr = page
        elif name == "Report Downloader":
            c.rd_tabs = page
    settle(800)

    wanted = argv or list(SCREENS)
    order = ["splash", "home", "settings", "code-dialog", "about", "incident",
             "incident-dashboard", "incident-excel", "rmx", "wtr", "wtr-pdf", "rd"]
    for key in order:
        if key in wanted:
            print(f"[{key}]")
            SCREENS[key](c)
    if c.needs_live:
        print("NEEDS LIVE:", *c.needs_live, sep="\n  ")
    (RAW / "_needs_live.json").write_text(json.dumps(c.needs_live), encoding="utf-8")
    shutil.rmtree(c.tmp, ignore_errors=True)
    sys.stdout.flush()
    os._exit(0)                 # no closeEvent, no shutdown hooks, no writes


if __name__ == "__main__":
    main(sys.argv[1:])
