"""Unit tests for the golden harness's canonicalisation and xlsx reading.

Synthetic data only. No output carries the credit marker yet (Task 14 adds it),
so these tests are the only evidence that the marker filtering behaves.
"""
from __future__ import annotations

import importlib.util
import json
import math
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent


def _load_capture():
    spec = importlib.util.spec_from_file_location("golden_capture", HERE / "capture.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cap = _load_capture()
MARK = "Developed by Abdul Raqeeb Khatri & Claude"
FOOTER = f"Resource Matrix v1.6.1 · Contoso Reporting Tools Suite v2.0.0 · {MARK}"


def test_marker_constant_is_verbatim():
    assert cap.CREDIT_MARKER == MARK


# ----------------------------------------------------------- credit filtering

def test_string_that_is_only_the_marker_is_dropped_from_dicts_and_lists():
    assert cap.canonical({"a": 1, "credit": MARK}) == {"a": 1}
    assert cap.canonical(["x", MARK, "y"]) == ["x", "y"]
    assert cap.canonical(["x", f"  {FOOTER}\n"]) == ["x"]


def test_blob_containing_the_marker_is_not_dropped_whole():
    blob = "client,hours\nAcme,12.5\nBeta,3\n" + FOOTER + "\n"
    out = cap.canonical({"csv": blob})
    assert "csv" in out, "a data blob must never vanish because it holds a credit line"
    assert "Acme,12.5" in out["csv"] and "Beta,3" in out["csv"]
    assert MARK not in out["csv"]
    # Same data with and without the credit line canonicalises identically.
    assert out == cap.canonical({"csv": "client,hours\nAcme,12.5\nBeta,3\n"})


def test_long_single_line_blob_with_marker_is_kept_so_it_shows_as_a_diff():
    blob = json.dumps({"rows": [{"hours": i * 1.5} for i in range(200)], "c": MARK})
    out = cap.canonical([blob])
    assert out == [blob], "a long line is data; it must be kept, not silently dropped"


def test_marker_inside_nested_structures():
    data = {"sheet": [["Name", "Hours"], ["A", 1.0]], "meta": {"footer": FOOTER, "n": 2}}
    assert cap.canonical(data) == {"meta": {"n": 2}, "sheet": [["Name", "Hours"], ["A", 1.0]]}


def test_strings_without_marker_are_untouched():
    assert cap.canonical("Developed by someone else") == "Developed by someone else"
    assert cap.canonical("line1\nline2\n") == "line1\nline2\n"


# ------------------------------------------------------------- normalisation

class Colour(Enum):
    RED = "red"


@dataclass(frozen=True)
class Inner:
    hours: float
    capacity: float

    @property
    def utilisation(self) -> float:
        return self.hours / self.capacity

    @property
    def broken(self) -> float:
        raise ZeroDivisionError("nope")


@dataclass
class Outer:
    when: date
    items: list = field(default_factory=list)
    tags: frozenset = frozenset()
    colour: Colour = Colour.RED


def test_dataclass_fields_and_properties_are_captured():
    out = cap.canonical(Outer(date(2026, 9, 1), [Inner(7.0, 14.0)], frozenset({"b", "a"})))
    assert out["when"] == "2026-09-01"
    assert out["tags"] == ["a", "b"]
    assert out["colour"] == "Colour.RED"
    inner = out["items"][0]
    assert inner["hours"] == 7.0 and inner["utilisation"] == 0.5
    assert inner["broken"] == "<raises ZeroDivisionError>"


def test_scalars():
    assert cap.canonical(Decimal("247.33")) == "Decimal:247.33"
    assert cap.canonical(datetime(2026, 1, 2, 3, 4, 5)) == "2026-01-02T03:04:05"
    assert cap.canonical(0.1 + 0.2) == 0.3
    assert cap.canonical(float("nan")) == "NaN"
    assert cap.canonical(-math.inf) == "-Infinity"
    assert cap.canonical(True) is True
    assert cap.canonical({2: "b", 1: "a"}) == {"1": "a", "2": "b"}


def test_unknown_types_fail_loudly_instead_of_repr():
    with pytest.raises(TypeError):
        cap.canonical(object())


# ------------------------------------------------------------------- xlsx

def _workbook(path: Path, rows_by_sheet: dict) -> Path:
    from openpyxl import Workbook
    wb = Workbook()
    wb.remove(wb.active)
    for title, rows in rows_by_sheet.items():
        ws = wb.create_sheet(title)
        for r, row in enumerate(rows, start=1):
            for c, value in enumerate(row, start=1):
                if value is not None:
                    ws.cell(row=r, column=c, value=value)
    wb.save(path)
    return path


def test_xlsx_drops_credit_rows_and_trailing_empty_rows(tmp_path):
    plain = _workbook(tmp_path / "plain.xlsx", {
        "Summary": [["Name", "Hours"], ["A", 1.5], ["B", "=B2*2"]],
        "Other": [["x"]],
    })
    credited = _workbook(tmp_path / "credited.xlsx", {
        "Summary": [["Name", "Hours"], ["A", 1.5], ["B", "=B2*2"],
                    [None, None], [None, None, None, None, FOOTER], [None]],
        "Other": [["x"], [MARK]],
    })
    a, b = cap.xlsx_values(plain), cap.xlsx_values(credited)
    assert a == b
    assert a["sheets"]["Summary"] == [["Name", "Hours"], ["A", 1.5], ["B", "=B2*2"]]
    assert a["sheetnames"] == ["Summary", "Other"]


def test_xlsx_keeps_interior_empty_rows_and_real_data(tmp_path):
    path = _workbook(tmp_path / "gap.xlsx", {
        "S": [["h"], [None], ["after gap", date(2026, 1, 5)]]})
    out = cap.canonical(cap.xlsx_values(path))
    assert out["sheets"]["S"] == [["h"], [], ["after gap", "2026-01-05T00:00:00"]]


def test_xlsx_credit_row_with_data_in_it_is_dropped_only_that_row(tmp_path):
    path = _workbook(tmp_path / "mixed.xlsx", {
        "S": [["h", "v"], ["row", 3], ["footer", FOOTER], ["tail", 4]]})
    out = cap.xlsx_values(path)
    assert out["sheets"]["S"] == [["h", "v"], ["row", 3], ["tail", 4]]


# --------------------------------------------------------- incident html data

def test_html_data_extracts_only_the_json_payload():
    payload = {"slices": {"all": {"kpis": {"total": 2}}}, "tree": {},
               "labels": {"all": "All"}, "palette": {"brand": "#123456"}}
    html = ("<html><body><h1>Title v1</h1>"
            f"<p>{FOOTER}</p>"
            '<script type="application/json" id="slice-data">'
            + json.dumps(payload).replace("<", "\\u003c") +
            "</script><script>var x = 1;</script></body></html>")
    out = cap.html_data(html)
    assert out == {"slice-data": {"slices": {"all": {"kpis": {"total": 2}}},
                                  "tree": {}, "labels": {"all": "All"}}}


def test_html_data_refuses_a_page_without_the_payload():
    with pytest.raises(ValueError):
        cap.html_data("<html><body>no data</body></html>")
