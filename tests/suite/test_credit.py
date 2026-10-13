import hashlib
import pytest
from reporting_suite import credit

def test_credit_text_exact():
    assert credit.CREDIT == "Developed by Abdul Raqeeb Khatri & Claude"
    assert credit.FOOTER == ("Contoso Reporting Tools Suite v2.0.0 · "
                             "Developed by Abdul Raqeeb Khatri & Claude")

def test_verify_passes_untouched():
    credit.verify()

def test_verify_detects_changed_part(monkeypatch):
    from reporting_suite import _sig
    monkeypatch.setattr(_sig, "NAME", "Someone Else")
    with pytest.raises(credit.TamperError):
        credit.verify()

def test_verify_detects_changed_hash(monkeypatch):
    monkeypatch.setattr(credit, "_EXPECTED", "0" * 64)
    with pytest.raises(credit.TamperError):
        credit.verify()

def test_report_line():
    assert credit.credit_line_for_reports("Resource Matrix", "1.6.1") == (
        "Resource Matrix v1.6.1 · Contoso Reporting Tools Suite v2.0.0 · "
        "Developed by Abdul Raqeeb Khatri & Claude")
