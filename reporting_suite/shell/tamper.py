"""Reacts to a failed integrity check: notice, then exit (once).

Two things are checked: the distributed credit line (cheap, every call) and the
bundle manifest (``security.integrity``). The response to any failure is identical
and minimal -- a modal notice carrying a per-site code, then
``QApplication.exit(3)``. Nothing is written or deleted; the only reaction to
tampering is refusing to run. This is made deliberately hard and annoying to
bypass, not impossible.

Hashing cost is kept off the GUI thread: the blocking startup check only verifies
presence + size of every file, the sidecar HMAC, the extra-code scan and a small
random sample of hashes (sub-second). The full hash runs on a background worker a
short while later and on the periodic timer, with the verdict marshalled back to
the GUI thread. The timer and background worker only arm in a frozen build, so the
test suite (which creates many windows from source) never trips them; under a
source run the manifest is ``None`` and the bundle check is skipped.
"""
from __future__ import annotations

import os
import random
import threading

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication, QMessageBox

from reporting_suite import credit
from reporting_suite.security import integrity
from reporting_suite.shell import paths

TITLE = "Contoso Reporting Tools Suite"
MESSAGE = ("This copy of the Contoso Reporting Tools Suite is damaged and "
           "cannot run. (code {code})")

# Per-site exit codes, deliberately non-sequential, so a code a user reports maps
# back to the exact check that tripped. Every code is wired to a real site.
CODES: dict[str, str] = {
    "startup": "DRS-4127",
    "bundle-late": "DRS-2956",
    "timer": "DRS-8041",
    "footer": "DRS-3390",
    "splash": "DRS-6612",
    "about": "DRS-1574",
    "help": "DRS-9203",
    "settings": "DRS-5068",
    "header": "DRS-2741",
    "home": "DRS-8829",
    "menu": "DRS-6137",
    "unknown": "DRS-3012",
}

# Only startup runs a bundle check on the GUI thread, and only a cheap sampled one.
_GUI_MAX_BYTES = 64 * 1024 * 1024
_STARTUP_SAMPLE = 24

# Test-only: auto-dismiss the modal notice in a frozen smoke run. It never weakens
# the check -- the verdict is already decided and exit(3) still happens; it only
# stops the modal blocking the process.
AUTODISMISS_ENV = "SUITE_TAMPER_AUTODISMISS"
# Test-only: keep the periodic timer and background worker from arming even in a
# frozen build (lets a smoke isolate one layer).
DISABLE_TIMERS_ENV = "SUITE_TAMPER_DISABLE_TIMERS"
# Test-only: fire the background re-check almost immediately (so a smoke can quit
# while it is hashing). Does not change what the check does.
RECHECK_SOON_ENV = "SUITE_TAMPER_RECHECK_SOON"

_tampered = False
_verified = False
_timers: list[QTimer] = []
_threads: list[threading.Thread] = []
_stop = threading.Event()


def _reset() -> None:
    """Clear the latch, the success cache, the stop flag and any timers/threads."""
    global _tampered, _verified
    _tampered = _verified = False
    _stop.clear()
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
    """Raise credit.TamperError on any failure (reads only, writes nothing).

    Only startup touches the bundle, and only a fast sampled check on the GUI
    thread; the full hash happens off-thread (start_background_recheck / the timer).
    """
    credit.verify()
    if site == "startup":
        # Fast GUI-thread check: sizes + sidecar HMAC + a small hash sample; the exe's
        # full SHA-256 and the big files are left to the off-thread worker recheck.
        verdict = integrity.verify_bundle(paths.bundle_root(),
                                          max_bytes=_GUI_MAX_BYTES,
                                          sample=_STARTUP_SAMPLE, hash_exe=False)
        if verdict is not None:
            raise credit.TamperError(f"bundle-{verdict}")


def check_or_quit(parent=None, *, site: str = "unknown") -> bool:
    """True if intact; otherwise show a coded notice, exit(3), return False.

    A successful credit result is cached so frequent cheap callers (the footer
    paint, dialog opens) do not re-verify every time. Startup bypasses the cache to
    run its sampled bundle check.
    """
    global _verified
    if _tampered:
        return False
    if _verified and site != "startup":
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


def install_quit_guard(app) -> None:
    """Tell any running recheck worker to abandon its scan when the app quits, so a
    quit mid-hash exits cleanly instead of aborting the process."""
    app.aboutToQuit.connect(_stop.set)


def start_periodic_checks(window=None) -> None:
    """Arm a single QTimer at a random 120-300 s interval (frozen build only). Each
    tick runs a full re-check off the GUI thread."""
    if _disabled():
        return
    timer = QTimer(window)
    timer.setInterval(random.randint(120_000, 300_000))
    timer.timeout.connect(lambda: _launch_recheck(window, site="timer"))
    timer.start()
    _timers.append(timer)


def start_background_recheck(window=None) -> None:
    """After a random 20-40 s, re-hash the whole bundle on a worker thread and
    marshal the verdict back to the GUI thread (frozen build only)."""
    if _disabled():
        return
    delay = 500 if os.environ.get(RECHECK_SOON_ENV) else random.randint(20_000, 40_000)
    QTimer.singleShot(delay, lambda: _launch_recheck(window, site="bundle-late"))


class _Marshal(QObject):
    """Carries a worker verdict back to the GUI thread via a queued signal."""
    done = Signal(object, str)


def _recheck_worker(marshal: "_Marshal", site: str) -> None:
    verdict = None
    try:
        try:
            credit.verify()
            verdict = integrity.verify_bundle(paths.bundle_root(),
                                              should_stop=_stop.is_set)
        except credit.TamperError:
            verdict = "credit"
        # Emit inside the try: if the window (and its _Marshal child) was destroyed
        # at close, the emit raises in this daemon thread and is swallowed here.
        if not _stop.is_set():
            marshal.done.emit(verdict, site)
    except Exception:
        pass


def _launch_recheck(window, site: str) -> None:
    if _tampered or _stop.is_set():
        return
    marshal = _Marshal()
    marshal.done.connect(lambda verdict, s: _on_recheck(window, verdict, s))
    marshal.setParent(window)               # keep the marshaller alive
    # A daemon thread: if the app quits mid-hash it is torn down without the
    # process-abort a running QThread would cause; the worker also polls _stop.
    thread = threading.Thread(target=_recheck_worker, args=(marshal, site),
                              name=f"suite-recheck-{site}", daemon=True)
    _threads.append(thread)
    thread.start()


def _on_recheck(window, verdict, site: str) -> None:
    if verdict is not None and not _stop.is_set():
        _trip(window, site)
