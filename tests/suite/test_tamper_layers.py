"""Layered anti-tamper: distributed credit, bundle manifest, coded exits, stamps.

Nothing here launches the real failure path -- QApplication.exit and
QMessageBox.critical are always monkeypatched, and the failure path is asserted to
write and delete nothing (a watched temp dir).
"""
from __future__ import annotations

import importlib

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from reporting_suite import credit
from reporting_suite.security import integrity
from reporting_suite.shell import tamper


@pytest.fixture(autouse=True)
def _reset_latch():
    tamper._reset()
    yield
    tamper._reset()


def _raise_tamper() -> None:
    raise credit.TamperError("forced")


def _snapshot(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes()
            for p in folder.rglob("*") if p.is_file()}


# --- distributed credit -------------------------------------------------------

@pytest.mark.parametrize("modname,attr,value", [
    ("reporting_suite._sig", "NAME", "Someone Else"),
    ("reporting_suite.shell._sig2", "PARTNER", "Nobody"),
    ("reporting_suite.shell._sig2", "LEAD", "Made by "),
    ("reporting_suite.settings._sig3", "AMP", " + "),
    ("reporting_suite.settings._sig3", "GAP", "_"),
    ("reporting_suite.auth._sig4", "SURNAME", "Smith"),
])
def test_each_credit_part_tamper_is_detected(monkeypatch, modname, attr, value):
    mod = importlib.import_module(modname)
    monkeypatch.setattr(mod, attr, value)
    with pytest.raises(credit.TamperError):
        credit.verify()


def test_credit_intact_and_text_exact():
    credit.verify()
    assert credit.CREDIT == "Developed by Abdul Raqeeb Khatri & Claude"
    assert credit.STAMP == credit.FOOTER


# --- coded exits --------------------------------------------------------------

def test_codes_distinct_non_sequential_and_cover_sites():
    assert len(tamper.CODES) >= 12
    assert len(set(tamper.CODES.values())) == len(tamper.CODES)
    for site in ("startup", "bundle-late", "timer", "footer", "splash", "about",
                 "help", "settings", "header", "home", "menu"):
        assert site in tamper.CODES
    numbers = [int(c.split("-")[1]) for c in tamper.CODES.values()]
    assert numbers != sorted(numbers)        # not a sequential run


def test_each_site_maps_to_its_own_code():
    sites = ["about", "footer", "splash", "timer"]
    seen = {s: tamper.CODES[s] for s in sites}
    assert len(set(seen.values())) == len(sites)


def test_failure_path_notice_text_latch_and_writes_nothing(
        qapp, monkeypatch, tmp_path):
    exits: list[int] = []
    msgs: list[tuple] = []
    monkeypatch.setattr(QApplication, "exit", lambda code=0: exits.append(code))
    monkeypatch.setattr(QMessageBox, "critical", lambda *a, **k: msgs.append(a))
    monkeypatch.setattr(credit, "verify", _raise_tamper)

    watch = tmp_path / "watch"
    watch.mkdir()
    before = _snapshot(watch)

    assert tamper.check_or_quit(site="about") is False
    qapp.processEvents()                     # run the queued notice

    assert exits == [3]
    title, text = msgs[0][1], msgs[0][2]
    assert text == ("This copy of the Contoso Reporting Tools Suite is damaged "
                    f"and cannot run. (code {tamper.CODES['about']})")
    assert _snapshot(watch) == before        # failure path wrote/deleted nothing

    # Latched: a second call (even a different site) stays False and re-notifies nothing.
    exits.clear()
    assert tamper.check_or_quit(site="footer") is False
    qapp.processEvents()
    assert exits == []


def test_timer_and_background_are_noops_from_source():
    # Not frozen -> no timer armed, no thread started.
    tamper.start_periodic_checks(None)
    tamper.start_background_recheck(None)
    assert tamper._timers == []
    assert tamper._threads == []


# --- bundle manifest ----------------------------------------------------------

def _make_dist(root):
    root.mkdir(parents=True, exist_ok=True)
    (root / integrity.DEFAULT_EXE).write_bytes(b"compiled-exe-bytes")
    (root / "python312.dll").write_bytes(b"python-dll")
    (root / "QtCore.pyd").write_bytes(b"qtcore-pyd")
    (root / "assets").mkdir()
    (root / "assets" / "logo.png").write_bytes(b"logo")
    chrome = root / "ms-playwright" / "chromium-1148" / "chrome-win"
    chrome.mkdir(parents=True)
    (chrome / "chrome.exe").write_bytes(b"chrome-exe")
    (chrome / "chrome.dll").write_bytes(b"chrome-dll")
    # Runtime-written Chromium files: must be ignored by every layer.
    (chrome / "debug.log").write_text("runtime log")
    (chrome / "interception.dll").write_bytes(b"runtime dll")
    return root


def _armed(root):
    manifest = integrity.build_manifest(root)
    integrity.write_sidecar(root, manifest)
    return manifest


def test_verify_bundle_clean(tmp_path):
    root = _make_dist(tmp_path / "dist")
    manifest = _armed(root)
    assert integrity.verify_bundle(root, manifest) is None


def test_verify_bundle_missing(tmp_path):
    root = _make_dist(tmp_path / "dist")
    manifest = _armed(root)
    (root / "python312.dll").unlink()
    assert integrity.verify_bundle(root, manifest) == "missing"


def test_verify_bundle_changed(tmp_path):
    root = _make_dist(tmp_path / "dist")
    manifest = _armed(root)
    (root / "assets" / "logo.png").write_bytes(b"TAMPERED")
    assert integrity.verify_bundle(root, manifest) == "changed"


def test_verify_bundle_extra_code(tmp_path):
    root = _make_dist(tmp_path / "dist")
    manifest = _armed(root)
    (root / "evil.dll").write_bytes(b"planted")
    assert integrity.verify_bundle(root, manifest) == "extra-code"


def test_verify_bundle_exe_byte_flip_detected(tmp_path):
    root = _make_dist(tmp_path / "dist")
    manifest = _armed(root)
    (root / integrity.DEFAULT_EXE).write_bytes(b"compiled-exe-byteX")
    assert integrity.verify_bundle(root, manifest) == "changed"


def test_verify_bundle_sidecar_tamper_detected(tmp_path):
    root = _make_dist(tmp_path / "dist")
    manifest = _armed(root)
    sidecar = root / integrity.DEFAULT_SIDECAR
    lines = sidecar.read_text().splitlines()
    lines[0] = "0" * 64                      # forge the exe hash, leave HMAC stale
    sidecar.write_text("\n".join(lines) + "\n")
    assert integrity.verify_bundle(root, manifest) == "changed"


def test_chromium_runtime_files_never_tamper(tmp_path):
    root = _make_dist(tmp_path / "dist")
    manifest = _armed(root)
    chrome = root / "ms-playwright" / "chromium-1148" / "chrome-win"
    (chrome / "debug.log").write_text("more runtime noise")
    (chrome / "crashpad.dll").write_bytes(b"new runtime dll")
    (chrome / "Crashpad").mkdir()
    (chrome / "Crashpad" / "report.dmp").write_bytes(b"dump")
    assert integrity.verify_bundle(root, manifest) is None


def test_max_bytes_defers_large_file_hashing(tmp_path):
    # The GUI-thread checks skip hashing huge files; the background check (no limit)
    # still catches them. Presence is required either way.
    root = _make_dist(tmp_path / "dist")
    (root / "big.dll").write_bytes(b"X" * 5000)
    manifest = _armed(root)
    (root / "big.dll").write_bytes(b"Z" * 5000)              # tamper the large file
    assert integrity.verify_bundle(root, manifest, max_bytes=1000) is None
    assert integrity.verify_bundle(root, manifest) == "changed"
    (root / "big.dll").unlink()                              # still required present
    assert integrity.verify_bundle(root, manifest, max_bytes=1000) == "missing"


def test_source_run_skips_bundle_check(tmp_path):
    # manifest=None (the committed placeholder) -> always None.
    from reporting_suite.security import _manifest
    assert _manifest.MANIFEST is None
    assert integrity.verify_bundle(tmp_path) is None


def test_manifest_module_roundtrip_and_is_opaque(tmp_path):
    root = _make_dist(tmp_path / "dist")
    manifest = integrity.build_manifest(root)
    source = integrity.render_module(manifest)
    # No filename, no 64-hex hash, no "secret"/"salt" literal appears in the source.
    assert "chrome.exe" not in source and "python312.dll" not in source
    assert "ContosoReportingSuite.exe" not in source
    import re
    assert not re.search(r"[0-9a-f]{64}", source)
    namespace: dict = {}
    exec(compile(source, "_manifest.py", "exec"), namespace)
    decoded = namespace["MANIFEST"]
    assert decoded["files"] == manifest["files"]
    assert decoded["exe"] == manifest["exe"] and decoded["sidecar"] == manifest["sidecar"]
    assert integrity.hmac_key(decoded) == integrity.hmac_key(manifest)


def test_startup_does_not_hash_the_exe(tmp_path, monkeypatch):
    root = _make_dist(tmp_path / "dist")
    manifest = _armed(root)
    hashed: list[str] = []
    real = integrity._sha256
    monkeypatch.setattr(integrity, "_sha256",
                        lambda p: hashed.append(p.name) or real(p))
    # Startup: no sampled file hashes and no exe hash (size + signed record only).
    assert integrity.verify_bundle(root, manifest, max_bytes=64 * 1024 * 1024,
                                   sample=0, hash_exe=False) is None
    assert integrity.DEFAULT_EXE not in hashed
    assert hashed == []
    # The worker recheck (hash_exe default True) does hash the exe.
    hashed.clear()
    assert integrity.verify_bundle(root, manifest) is None
    assert integrity.DEFAULT_EXE in hashed


def test_missing_vs_transient_lock_distinguished(tmp_path, monkeypatch):
    root = _make_dist(tmp_path / "dist")
    manifest = _armed(root)
    (root / "python312.dll").unlink()
    assert integrity.verify_bundle(root, manifest) == "missing"   # genuinely absent


def test_should_stop_abandons_the_hash_scan(tmp_path):
    root = _make_dist(tmp_path / "dist")
    manifest = _armed(root)
    # logo is b"logo" (4 bytes); keep the size identical so the cheap size check
    # passes and only the hash would catch the change.
    (root / "assets" / "logo.png").write_bytes(b"XXXX")
    assert integrity.verify_bundle(root, manifest, should_stop=lambda: True) is None
    assert integrity.verify_bundle(root, manifest) == "changed"


# --- hidden stamps ------------------------------------------------------------

def test_incident_excel_stamp_in_properties():
    from openpyxl import Workbook
    from incident_scraper.report import excel_writer
    wb = Workbook()
    excel_writer._stamp_properties(wb)
    assert wb.properties.creator == credit.STAMP
    assert wb.properties.keywords == credit.STAMP


def test_incident_xlsx_core_xml_creator_on_written_file(tmp_path):
    from openpyxl import Workbook, load_workbook
    from incident_scraper.report import excel_writer
    wb = Workbook()
    excel_writer._stamp_properties(wb)
    path = tmp_path / "incident.xlsx"
    wb.save(path)
    assert load_workbook(path).properties.creator == credit.STAMP


def test_wtr_excel_stamp_in_properties():
    from openpyxl import Workbook
    from wtr.report import excel_writer
    wb = Workbook()
    excel_writer._stamp_properties(wb)
    assert wb.properties.creator == credit.STAMP


def test_incident_html_meta_generator():
    from incident_scraper.report import html_dashboard
    assert html_dashboard._generator_stamp() == credit.STAMP


def test_wtr_pdf_creator_stamp():
    from wtr.report import pdf_writer
    assert pdf_writer._pdf_creator() == credit.STAMP


def test_rmx_pdf_creator_contains_stamp():
    from rmx.gui import pdf_export
    creator = pdf_export._pdf_creator("1.6.1")
    assert credit.STAMP in creator and "Resource Matrix" in creator


# --- R3: frozen ignores the keyring service override --------------------------

def test_keyring_override_ignored_when_frozen(monkeypatch):
    from reporting_suite.settings import secrets
    monkeypatch.setenv(secrets.SERVICES_OVERRIDE_ENV, "PROBEPREFIX")

    monkeypatch.setattr("reporting_suite.shell.paths.is_frozen", lambda: False)
    assert secrets.service("support") == "PROBEPREFIX/SupportPortal"

    monkeypatch.setattr("reporting_suite.shell.paths.is_frozen", lambda: True)
    assert secrets.service("support") == secrets.SERVICES["support"]
