import gc

import pytest


@pytest.fixture
def guard(qapp):
    from reporting_suite.shell import gc_guard
    was = gc.isenabled()
    g = gc_guard.install(qapp)
    try:
        yield g
    finally:
        g.timer.stop()
        if was:
            gc.enable()


def test_install_disables_auto_gc_and_starts_timer(guard, qapp):
    from reporting_suite.shell import gc_guard
    assert gc.isenabled() is False
    assert guard.timer.isActive() and guard.timer.interval() == gc_guard.INTERVAL_MS
    assert gc_guard.install(qapp) is guard          # idempotent


def test_tick_collects_highest_generation_over_threshold(guard, monkeypatch):
    collected = []
    monkeypatch.setattr(gc, "get_threshold", lambda: (700, 10, 10))
    monkeypatch.setattr(gc, "collect", lambda gen=2: collected.append(gen) or 0)
    monkeypatch.setattr(gc, "get_count", lambda: (701, 11, 3))
    assert guard._tick() == 1 and collected == [1]
    monkeypatch.setattr(gc, "get_count", lambda: (701, 2, 11))
    assert guard._tick() == 2 and collected == [1, 2]
    monkeypatch.setattr(gc, "get_count", lambda: (5, 2, 3))
    assert guard._tick() is None and collected == [1, 2]
