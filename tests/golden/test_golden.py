"""The suite's copy of each app must produce exactly what the original produced.

The baseline is captured from ../Projects to Compile by
    python tests/golden/capture.py --source original --out tests/golden/.data/baseline
and is real data, so it lives only on machines that have it (gitignored). Without
it these tests skip; with it, a missing or thin baseline FAILS rather than passing.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
BASE = HERE / ".data" / "baseline"
APPS = ["incident", "rmx", "wtr", "downloader"]


def _load_capture():
    spec = importlib.util.spec_from_file_location("golden_capture", HERE / "capture.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


capture = _load_capture()
needs_baseline = pytest.mark.skipif(not BASE.exists(),
                                    reason="no golden baseline captured on this machine")


@needs_baseline
@pytest.mark.parametrize("app", APPS)
def test_baseline_is_substantive(app):
    path = BASE / f"{app}.json"
    assert path.exists(), f"baseline for {app} is missing"
    assert path.stat().st_size > 1024, f"{app} baseline is only {path.stat().st_size} bytes"
    data = json.loads(path.read_text("utf-8"))
    assert capture.nonzero_numbers(data) >= capture.MIN_NONZERO_NUMBERS[app], \
        f"{app} baseline carries too few non-zero metric values"
    assert capture.substance_problems(app, path) == []


@needs_baseline
@pytest.mark.parametrize("app", APPS)
def test_app_matches_baseline(app, tmp_path):
    out = tmp_path / f"{app}.json"
    capture.run_child(app, "suite", out)
    assert capture.substance_problems(app, out) == [], "suite capture is too thin to compare"
    got = json.loads(out.read_text("utf-8"))
    want = json.loads((BASE / f"{app}.json").read_text("utf-8"))
    if got != want:
        pytest.fail(f"{app}: suite output differs from the original's at "
                    f"{_first_difference(want, got)}", pytrace=False)


def _first_difference(want, got, path="$"):
    """Where two canonical trees first diverge. Values are not echoed: real data."""
    if type(want) is not type(got):
        return f"{path} (type {type(want).__name__} -> {type(got).__name__})"
    if isinstance(want, dict):
        for key in sorted(set(want) | set(got)):
            if key not in want or key not in got:
                return f"{path}.{key} ({'added' if key not in want else 'removed'})"
            if want[key] != got[key]:
                return _first_difference(want[key], got[key], f"{path}.{key}")
    if isinstance(want, list):
        if len(want) != len(got):
            return f"{path} (length {len(want)} -> {len(got)})"
        for i, (a, b) in enumerate(zip(want, got)):
            if a != b:
                return _first_difference(a, b, f"{path}[{i}]")
    return path
