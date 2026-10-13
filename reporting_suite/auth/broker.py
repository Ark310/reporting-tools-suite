"""Holds one signed-in portal session per portal, in memory, for this launch."""
from __future__ import annotations
import threading
from typing import Callable

class SignInCancelled(Exception):
    """The operator cancelled (or never answered) the sign-in prompt."""

class SessionBroker:
    def __init__(self, sign_in: dict[str, Callable[[], dict]]):
        self._sign_in = dict(sign_in)
        self._states: dict[str, dict] = {}
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()
        self.on_change: list[Callable[[str, bool], None]] = []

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
        with self._lock(portal):
            if portal in self._states:
                return self._states[portal]
            state = self._sign_in[portal]()
            self._states[portal] = state
        self._notify(portal, True)
        return state

    def invalidate(self, portal, stale):
        with self._lock(portal):
            if self._states.get(portal) is stale:
                del self._states[portal]
            else:
                return
        self._notify(portal, False)

    def clear(self):
        for p in list(self._states):
            self.invalidate(p, self._states[p])
