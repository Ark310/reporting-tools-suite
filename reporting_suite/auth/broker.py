"""Holds one signed-in portal session per portal, in memory, for this launch."""
from __future__ import annotations
import threading
from typing import Callable

from reporting_suite.auth import progress

class SignInCancelled(Exception):
    """The operator cancelled (or never answered) the sign-in prompt."""

class SessionBroker:
    def __init__(self, sign_in: dict[str, Callable[[], dict]]):
        self._sign_in = dict(sign_in)
        self._states: dict[str, dict] = {}
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()
        self._done: dict[str, int] = {}
        self._failure: dict[str, tuple[int, BaseException]] = {}
        self.on_change: list[Callable[[str, bool], None]] = []
        # (portal, state, detail). "signing_in" is delivered while the portal lock is
        # held: listeners must be quick and must not call get_state or invalidate
        # (queued Qt signal emits are fine). Other states arrive after the lock is released.
        self.on_progress: list[Callable[[str, str, str], None]] = []

    def _progress(self, portal, state, detail=""):
        """Tell listeners (this broker's, then the shared progress list). Never under a lock."""
        for cb in list(self.on_progress):
            try: cb(portal, state, detail)
            except Exception: pass
        progress.emit(portal, state, detail)

    def _lock(self, portal):
        with self._guard:
            return self._locks.setdefault(portal, threading.Lock())

    def _notify(self, portal, signed_in):
        for cb in list(self.on_change):
            try: cb(portal, signed_in)
            except Exception: pass

    def peek(self, portal):
        return self._states.get(portal)

    def store(self, portal, state):
        self._states[portal] = state; self._notify(portal, True)

    def get_state(self, portal):
        ticket = self._done.get(portal, 0)  # attempts finished before we began waiting
        if portal in self._states:
            return self._states[portal]
        try:
            with self._lock(portal):
                if portal in self._states:
                    state = self._states[portal]
                    cached = True
                else:
                    cached = False
                    failed = self._failure.get(portal)
                    if failed and failed[0] > ticket:
                        raise failed[1]  # an attempt we waited on failed: share it, don't re-prompt
                    # Delivered under the portal lock, right before the sign-in runs.
                    self._progress(portal, "signing_in")
                    try:
                        state = self._sign_in[portal]()
                    except BaseException as e:
                        n = self._done.get(portal, 0) + 1
                        self._done[portal] = n
                        self._failure[portal] = (n, e)
                        raise
                    self._done[portal] = self._done.get(portal, 0) + 1
                    self._failure.pop(portal, None)
                    self._states[portal] = state
        except BaseException as e:
            self._report_failure(portal, e)
            raise
        self._progress(portal, "signed_in")
        if not cached:
            self._notify(portal, True)
        return state

    def _report_failure(self, portal, exc):
        if isinstance(exc, SignInCancelled):
            self._progress(portal, "cancelled")
            return
        try:
            from reporting_suite.auth.errors import friendly_error
            text = friendly_error(exc)
        except Exception:       # noqa: BLE001 - always report, never mask the original error
            text = "Sign-in failed."
        self._progress(portal, "failed", text)

    def invalidate(self, portal, stale):
        with self._lock(portal):
            if self._states.get(portal) is stale:
                del self._states[portal]
            else:
                return
        self._notify(portal, False)

    def clear(self):
        for p, st in list(self._states.items()):
            self.invalidate(p, st)
