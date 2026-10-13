import json
import pytest


def _cfg(tmp_path, **kw):
    cfg = {"output_dir": str(tmp_path), "workers": 2, "pseudonymize": False,
           "effort_weights": {}, "reason_weights": {}, "sentiment_weights": {},
           "open_last_on_startup": False, "window_geometry": None}
    cfg.update(kw)
    return cfg


def _store(tmp_path, *dates):
    data = tmp_path / "data"
    data.mkdir(parents=True, exist_ok=True)
    for i, d in enumerate(dates, start=1):
        (data / f"incident_{i}.json").write_text(json.dumps({
            "incident_id": str(i), "title": f"T{i}", "status": "Closed",
            "created_date": d, "description": "d", "fault_details": []}),
            encoding="utf-8")


def _with_report(tmp_path, **kw):
    (tmp_path / "report.html").write_text("<html></html>", encoding="utf-8")
    (tmp_path / "incidents.xlsx").write_bytes(b"x")
    payload = {"generated_at": "2026-07-27T10:54:11", "scope": "all",
               "scope_label": "All time", "records": 344, "version": "1.1.0",
               "html": str(tmp_path / "report.html"),
               "xlsx": str(tmp_path / "incidents.xlsx")}
    payload.update(kw)
    (tmp_path / "last_report.json").write_text(json.dumps(payload), encoding="utf-8")


@pytest.mark.gui
def test_main_window_builds(qapp, tmp_path):
    from incident_scraper.gui.main_window import MainWindow
    import incident_scraper
    w = MainWindow(cfg=_cfg(tmp_path))
    assert w.windowTitle().startswith("Contoso Incident Report")
    assert incident_scraper.APP_VERSION in w.version_pill.text()
    assert w.run_btn is not None
    assert w.log is not None


@pytest.mark.gui
def test_run_disabled_without_creds(qapp, monkeypatch, tmp_path):
    import incident_scraper.gui.main_window as mw
    monkeypatch.setattr(mw, "_load_credentials_safe", lambda: None)
    w = mw.MainWindow(cfg=_cfg(tmp_path))
    w.refresh_creds_status()
    assert "credential" in w.creds_label.text().lower()
    assert w.run_btn.isEnabled() is False


@pytest.mark.gui
def test_scope_defaults_to_all_time(qapp, tmp_path):
    from incident_scraper.gui.main_window import MainWindow
    _store(tmp_path, "2026-07-22")
    w = MainWindow(cfg=_cfg(tmp_path))
    assert w.rb_all.isChecked() is True
    assert w.scope_key() == "all"


@pytest.mark.gui
def test_scope_combos_are_populated_from_the_store(qapp, tmp_path):
    from incident_scraper.gui.main_window import MainWindow
    _store(tmp_path, "2026-07-22", "2025-12-31")
    w = MainWindow(cfg=_cfg(tmp_path))
    years = [w.year_combo.itemData(i) for i in range(w.year_combo.count())]
    assert years == ["2025", "2026"]
    w.rb_year.setChecked(True)
    w.year_combo.setCurrentIndex(years.index("2026"))
    assert w.scope_key() == "2026"
    w.rb_month.setChecked(True)
    months = [w.month_combo.itemData(i) for i in range(w.month_combo.count())]
    assert "2026-07" in months
    w.month_combo.setCurrentIndex(months.index("2026-07"))
    assert w.scope_key() == "2026-07"
    w.rb_day.setChecked(True)
    days = [w.day_combo.itemData(i) for i in range(w.day_combo.count())]
    assert days == ["2026-07-22"]
    assert w.scope_key() == "2026-07-22"


@pytest.mark.gui
def test_changing_the_year_repopulates_months_and_days(qapp, tmp_path):
    from incident_scraper.gui.main_window import MainWindow
    _store(tmp_path, "2026-07-22", "2025-12-31")
    w = MainWindow(cfg=_cfg(tmp_path))
    years = [w.year_combo.itemData(i) for i in range(w.year_combo.count())]
    w.year_combo.setCurrentIndex(years.index("2025"))
    assert [w.month_combo.itemData(i) for i in range(w.month_combo.count())] == ["2025-12"]
    assert [w.day_combo.itemData(i) for i in range(w.day_combo.count())] == ["2025-12-31"]


@pytest.mark.gui
def test_scope_selector_degrades_when_the_store_is_empty(qapp, tmp_path):
    from incident_scraper.gui.main_window import MainWindow
    w = MainWindow(cfg=_cfg(tmp_path))
    assert w.year_combo.count() == 0
    assert w.rb_year.isEnabled() is False
    assert w.scope_key() == "all"


@pytest.mark.gui
def test_progress_updates_bar_and_counters(qapp, tmp_path):
    from incident_scraper.gui.main_window import MainWindow
    w = MainWindow(cfg=_cfg(tmp_path))
    w._on_progress(3, 10, {"new": 1, "updated": 2, "unchanged": 0, "failed": 0})
    assert w.progress.value() == 3
    assert w.progress.maximum() == 10
    text = w.counts_label.text()
    assert "new 1" in text and "updated 2" in text and "failed 0" in text


@pytest.mark.gui
def test_progress_without_stats_still_moves_the_bar(qapp, tmp_path):
    from incident_scraper.gui.main_window import MainWindow
    w = MainWindow(cfg=_cfg(tmp_path))
    w._on_progress(2, 5, {})
    assert w.progress.value() == 2


@pytest.mark.gui
def test_log_lines_are_colour_coded_by_outcome(qapp, tmp_path):
    from incident_scraper.gui.main_window import MainWindow, _colour_for
    assert _colour_for("INFO [1/2] #7 T -> new") == "#1f7a4d"
    assert _colour_for("INFO [2/2] #8 T -> updated") == "#8a5a12"
    assert _colour_for("INFO [2/2] #8 T -> unchanged") == "#6b7480"
    assert _colour_for("WARNING [2/2] #9 T -> failed (TimeoutError)") == "#a32222"
    assert _colour_for("Discovering incidents (All tab)...") is None
    w = MainWindow(cfg=_cfg(tmp_path))
    w._append("INFO [1/2] #7 T -> new")
    assert "#7" in w.log.toPlainText()


@pytest.mark.gui
def test_log_escapes_markup_in_incident_titles(qapp, tmp_path):
    from incident_scraper.gui.main_window import MainWindow
    w = MainWindow(cfg=_cfg(tmp_path))
    w._append("INFO [1/1] #7 <b>bold</b> & co -> new")
    assert "<b>bold</b> & co" in w.log.toPlainText()


@pytest.mark.gui
def test_autoscroll_pauses_when_the_user_has_scrolled_up(qapp, tmp_path):
    from incident_scraper.gui.main_window import MainWindow
    w = MainWindow(cfg=_cfg(tmp_path))
    for i in range(200):
        w._append(f"INFO [{i}/200] #{i} T -> unchanged")
    bar = w.log.verticalScrollBar()
    assert bar.value() == bar.maximum()          # follows while at the bottom
    bar.setValue(0)
    w._append("INFO [201/200] #201 T -> new")
    assert bar.value() == 0                      # stays put while reading


@pytest.mark.gui
def test_last_report_bar_shows_the_timestamp_and_enables_the_buttons(qapp, tmp_path):
    from incident_scraper.gui.main_window import MainWindow
    _with_report(tmp_path)
    w = MainWindow(cfg=_cfg(tmp_path))
    assert "Mon 27 Jul 2026, 10:54 AM" in w.last_label.text()
    assert "344 incidents" in w.last_label.text()
    assert w.open_html_btn.isEnabled() is True
    assert w.open_xlsx_btn.isEnabled() is True
    assert w.open_dir_btn.isEnabled() is True


@pytest.mark.gui
def test_last_report_bar_shows_a_scoped_build(qapp, tmp_path):
    from incident_scraper.gui.main_window import MainWindow
    _with_report(tmp_path, scope="2026-07", scope_label="July 2026", records=42)
    w = MainWindow(cfg=_cfg(tmp_path))
    assert "July 2026" in w.last_label.text()


@pytest.mark.gui
def test_open_buttons_disabled_when_nothing_has_been_generated(qapp, tmp_path):
    from incident_scraper.gui.main_window import MainWindow
    w = MainWindow(cfg=_cfg(tmp_path))
    assert "No report generated yet" in w.last_label.text()
    assert w.open_html_btn.isEnabled() is False
    assert w.open_xlsx_btn.isEnabled() is False
    assert w.open_dir_btn.isEnabled() is False


@pytest.mark.gui
def test_auto_open_is_off_by_default(qapp, tmp_path, monkeypatch):
    import incident_scraper.gui.main_window as mw
    opened = []
    monkeypatch.setattr(mw, "_open_path", opened.append)
    _with_report(tmp_path)
    mw.MainWindow(cfg=_cfg(tmp_path))
    assert opened == []


@pytest.mark.gui
def test_auto_open_opens_the_report_when_enabled(qapp, tmp_path, monkeypatch):
    import incident_scraper.gui.main_window as mw
    opened = []
    monkeypatch.setattr(mw, "_open_path", opened.append)
    _with_report(tmp_path)
    mw.MainWindow(cfg=_cfg(tmp_path, open_last_on_startup=True))
    assert opened and opened[0].endswith("report.html")


@pytest.mark.gui
def test_auto_open_is_silent_when_the_report_is_missing(qapp, tmp_path, monkeypatch):
    import incident_scraper.gui.main_window as mw
    opened = []
    monkeypatch.setattr(mw, "_open_path", opened.append)
    mw.MainWindow(cfg=_cfg(tmp_path, open_last_on_startup=True))
    assert opened == []


@pytest.mark.gui
def test_failure_is_reported_without_leaving_the_buttons_disabled(qapp, tmp_path, monkeypatch):
    """Both buttons are disabled FIRST, so this actually exercises _teardown's
    re-enable. The credential lookup is stubbed because _teardown ends with
    refresh_creds_status(): without the stub this test reads the real keyring and
    fails against correct code on any machine with no saved credentials."""
    import incident_scraper.gui.main_window as mw
    shown = {}
    monkeypatch.setattr(mw, "_load_credentials_safe", lambda: ("u", "p"))
    monkeypatch.setattr(mw.QMessageBox, "warning",
                        lambda parent, title, text, *a, **k: shown.setdefault("msg", text))
    w = mw.MainWindow(cfg=_cfg(tmp_path))
    w.run_btn.setEnabled(False)
    w.report_btn.setEnabled(False)
    w._on_failed("EmptyScopeError: No incidents created in January 2020 - nothing to report.")
    assert "January 2020" in shown["msg"]
    assert w.run_btn.isEnabled() is True
    assert w.report_btn.isEnabled() is True


@pytest.mark.gui
def test_a_failed_run_leaves_run_disabled_when_there_are_no_credentials(qapp, tmp_path,
                                                                       monkeypatch):
    """The other half of the intent: recovering from a failure must not hand back a
    Run button the install cannot use. refresh_creds_status stays authoritative."""
    import incident_scraper.gui.main_window as mw
    monkeypatch.setattr(mw, "_load_credentials_safe", lambda: None)
    monkeypatch.setattr(mw.QMessageBox, "warning", lambda *a, **k: None)
    w = mw.MainWindow(cfg=_cfg(tmp_path))
    w.report_btn.setEnabled(False)
    w._on_failed("boom")
    assert w.run_btn.isEnabled() is False       # no creds -> still unusable
    assert w.report_btn.isEnabled() is True     # report-only never needed them


# ---------------------------------------------------------------- run wiring

class _Sig:
    """Minimal stand-in for a Qt signal: records what got connected."""
    def __init__(self):
        self.slots = []

    def connect(self, fn):
        self.slots.append(fn)


class _FakeThread:
    def __init__(self):
        self.started = _Sig()
        self.was_started = False

    def start(self):
        self.was_started = True

    def quit(self):
        pass

    def wait(self):
        pass


class _FakeWorker:
    def __init__(self, **kw):
        self.kw = kw
        self.progress = _Sig()
        self.message = _Sig()
        self.finished = _Sig()
        self.failed = _Sig()

    def moveToThread(self, thread):
        self.thread = thread

    def run(self):
        pass


def _stub_run(monkeypatch, mw):
    """Replace the thread and worker so start() can be driven without a scrape.
    Returns the kwargs dict start() handed to ReportWorker."""
    captured = {}
    threads = []

    def make_worker(**kw):
        captured.update(kw)
        return _FakeWorker(**kw)

    def make_thread():
        t = _FakeThread()
        threads.append(t)
        return t

    monkeypatch.setattr(mw, "ReportWorker", make_worker)
    monkeypatch.setattr(mw, "QThread", make_thread)
    monkeypatch.setattr(mw, "_load_credentials_safe", lambda: ("u", "p"))
    captured["_threads"] = threads
    return captured


@pytest.mark.gui
def test_start_threads_the_selected_scope_through_to_the_worker(qapp, tmp_path, monkeypatch):
    """Spec 11 requires the scope to be pinned from the GUI down. Without this,
    replacing scope=self.scope_key() with a hardcoded "all" passes the whole suite
    and the release's headline feature is silently disconnected."""
    import incident_scraper.gui.main_window as mw
    _store(tmp_path, "2026-07-22", "2025-12-31")
    captured = _stub_run(monkeypatch, mw)
    w = mw.MainWindow(cfg=_cfg(tmp_path))
    years = [w.year_combo.itemData(i) for i in range(w.year_combo.count())]
    w.year_combo.setCurrentIndex(years.index("2026"))
    w.rb_month.setChecked(True)
    months = [w.month_combo.itemData(i) for i in range(w.month_combo.count())]
    w.month_combo.setCurrentIndex(months.index("2026-07"))
    assert w.scope_key() == "2026-07"            # the selection under test
    w.start(do_report=True, do_scrape=False)
    assert captured["scope"] == "2026-07"
    assert captured["output_dir"] == str(tmp_path)
    assert captured["do_report"] is True and captured["do_scrape"] is False
    assert captured["workers"] == 2
    import incident_scraper
    assert captured["version"] == incident_scraper.APP_VERSION
    assert captured["_threads"][0].was_started is True


@pytest.mark.gui
def test_start_resets_the_counters_progress_and_elapsed(qapp, tmp_path, monkeypatch):
    import incident_scraper.gui.main_window as mw
    captured = _stub_run(monkeypatch, mw)
    w = mw.MainWindow(cfg=_cfg(tmp_path))
    w._on_progress(7, 9, {"new": 5, "updated": 4, "unchanged": 3, "failed": 2})
    w.elapsed_label.setText("09:99 elapsed")
    w.start(do_report=True, do_scrape=False)
    assert w.progress.value() == 0
    assert w.counts_label.text() == mw._ZERO_COUNTS
    assert w.elapsed_label.text() == "00:00 elapsed"
    assert captured["scope"] == "all"


@pytest.mark.gui
def test_a_bad_workers_setting_does_not_leave_the_window_unusable(qapp, tmp_path, monkeypatch):
    """self._thread doubles as the in-progress flag and closeEvent refuses to close
    while it is set, so a raise between assigning it and starting the thread would
    strand the app: buttons dead, timer running, only Task Manager gets out."""
    import incident_scraper.gui.main_window as mw
    monkeypatch.setattr(mw, "_load_credentials_safe", lambda: ("u", "p"))
    w = mw.MainWindow(cfg=_cfg(tmp_path, workers="four"))
    w.start(do_report=True, do_scrape=False)
    assert w._thread is None                     # closeEvent can close again
    assert w.run_btn.isEnabled() is True
    assert w.report_btn.isEnabled() is True
    assert w._tick.isActive() is False
    assert "could not start the run" in w.log.toPlainText()


@pytest.mark.gui
def test_teardown_reads_the_clock_one_last_time(qapp, tmp_path, monkeypatch):
    import incident_scraper.gui.main_window as mw
    monkeypatch.setattr(mw, "_load_credentials_safe", lambda: ("u", "p"))
    w = mw.MainWindow(cfg=_cfg(tmp_path))
    calls = []
    monkeypatch.setattr(w, "_update_elapsed", lambda: calls.append(1))
    w._teardown()
    assert calls, "the tick timer stopped without a final elapsed read"


# ------------------------------------------------------- shell / path opening

def _cfg_rel(tmp_path, output_dir, **kw):
    """Like _cfg but leaves output_dir exactly as given. _cfg always passes an
    ABSOLUTE tmp_path, which is why no GUI test ever exercised the relative shape
    production actually uses (appconfig defaults output_dir to "output")."""
    return _cfg(tmp_path, output_dir=output_dir, **kw)


@pytest.mark.gui
def test_paths_handed_to_the_shell_are_absolute(qapp, tmp_path, monkeypatch):
    """os.startfile resolves a relative path against the process CWD, which for a
    packaged exe launched from a shortcut is not the install directory. Pins both
    that the paths are absolute AND that each button opens the right thing."""
    from pathlib import Path
    import incident_scraper.gui.main_window as mw
    out = tmp_path / "output"
    out.mkdir()
    _with_report(out)
    monkeypatch.chdir(tmp_path)                  # the production shape
    opened = []
    monkeypatch.setattr(mw, "_open_path", opened.append)
    w = mw.MainWindow(cfg=_cfg_rel(tmp_path, "output", open_last_on_startup=True))
    assert opened, "auto-open opened nothing"
    assert Path(opened[0]).is_absolute(), opened[0]
    assert Path(opened[0]).name == "report.html"
    for btn, name in ((w.open_html_btn, "report.html"),
                      (w.open_xlsx_btn, "incidents.xlsx"),
                      (w.open_dir_btn, "output")):
        opened.clear()
        btn.click()
        assert opened, f"the {name} button opened nothing"
        assert Path(opened[0]).is_absolute(), opened[0]
        assert Path(opened[0]).name == name, (name, opened[0])


@pytest.mark.gui
def test_a_refused_open_says_so_in_the_log(qapp, tmp_path, monkeypatch):
    """A dead button that reports nothing is the exact "the report doesn't open"
    complaint this release exists to fix."""
    import incident_scraper.gui.main_window as mw
    monkeypatch.setattr(mw, "_open_path", lambda p: False)
    w = mw.MainWindow(cfg=_cfg(tmp_path))
    w._open("C:/nowhere/report.html")
    assert "could not open" in w.log.toPlainText()


# --------------------------------------------------------------- layout, hints

@pytest.mark.gui
def test_the_log_pane_is_not_narrower_than_the_controls(qapp, tmp_path):
    """counts_label without word wrap makes its own unbroken width the minimum for
    the entire left pane (504 px measured), which silently overrides the splitter
    and inverts the two-pane layout."""
    from PySide6.QtWidgets import QSplitter
    from incident_scraper.gui.main_window import MainWindow
    w = MainWindow(cfg=_cfg(tmp_path))
    assert w.counts_label.wordWrap() is True
    w.resize(980, 620)
    w.show()
    qapp.processEvents()
    split = w.centralWidget().findChild(QSplitter)
    left = split.widget(0)
    assert left.minimumSizeHint().width() < 420, left.minimumSizeHint().width()
    sizes = split.sizes()
    assert sizes[0] < sizes[1], sizes
    # and the left pane cannot be dragged out of existence
    split.setSizes([0, sizes[0] + sizes[1]])
    qapp.processEvents()
    assert split.sizes()[0] > 0
    w.close()


@pytest.mark.gui
def test_the_scope_hint_is_restored_after_the_first_scrape(qapp, tmp_path):
    """The empty-store hint told the user to run a scrape first. Once one has run,
    leaving that text beside working combos contradicts the controls next to it -
    and this is the fresh-install flow, where the store starts empty."""
    from incident_scraper.gui.main_window import MainWindow, _SCOPE_HINT, _EMPTY_SCOPE_HINT
    w = MainWindow(cfg=_cfg(tmp_path))
    assert w.scope_hint.text() == _EMPTY_SCOPE_HINT
    _store(tmp_path, "2026-07-22")
    w.refresh_scope_options()                   # what _on_finished does after a run
    assert w.scope_hint.text() == _SCOPE_HINT
    assert w.rb_year.isEnabled() is True


@pytest.mark.gui
def test_one_wheel_notch_pauses_the_autoscroll(qapp, tmp_path):
    """A Windows wheel notch is three lines. With a four-line tolerance the view
    was yanked back to the tail and the user had to scroll twice."""
    from incident_scraper.gui.main_window import MainWindow
    w = MainWindow(cfg=_cfg(tmp_path))
    for i in range(200):
        w._append(f"INFO [{i}/200] #{i} T -> unchanged")
    bar = w.log.verticalScrollBar()
    bar.setValue(bar.maximum() - 3)             # exactly one notch up
    parked = bar.value()
    w._append("INFO [201/200] #201 T -> new")
    assert bar.value() == parked, "one notch did not pause the log"


@pytest.mark.gui
def test_the_scope_radios_are_all_in_one_exclusive_group(qapp, tmp_path):
    """Each radio is parented to its own row widget, so Qt's same-parent
    auto-exclusivity does not apply and the QButtonGroup is what makes them
    exclusive. A radio added outside the group would silently break scope_key()."""
    from incident_scraper.gui.main_window import MainWindow
    w = MainWindow(cfg=_cfg(tmp_path))
    assert set(w._scope_group.buttons()) == {w.rb_all, w.rb_year, w.rb_month, w.rb_day}


@pytest.mark.gui
def test_last_report_bar_omits_the_count_when_the_manifest_has_none(qapp, tmp_path):
    """The mtime-fallback path (a report built before manifests existed) has no
    record count, and printing "None incidents" there would be worse than silence."""
    from incident_scraper.gui.main_window import MainWindow
    _with_report(tmp_path, records=None)
    w = MainWindow(cfg=_cfg(tmp_path))
    text = w.last_label.text()
    assert "None" not in text
    assert "incidents" not in text
    assert "Mon 27 Jul 2026, 10:54 AM" in text


@pytest.mark.gui
def test_last_report_bar_escapes_every_field_it_interpolates(qapp, tmp_path):
    """The bar contains <b>, so the QLabel renders rich text. label and scope_label
    were escaped and records was not - an odd manifest value became live markup."""
    from incident_scraper.gui.main_window import MainWindow
    _with_report(tmp_path, records="<i>99</i>", scope_label="<u>July</u>")
    w = MainWindow(cfg=_cfg(tmp_path))
    text = w.last_label.text()
    assert "<i>" not in text and "<u>" not in text
    assert "&lt;i&gt;99&lt;/i&gt;" in text
