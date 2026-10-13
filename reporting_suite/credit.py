"""Credit line and its integrity check. The parts live in separate modules; the
assembled line must match a fixed SHA-256, and every module that renders it
re-checks before drawing."""
from __future__ import annotations

import hashlib

from reporting_suite import PRODUCT_NAME, SUITE_VERSION, _sig
from reporting_suite.shell import _sig2

_EXPECTED = "bae2a2f3b8a4b19f66927787b0ec64151d566adc4291e0d5a78f085746952205"


class TamperError(RuntimeError):
    pass


def _assemble() -> str:
    return f"{_sig2.LEAD}{_sig.NAME} & {_sig2.PARTNER}"


CREDIT = _assemble()
FOOTER = f"{PRODUCT_NAME} v{SUITE_VERSION} · {CREDIT}"


def verify() -> None:
    line = _assemble()
    if hashlib.sha256(line.encode("utf-8")).hexdigest() != _EXPECTED or line != CREDIT:
        raise TamperError("This copy of the Contoso Reporting Tools Suite has been modified.")


def credit_line_for_reports(app_name: str, app_version: str) -> str:
    verify()
    return f"{app_name} v{app_version} · {PRODUCT_NAME} v{SUITE_VERSION} · {CREDIT}"
