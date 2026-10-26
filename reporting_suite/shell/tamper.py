"""Reacts to a failed integrity check: notice, then exit (once).

Two things are checked: the distributed credit line (cheap, every call) and, for
the heavy sites, the bundle manifest (``security.integrity``). The response to any
failure is identical and minimal -- show a modal notice carrying a per-site code,
then ``QApplication.exit(3)``. Nothing is written or deleted; the only reaction to
tampering is refusing to run. This is made deliberately hard and annoying to
bypass, not impossible.

The periodic timer and the background re-check only arm in a frozen build, so the
test suite (which creates many windows from source) never trips them. Under a
source run the manifest is ``None`` and the bundle check is skipped.
"""
from __future__ import annotations

import os
import random

from PySide6.QtCore import QThread, QTimer, Signal
from PySide6.QtWidgets import QApplication, QMessageBox

from reporting_suite import credit
from reporting_suite.security import integrity
from reporting_suite.shell import paths

TITLE = "Contoso Reporting Tools Suite"
MESSAGE = ("This copy of the Contoso Reporting Tools Suite is damaged and "
           "cannot run. (code {code})")

# Per-site exit codes. At least twelve, deliberately non-sequential, so a message
# a user reports maps back to the exact check that tripped without revealing the
# order of the checks.
CODES: dict[str, str] = {
    "startup": "DRS-4127",
    "bundle-startup": "DRS-7310",
    "bundle-late": "DRS-2956",
    "timer": "DRS-8041",
    "footer": "DRS-3390",
    "splash": "DRS-6612",
    "about": "DRS-1574",
    "help": "DRS-9203",
    "settings": "DRS-5068",
    "header": "DRS-2741",
    "home": "DRS-8829",
    "report": "DRS-4455",
    "menu": "DRS-6137",
    "unknown": "DRS-3012",
}

# Sites that re-hash the bundle. The others only re-check the (cheap) credit line,
# so frequent callers like the footer paint do not re-hash every DLL. These run on
# the GUI thread, so they skip hashing the ~400 MB Chromium binaries (still required
# to be present); the off-thread background re-check hashes those in full.
_HEAVY_SITES = frozenset({"startup", "timer"})
_GUI_MAX_BYTES = 64 * 1024 * 1024

# Test-only: auto-dismiss the modal notice in a frozen smoke run. It never weakens
# the check -- the verdict is already decided and exit(3) still happens; it only
# stops the modal blocking the process.
AUTODISMISS_ENV = "SUITE_TAMPER_AUTODISMISS"
# Test-only: keep the periodic timer and background thread from arming even in a
# frozen build (lets a smoke isolate one layer).
DISABLE_TIMERS_ENV = "SUITE_TAMPER_DISABLE_TIMERS"

_tampered = False
_verified = False
_timers: list[QTimer] = []
_threads: list[QThread] = []


def _reset() -> None:
    """Clear the latch, the success cache and any timers/threads (tests only)."""
    global _tampered, _verified
    _tampered = _verified = False
    _timers.clear()
    _threads.clear()


def _notify(parent, code: str) -> None:
    text = MESSAGE.format(code=code)
    if os.environ.get(AUTODISMISS_ENV):
        box = QMessageBox(QMessageBox.Icon.Critical, TITLE, text, parent=parent)
        box.show()
        box.raise_()
        QApplication.processEvents()
        box.close()
    else:
        QMessageBox.critical(parent, TITLE, text)
    QApplication.exit(3)


def _trip(parent, site: str) -> None:
    global _tampered
    if _tampered:
        return
    _tampered = True
    code = CODES.get(site, CODES["unknown"])
    QTimer.singleShot(0, lambda: _notify(parent, code))


def _run_check(site: str) -> None:
    """Raise credit.TamperError on any failure (reads only, writes nothing)."""
    credit.verify()
    if site in _HEAVY_SITES:
        verdict = integrity.verify_bundle(paths.bundle_root(), max_bytes=_GUI_MAX_BYTES)
        if verdict is not None:
            raise credit.TamperError(f"bundle-{verdict}")


def check_or_quit(parent=None, *, site: str = "unknown") -> bool:
    """True if intact; otherwise show a coded notice, exit(3), return False.

    A successful credit result is cached so frequent cheap callers (the footer
    paint, dialog opens) do not re-verify every time. The heavy sites -- startup,
    the periodic timer and the background re-check -- bypass the cache and always
    re-hash the bundle, so runtime tampering is still caught.
    """
    global _verified
    if _tampered:
        return False
    if _verified and site not in _HEAVY_SITES:
        return True
    try:
        _run_check(site)
    except credit.TamperError:
        _trip(parent, site)
        return False
    _verified = True
    return True


# --- periodic + background re-checks (frozen build only) ----------------------

def _disabled() -> bool:
    return not paths.is_frozen() or bool(os.environ.get(DISABLE_TIMERS_ENV))


def start_periodic_checks(window=None) -> None:
    """Arm a single QTimer at a random 120-300 s interval (frozen build only)."""
    if _disabled():
        return
    timer = QTimer(window)
    timer.setInterval(random.randint(120_000, 300_000))
    timer.timeout.connect(lambda: check_or_quit(window, site="timer"))
    timer.start()
    _timers.append(timer)


class _BundleRecheck(QThread):
    """Re-hashes the bundle off the GUI thread; emits the verdict (or None)."""
    done = Signal(object)

    def run(self) -> None:
        verdict = None
        try:
            credit.verify()
            verdict = integrity.verify_bundle(paths.bundle_root())
        except credit.TamperError:
            verdict = "credit"
        except Exception:
            verdict = None
        self.done.emit(verdict)


def start_background_recheck(window=None) -> None:
    """After a random 20-40 s, re-hash the bundle on a worker thread and marshal
    the verdict back to the GUI thread (frozen build only)."""
    if _disabled():
        return
    QTimer.singleShot(random.randint(20_000, 40_000),
                      lambda: _launch_recheck(window))


def _launch_recheck(window) -> None:
    if _tampered:
        return
    thread = _BundleRecheck()
    thread.done.connect(lambda verdict: _on_recheck(window, verdict))
    thread.finished.connect(thread.deleteLater)
    _threads.append(thread)
    thread.start()


def _on_recheck(window, verdict) -> None:
    if verdict is not None:
        _trip(window, "bundle-late")
