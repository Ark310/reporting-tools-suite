"""Sign-in progress events, shared by the broker and the Reports-portal sign-ins.

States: signing_in, waiting_code, code_submitted, signed_in, failed, cancelled.
Listeners are called as (portal, state, detail) on whatever thread emits; they
must hop to the GUI thread themselves. Never call emit while holding a lock.
"""
from __future__ import annotations

from typing import Callable

STATES = ("signing_in", "waiting_code", "code_submitted", "signed_in", "failed", "cancelled")

on_progress: list[Callable[[str, str, str], None]] = []


def emit(portal: str, state: str, detail: str = "") -> None:
    for cb in list(on_progress):
        try:
            cb(portal, state, detail)
        except Exception:       # noqa: BLE001 - a listener never breaks a sign-in
            pass
