# Contoso Reporting Tools Suite v2.0.0 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship one Windows exe that hosts the four existing Contoso tools as tabs, with one shared 2FA sign-in per launch, keyring-backed Settings, uniform branding, an animated splash, hardened security, and a beginner-level PDF guide, without changing any app's functionality or metric calculations.

**Architecture:** A new `reporting_suite` package (shell, auth broker, settings, credit) wraps four copied app packages (`incident_scraper`, `rmx`, `wtr`, `report_downloader`) that live under `apps/` and keep their absolute imports via `sys.path`. Apps are changed only at their sign-in call sites, credential lookups, styling hooks, and the explicit §11 items. A golden-output harness runs each app's pipeline from the ORIGINAL project and from the suite copy and diffs the results.

**Tech Stack:** Python 3.12, PySide6 6.11.1, Playwright 1.49.0 (bundled Chromium), keyring 25.x (Windows Credential Manager), openpyxl, vaderSentiment, pywin32 308, Pillow, pytest 8.3.4, PyInstaller 6.11.1.

**Spec:** `docs/superpowers/specs/2026-10-13-contoso-reporting-suite-design.md`

## Global Constraints

- Suite version string: `2.0.0`, defined once in `reporting_suite/__init__.py` as `SUITE_VERSION`.
- Product name: `Contoso Reporting Tools Suite`.
- Credit text, verbatim: `Developed by Abdul Raqeeb Khatri & Claude`.
- Footer text, verbatim: `Contoso Reporting Tools Suite v2.0.0 · Developed by Abdul Raqeeb Khatri & Claude`.
- Palette: brand `#51639e`, brand-deep `#3f4f82`, warm `#de9b6f`, background `#eef1f7`, text `#1e2536`, muted `#6b7480`. Font: Segoe UI. Spacing unit: 4 px.
- Semantic colours keep their meaning: rmx red `#b3261e`, rmx amber `#a15c00`, and the WTR Excel highlight fills.
- Passwords live only in Windows Credential Manager, under the keyring services `ContosoReportingSuite/SupportPortal` and `ContosoReportingSuite/ReportsPortal`.
- Non-secret settings: `%APPDATA%\Contoso Reporting Suite\settings.json`.
- Logs: `%LOCALAPPDATA%\Contoso Reporting Suite\logs`. Default outputs: `Documents\Contoso Reports\<App>`.
- Portal sessions live in memory only and are never written to disk.
- The support-portal URL must be `https://` on host `portal.contoso.example` or a subdomain of it. The reports-portal URL must be on host `contoso.example` or a subdomain of it.
- The only permitted behaviour changes are spec §11 items 1–10. Anything else needs user approval.
- The original folders under `../Projects to Compile/` are never modified.
- No staff or client PII, credentials, recon data, sample outputs, raw CSVs or dev scripts are committed to git or bundled into the exe.
- Commit messages end with: `Co-Authored-By: Claude Opus 5.5 (1M context) <noreply@anthropic.com>`

## Review Focus

1. **Portal session expires between runs.** The user should get one new 2FA prompt, not a crash and not a silent scrape of the login page. Pinned in Task 5 (`test_attach_reprompts_when_landing_on_login`).
2. **Two apps start a portal run at the same moment while signed out.** Exactly one 2FA prompt should appear and both runs should proceed. Pinned in Task 5 (`test_concurrent_get_state_signs_in_once`).
3. **User cancels or ignores the 2FA dialog.** The run should end with a clear "sign-in cancelled" message, with no hung thread and the app still usable. Pinned in Task 5 (`test_cancel_raises_signin_cancelled`) and Task 9 (`test_code_prompt_timeout_returns_none`).
4. **Fresh PC with no keyring entries, or the vault is unavailable.** The user should be routed to Settings with no traceback. Pinned in Task 4 (`test_load_password_vault_error_returns_empty`) and Task 9 (`test_missing_credentials_routes_to_settings`).
5. **Password containing `%`, `&`, spaces, quotes or non-ASCII.** The keyring round-trip should keep it intact, and log redaction should catch both the raw and the URL-encoded form. Pinned in Task 4 (`test_roundtrip_special_password`) and Task 16 (`test_redact_url_encoded`).

---

## Phase A — Foundation

### Task 1: Scaffold the suite repo and get every original test green inside it

**Files:**
- Create: `requirements.txt`, `requirements-dev.txt`, `.gitignore`, `pytest.ini`, `conftest.py`, `reporting_suite/__init__.py`
- Create (copied): `apps/incident_scraper/`, `apps/rmx/`, `apps/wtr/`, `apps/report_downloader/`
- Create (copied): `tests/apps/incident/`, `tests/apps/rmx/`, `tests/apps/wtr/`, `tests/apps/downloader/`
- Create: `docs/test-baseline.md`

**Interfaces:**
- Produces: `apps/` on `sys.path` (root `conftest.py` and, later, `reporting_suite/__main__.py`). After this, `import wtr`, `import rmx`, `import incident_scraper` and `import report_downloader` all work from the suite root.
- Produces: `reporting_suite.SUITE_VERSION = "2.0.0"` and `reporting_suite.PRODUCT_NAME = "Contoso Reporting Tools Suite"`.

- [ ] **Step 1: Create the venv and pin dependencies.**

`requirements.txt`:
```
PySide6==6.11.1
playwright==1.49.0
keyring>=25,<26
openpyxl>=3.1.0
vaderSentiment==3.3.2
pywin32==308
Pillow>=10.0.0
```
`requirements-dev.txt`:
```
-r requirements.txt
pytest==8.3.4
pytest-asyncio>=0.23
pytest-mock==3.14.0
pyinstaller==6.11.1
```
Run:
```bash
cd suite
py -3.12 -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt
.venv/Scripts/python -m playwright install chromium
```
Expected: installs cleanly and `playwright install` downloads Chromium.

- [ ] **Step 2: Write `.gitignore`.** It keeps PII and build output out of git.

```
.venv/
__pycache__/
*.pyc
.pytest_cache/
build/out/
dist/
*.spec.bak
# PII / runtime data — never commit
tests/golden/.data/
docs/user-guide/raw-screens/
output/
**/state/
*.log
client_key.json
.playwright-mcp/
```

- [ ] **Step 3: Copy the app packages and their tests.** Exclude caches, venvs, `build*`, `dist*`, `output`, `.git`, `.claude`, `.superpowers`, `.playwright-mcp`, `Raw Data`, `Sample Output`, `Errors`, `recon*`, `live`, `smoke_out` and `verify_out`.

```bash
SRC="../Projects to Compile"
mkdir -p apps tests/apps/{incident,rmx,wtr,downloader}
cp -r "$SRC/Incident Report Scraper/incident_scraper" apps/
cp -r "$SRC/resource-matrix/rmx" apps/
cp -r "$SRC/Weekly Time Reports/wtr" apps/
cp -r "$SRC/Report Downloader/report_downloader" apps/
cp -r "$SRC/Incident Report Scraper/tests/." tests/apps/incident/
cp "$SRC/Incident Report Scraper/conftest.py" tests/apps/incident/conftest_root.py
cp -r "$SRC/resource-matrix/tests/." tests/apps/rmx/
cp -r "$SRC/Weekly Time Reports/tests/." tests/apps/wtr/
cp -r "$SRC/Report Downloader/tests/." tests/apps/downloader/
find apps tests -name __pycache__ -type d -exec rm -rf {} +
```
Then merge the content of `tests/apps/incident/conftest_root.py` into `tests/apps/incident/conftest.py` (create the file if absent) and delete `conftest_root.py`. Copy the asset folders the apps load at runtime: `apps/rmx` needs `../assets` (the rmx `assets.py` resolves the repo-root `assets/`), and so do `apps/wtr` and `apps/report_downloader`. Copy each source project's `assets/` into `apps/<pkg>/_assets/` and fix the single path constant in each app's `assets.py`/`branding/assets.py` so it points at `Path(__file__).resolve().parent.../_assets`. That is the only edit in this step.

- [ ] **Step 4: Root `conftest.py` and `pytest.ini`.**

`conftest.py`:
```python
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "apps"))
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
```
`pytest.ini`:
```ini
[pytest]
testpaths = tests
addopts = --import-mode=importlib -m "not live"
asyncio_mode = auto
markers =
    live: hits the real portal; run with -m live and a user present
```

- [ ] **Step 5: Create `reporting_suite/__init__.py`.**

```python
"""Contoso Reporting Tools Suite."""
SUITE_VERSION = "2.0.0"
PRODUCT_NAME = "Contoso Reporting Tools Suite"
```

- [ ] **Step 6: Run each app's tests in the ORIGINAL project and record the counts.**

```bash
for p in "Incident Report Scraper" "resource-matrix" "Weekly Time Reports" "Report Downloader"; do (cd "../Projects to Compile/$p" && ../../suite/.venv/Scripts/python -m pytest -q -p no:cacheprovider 2>&1 | tail -1); done
```
Write the four summary lines into `docs/test-baseline.md` under a heading `## Original projects`.

- [ ] **Step 7: Run the copied tests in the suite.**

```bash
.venv/Scripts/python -m pytest tests/apps -q
```
Expected: the same pass counts as Step 6. Some tests are tied to the old project layout: `tests/apps/downloader/test_build_spec.py` reads `build.spec`, the icon tests read `scripts/`, and some tests read `README.md`. For each failure, either point it at the suite equivalent created in a later task and mark it `pytest.mark.skip(reason="re-enabled in Task 17")`, or delete it. Every skip or deletion goes in `docs/test-baseline.md` under `## Adjusted tests`, with the reason. Any failure NOT caused by a project-layout path is a copy bug: fix the copy, never the test.

- [ ] **Step 8: Commit.**

```bash
git add -A
git commit -m "chore: scaffold suite repo with the four app packages and their tests"
```

### Task 2: Golden-output harness (proves calculations are unchanged)

**Files:**
- Create: `tests/golden/capture.py`, `tests/golden/test_golden.py`, `tests/golden/README.md`

**Interfaces:**
- Produces: `python tests/golden/capture.py --source {original|suite} --out <dir>`, which writes one canonical JSON per app: `incident.json`, `rmx.json`, `wtr.json`, `downloader.json`.
- Produces: `tests/golden/test_golden.py::test_app_matches_baseline[<app>]`. It is skipped when `tests/golden/.data/baseline/` is absent.
- Later tasks rely on this rule: `canonical()` drops any string equal to or containing `CREDIT_MARKER = "Developed by Abdul Raqeeb Khatri & Claude"`, so the additive credit text (Task 14) never registers as a diff.

- [ ] **Step 1: Write `capture.py`.** Each app is run in its own subprocess so the original and suite copies never share `sys.modules`.

```python
"""Run each app's calculation pipeline on fixed inputs and dump canonical JSON.

--source original  -> imports packages from ../Projects to Compile/<project>
--source suite     -> imports packages from suite/apps
Inputs come from tests/golden/.data/inputs (gitignored; real data).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SUITE = HERE.parent.parent
ORIG = SUITE.parent / "Projects to Compile"
INPUTS = HERE / ".data" / "inputs"
CREDIT_MARKER = "Developed by Abdul Raqeeb Khatri & Claude"

ROOTS = {
    "original": {"incident": ORIG / "Incident Report Scraper",
                 "rmx": ORIG / "resource-matrix",
                 "wtr": ORIG / "Weekly Time Reports",
                 "downloader": ORIG / "Report Downloader"},
    "suite": {k: SUITE / "apps" for k in ("incident", "rmx", "wtr", "downloader")},
}

def canonical(obj):
    if isinstance(obj, dict):
        return {str(k): canonical(v) for k, v in sorted(obj.items(), key=lambda kv: str(kv[0]))
                if not (isinstance(v, str) and CREDIT_MARKER in v)}
    if isinstance(obj, (list, tuple)):
        return [canonical(v) for v in obj if not (isinstance(v, str) and CREDIT_MARKER in v)]
    if isinstance(obj, float):
        return round(obj, 9)
    if hasattr(obj, "__dataclass_fields__"):
        from dataclasses import asdict
        return canonical(asdict(obj))
    if isinstance(obj, (str, int, bool)) or obj is None:
        return obj
    return repr(obj)

def xlsx_values(path):
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=False)
    return {ws.title: [[c.value if not hasattr(c.value, "isoformat") else c.value.isoformat()
                        for c in row] for row in ws.iter_rows()] for ws in wb.worksheets}

def run_incident(tmp: Path):
    import shutil
    from incident_scraper.report_build import build_report
    store = tmp / "store"
    shutil.copytree(INPUTS / "incident_store", store)
    build_report(store, generated_at="2026-01-01T00:00:00", version="X", today="2026-10-01")
    html = (store / "report.html").read_text(encoding="utf-8")
    start = html.index("<script id=\"data\"") if "<script id=\"data\"" in html else 0
    return {"xlsx": xlsx_values(store / "incidents.xlsx"), "html_data": html[start:start + 2_000_000]}

def run_rmx(tmp: Path):
    os.environ["APPDATA"] = str(tmp / "appdata")
    from rmx.data.source import CsvSource
    from rmx.core.assemble import Basis, Period, build_matrix
    from rmx.data.ledger import hours_by_user
    from rmx.data.periods import months_available
    loaded = CsvSource(INPUTS / "rmx").load()
    out = {}
    for month in months_available(loaded.employees):
        period = Period.month(month) if hasattr(Period, "month") else Period(month)
        ledger = hours_by_user(loaded.ledger, period.start, period.end)
        for basis in Basis:
            rows = [r for r in loaded.employees if r.month == month] if hasattr(loaded.employees[0], "month") else loaded.employees
            out[f"{month.isoformat()}|{basis.name}"] = build_matrix(rows, ledger, period, basis)
    return out

def run_wtr(tmp: Path):
    sys.path.insert(0, str(INPUTS / "wtr_scripts"))
    import replay_samples
    replay_samples.SAMPLE_ROOT = INPUTS / "wtr_samples"
    return {s.name if hasattr(s, "name") else str(i): replay_samples.replay(s)
            for i, s in enumerate(replay_samples.discover() if hasattr(replay_samples, "discover") else [])}

def run_downloader(tmp: Path):
    from report_downloader.billing import extract_billing_data, write_billing_csv
    from datetime import date
    rows = [extract_billing_data(p, p.stem) for p in sorted((INPUTS / "downloader").glob("*.xlsx"))]
    csv = write_billing_csv(rows, tmp, date(2026, 9, 1))
    return {"rows": rows, "csv": csv.read_bytes().decode("utf-8")}

RUNNERS = {"incident": run_incident, "rmx": run_rmx, "wtr": run_wtr, "downloader": run_downloader}

def child(app: str, root: str, out: str):
    import tempfile
    sys.path.insert(0, root)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    with tempfile.TemporaryDirectory() as t:
        result = canonical(RUNNERS[app](Path(t)))
    Path(out).write_text(json.dumps(result, indent=1, sort_keys=True), encoding="utf-8")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", choices=["original", "suite"])
    ap.add_argument("--out")
    ap.add_argument("--child", nargs=3)
    a = ap.parse_args()
    if a.child:
        return child(*a.child)
    Path(a.out).mkdir(parents=True, exist_ok=True)
    for app, root in ROOTS[a.source].items():
        subprocess.run([sys.executable, __file__, "--child", app, str(root),
                        str(Path(a.out) / f"{app}.json")], check=True)

if __name__ == "__main__":
    main()
```
Before running anything, verify the rmx and wtr runner bodies against the real APIs:
- **rmx:** read `apps/rmx/core/assemble.py` (`Period`, `Basis`) and `apps/rmx/gui/main_window.py:530-565`, then make `run_rmx` build exactly the same `build_matrix(...)` arguments as `MainWindow._refresh` does for each available month and each `Basis`, with `only=None`, `holidays=()` and `leave=()`. Also add a second pass with holidays and leave loaded via `rmx.store.calendar_store`.
- **wtr:** read `scripts/replay_samples.py:444-520` and make `run_wtr` iterate the same `SampleWeek` list that `main()` builds, collecting the `WeeklyReport` returned by `build_report` for each one (not the diff strings).

The `hasattr` guards above are scaffolding to replace with the real calls. No `hasattr` may remain in the final file.

- [ ] **Step 2: Stage the inputs (real data, gitignored).**

```bash
D=tests/golden/.data/inputs; SRC="../Projects to Compile"
mkdir -p $D/{rmx,downloader,wtr_samples,wtr_scripts}
cp -r "$SRC/Incident Report Scraper/tests/fixtures/mini_store" $D/incident_store
cp "$SRC/resource-matrix/Raw Data/known-good-2026-09-22/"* $D/rmx/
cp -r "$SRC/Weekly Time Reports/Sample Output/." $D/wtr_samples/
cp "$SRC/Weekly Time Reports/scripts/replay_samples.py" $D/wtr_scripts/
```
For `downloader`, generate 5 workbooks with the `_make_workbook` helper from `tests/apps/downloader/test_billing.py`: happy path, premier services, premier absent, blank location non-zero, and decimal precision. Use the exact arguments those tests use, and save them into `$D/downloader/`.

- [ ] **Step 3: Write `test_golden.py`.**

```python
import json
import subprocess
import sys
from pathlib import Path
import pytest

HERE = Path(__file__).resolve().parent
BASE = HERE / ".data" / "baseline"
APPS = ["incident", "rmx", "wtr", "downloader"]

@pytest.mark.skipif(not BASE.exists(), reason="no golden baseline captured on this machine")
@pytest.mark.parametrize("app", APPS)
def test_app_matches_baseline(app, tmp_path):
    subprocess.run([sys.executable, str(HERE / "capture.py"), "--child", app,
                    str(HERE.parent.parent / "apps"), str(tmp_path / f"{app}.json")], check=True)
    assert json.loads((tmp_path / f"{app}.json").read_text("utf-8")) == \
        json.loads((BASE / f"{app}.json").read_text("utf-8"))
```

- [ ] **Step 4: Capture the baseline from the originals, then check the suite copy.**

```bash
.venv/Scripts/python tests/golden/capture.py --source original --out tests/golden/.data/baseline
.venv/Scripts/python -m pytest tests/golden -v
```
Expected: four PASS, because the suite copies are still identical. Then inspect each baseline JSON and confirm it is non-trivial (more than 1 KB, with real metric values). A near-empty capture is a harness bug.

- [ ] **Step 5: Commit** (the harness only; `.data/` is gitignored).

```bash
git add tests/golden/capture.py tests/golden/test_golden.py tests/golden/README.md
git commit -m "test: golden-output harness comparing suite apps against the originals"
```

---

## Phase B — Suite core

### Task 3: Credit, version and integrity check

**Files:**
- Create: `reporting_suite/credit.py`, `reporting_suite/_sig.py`, `reporting_suite/shell/__init__.py`, `reporting_suite/shell/_sig2.py`
- Test: `tests/suite/test_credit.py`

**Interfaces:**
- Produces: `reporting_suite.credit.CREDIT -> str`, `FOOTER -> str`, `verify() -> None` (raises `TamperError`), `TamperError(Exception)`, and `credit_line_for_reports(app_name: str, app_version: str) -> str`, which returns `"<app_name> v<app_version> · Contoso Reporting Tools Suite v2.0.0 · Developed by Abdul Raqeeb Khatri & Claude"`.

- [ ] **Step 1: Write the failing test.**

```python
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
```

- [ ] **Step 2: Run it.** `pytest tests/suite/test_credit.py -v`. Expected: FAIL (`ModuleNotFoundError`).

- [ ] **Step 3: Implement.**

`reporting_suite/_sig.py`:
```python
NAME = "Abdul Raqeeb Khatri"
```
`reporting_suite/shell/_sig2.py`:
```python
PARTNER = "Claude"
LEAD = "Developed by "
```
`reporting_suite/credit.py`:
```python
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
```
`reporting_suite/shell/__init__.py`: empty.

- [ ] **Step 4: Run.** Expected: 5 PASS.

- [ ] **Step 5: Commit.** `git commit -m "feat(suite): credit line with integrity check"`

### Task 4: Secrets, URL policy and settings store

**Files:**
- Create: `reporting_suite/settings/__init__.py`, `reporting_suite/settings/secrets.py`, `reporting_suite/settings/url_policy.py`, `reporting_suite/settings/store.py`
- Test: `tests/suite/test_secrets.py`, `tests/suite/test_url_policy.py`, `tests/suite/test_store.py`

**Interfaces:**
- Produces: `secrets.SERVICES = {"support": "ContosoReportingSuite/SupportPortal", "reports": "ContosoReportingSuite/ReportsPortal"}`
- Produces: `secrets.save_password(portal: str, username: str, password: str) -> bool`, `secrets.load_password(portal, username) -> str` (returns `""` when missing or the vault errors), `secrets.forget(portal, username) -> None`
- Produces: `url_policy.check(portal: str, url: str) -> str` (returns the normalised URL with no trailing slash, or raises `url_policy.UrlRejected`)
- Produces: `store.load() -> dict`, `store.save(d: dict) -> None`, `store.settings_path() -> Path`. Keys: `support_url`, `support_username`, `reports_url`, `reports_username`, plus per-app dicts `incident`, `rmx`, `wtr`, `downloader`. Defaults: `support_url="https://portal.contoso.example"`, `reports_url="http://reports.contoso.example"`.

- [ ] **Step 1: Write the failing tests.**

`tests/suite/test_secrets.py`:
```python
import keyring
import pytest
from keyring.backend import KeyringBackend
from reporting_suite.settings import secrets

class MemoryVault(KeyringBackend):
    priority = 1
    def __init__(self): self.d = {}
    def get_password(self, s, u): return self.d.get((s, u))
    def set_password(self, s, u, p): self.d[(s, u)] = p
    def delete_password(self, s, u): self.d.pop((s, u), None)

class BrokenVault(MemoryVault):
    def get_password(self, s, u): raise RuntimeError("locked")
    def set_password(self, s, u, p): raise RuntimeError("locked")

@pytest.fixture
def vault():
    old = keyring.get_keyring(); v = MemoryVault(); keyring.set_keyring(v)
    yield v
    keyring.set_keyring(old)

@pytest.mark.parametrize("pw", ["simple", "p%40ss&word 'q\"", "pässwörd✓", " lead and trail "])
def test_roundtrip_special_password(vault, pw):
    assert secrets.save_password("support", "alice", pw)
    assert secrets.load_password("support", "alice") == pw

def test_services_are_separate(vault):
    secrets.save_password("support", "a", "1"); secrets.save_password("reports", "a", "2")
    assert secrets.load_password("support", "a") == "1"
    assert vault.d[("ContosoReportingSuite/ReportsPortal", "a")] == "2"

def test_load_password_vault_error_returns_empty():
    old = keyring.get_keyring(); keyring.set_keyring(BrokenVault())
    try:
        assert secrets.load_password("support", "a") == ""
        assert secrets.save_password("support", "a", "x") is False
    finally:
        keyring.set_keyring(old)

def test_unknown_portal_rejected(vault):
    with pytest.raises(KeyError):
        secrets.load_password("evil", "a")
```
`tests/suite/test_url_policy.py`:
```python
import pytest
from reporting_suite.settings.url_policy import check, UrlRejected

@pytest.mark.parametrize("url,out", [
    ("https://portal.contoso.example/", "https://portal.contoso.example"),
    ("https://portal.contoso.example", "https://portal.contoso.example"),
])
def test_support_ok(url, out): assert check("support", url) == out

@pytest.mark.parametrize("url", [
    "http://portal.contoso.example", "https://portal.contoso.example.evil.com",
    "https://evilportal.contoso.example", "https://user@portal.contoso.example", "javascript:alert(1)", "",
])
def test_support_rejected(url):
    with pytest.raises(UrlRejected): check("support", url)

@pytest.mark.parametrize("url", ["http://reports.contoso.example", "https://reports.contoso.example/"])
def test_reports_ok(url): assert check("reports", url).endswith("reports.contoso.example")

@pytest.mark.parametrize("url", ["http://reports.contoso.example.evil.io", "ftp://reports.contoso.example"])
def test_reports_rejected(url):
    with pytest.raises(UrlRejected): check("reports", url)
```
`tests/suite/test_store.py`:
```python
from reporting_suite.settings import store

def test_defaults_and_secret_stripping(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    d = store.load()
    assert d["support_url"] == "https://portal.contoso.example"
    d["password"] = "x"; d["wtr"] = {"secret": "y", "standard_hours": 7.0}
    store.save(d)
    text = store.settings_path().read_text("utf-8")
    assert "password" not in text and "secret" not in text and "7.0" in text

def test_corrupt_file_is_reported_not_wiped(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    p = store.settings_path(); p.parent.mkdir(parents=True); p.write_text("{oops", "utf-8")
    d = store.load()
    assert d["_load_error"]
    assert (p.parent / "settings.json.corrupt").exists()
```

- [ ] **Step 2: Run them.** Expected: FAIL (module missing).

- [ ] **Step 3: Implement.**

`reporting_suite/settings/secrets.py`:
```python
"""Portal passwords — Windows Credential Manager only, never a file or a log."""
from __future__ import annotations

SERVICES = {"support": "ContosoReportingSuite/SupportPortal",
            "reports": "ContosoReportingSuite/ReportsPortal"}


def _vault():
    import keyring
    return keyring


def save_password(portal: str, username: str, password: str) -> bool:
    service = SERVICES[portal]
    try:
        _vault().set_password(service, username, password)
        return True
    except Exception:
        return False


def load_password(portal: str, username: str) -> str:
    service = SERVICES[portal]
    if not username:
        return ""
    try:
        return _vault().get_password(service, username) or ""
    except Exception:
        return ""


def forget(portal: str, username: str) -> None:
    try:
        _vault().delete_password(SERVICES[portal], username)
    except Exception:
        pass
```
`reporting_suite/settings/url_policy.py`:
```python
from __future__ import annotations
from urllib.parse import urlsplit

class UrlRejected(ValueError):
    pass

_RULES = {"support": ({"https"}, "portal.contoso.example"),
          "reports": ({"http", "https"}, "contoso.example")}

def check(portal: str, url: str) -> str:
    schemes, domain = _RULES[portal]
    parts = urlsplit((url or "").strip())
    host = (parts.hostname or "").lower()
    if (parts.scheme not in schemes or not host or parts.username or parts.password
            or not (host == domain or host.endswith("." + domain))):
        raise UrlRejected(f"Not an allowed {portal} portal address: {url!r}")
    port = f":{parts.port}" if parts.port else ""
    return f"{parts.scheme}://{host}{port}{parts.path.rstrip('/')}"
```
`reporting_suite/settings/store.py`:
```python
from __future__ import annotations
import json
import os
from pathlib import Path

DEFAULTS = {"support_url": "https://portal.contoso.example", "support_username": "",
            "reports_url": "http://reports.contoso.example", "reports_username": "",
            "incident": {}, "rmx": {}, "wtr": {}, "downloader": {}}
_SECRETISH = ("password", "pass", "secret", "token")

def settings_path() -> Path:
    return Path(os.environ["APPDATA"]) / "Contoso Reporting Suite" / "settings.json"

def _strip(d):
    if isinstance(d, dict):
        return {k: _strip(v) for k, v in d.items()
                if not any(s in k.lower() for s in _SECRETISH)}
    return d

def load() -> dict:
    p = settings_path()
    out = json.loads(json.dumps(DEFAULTS))
    if p.exists():
        try:
            out.update(_strip(json.loads(p.read_text("utf-8"))))
        except (ValueError, OSError) as e:
            p.replace(p.with_name("settings.json.corrupt"))
            out["_load_error"] = f"Settings file was unreadable and was set aside ({e.__class__.__name__})."
    return out

def save(d: dict) -> None:
    p = settings_path(); p.parent.mkdir(parents=True, exist_ok=True)
    clean = {k: v for k, v in _strip(d).items() if not k.startswith("_")}
    tmp = p.with_suffix(".tmp"); tmp.write_text(json.dumps(clean, indent=2), "utf-8"); tmp.replace(p)
```

- [ ] **Step 4: Run.** Expected: all PASS.

- [ ] **Step 5: Commit.** `git commit -m "feat(suite): keyring secrets, portal URL policy, settings store"`

### Task 5: SessionBroker (one sign-in per portal per launch)

**Files:**
- Create: `reporting_suite/auth/__init__.py`, `reporting_suite/auth/broker.py`, `reporting_suite/auth/state.py`, `reporting_suite/auth/hooks.py`, `reporting_suite/auth/portals.py`
- Test: `tests/suite/test_broker.py`, `tests/suite/test_hooks.py`

**Interfaces:**
- Produces: `broker.SessionBroker(sign_in: dict[str, Callable[[], dict]])`, with these methods:
  - `.get_state(portal) -> dict` blocks, signing in at most once at a time per portal.
  - `.store(portal, state: dict) -> None`
  - `.peek(portal) -> dict | None`
  - `.invalidate(portal, stale: dict) -> None` drops the state only if it is still `stale`.
  - `.clear() -> None`
  - `.on_change: list[Callable[[str, bool], None]]` holds callbacks invoked with `(portal, signed_in)`.
- Produces: `broker.SignInCancelled(Exception)`.
- Produces: `state.apply_sync(context, state: dict) -> None` and `state.apply_async(context, state) -> Awaitable[None]`. Both add the cookies and an init script that writes each origin's localStorage.
- Produces: `hooks.install(broker: SessionBroker, urls: Callable[[], dict]) -> None`, `hooks.attach_support(context, base: str) -> None` (sync), `hooks.attach_support_async(context, base) -> Awaitable[None]`, `hooks.capture(portal, context) -> None`, `hooks.state_for(portal) -> dict | None`, and `hooks.on_shutdown(fn: Callable[[], None])` / `hooks.run_shutdown()`.
- Produces: `portals.support_sign_in(code_provider) -> Callable[[], dict]`. It returns a function that opens its own headless `wtr.portal.browser.PortalBrowser` (patched in Task 10 to use bundled Chromium), runs `wtr.portal.login.login(browser, user, password, code_provider)` with credentials from Task 4, and returns `browser.context.storage_state()`.
- **Persistence rule:** nothing in this task writes to disk.

- [ ] **Step 1: Write the failing broker tests.**

```python
import threading
import time
import pytest
from reporting_suite.auth.broker import SessionBroker, SignInCancelled

def test_signs_in_once_then_reuses():
    calls = []
    b = SessionBroker({"support": lambda: calls.append(1) or {"cookies": [1], "origins": []}})
    assert b.get_state("support") == b.get_state("support")
    assert calls == [1]

def test_concurrent_get_state_signs_in_once():
    calls = []
    def slow():
        calls.append(1); time.sleep(0.3); return {"cookies": [], "origins": []}
    b = SessionBroker({"support": slow})
    results = []
    ts = [threading.Thread(target=lambda: results.append(b.get_state("support"))) for _ in range(5)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert len(calls) == 1 and len(results) == 5

def test_invalidate_then_resigns():
    n = iter(range(10))
    b = SessionBroker({"support": lambda: {"cookies": [next(n)], "origins": []}})
    s1 = b.get_state("support"); b.invalidate("support", s1)
    assert b.get_state("support") != s1

def test_invalidate_ignores_already_replaced_state():
    n = iter(range(10))
    b = SessionBroker({"support": lambda: {"cookies": [next(n)], "origins": []}})
    s1 = b.get_state("support"); b.invalidate("support", s1); s2 = b.get_state("support")
    b.invalidate("support", s1)
    assert b.peek("support") == s2

def test_cancel_raises_signin_cancelled():
    def cancel(): raise SignInCancelled()
    b = SessionBroker({"support": cancel})
    with pytest.raises(SignInCancelled):
        b.get_state("support")
    assert b.peek("support") is None

def test_store_only_portal_has_no_signin():
    b = SessionBroker({})
    assert b.peek("reports") is None
    b.store("reports", {"cookies": [], "origins": []})
    assert b.peek("reports") is not None

def test_on_change_notified():
    seen = []
    b = SessionBroker({"support": lambda: {"cookies": [], "origins": []}})
    b.on_change.append(lambda p, s: seen.append((p, s)))
    s = b.get_state("support"); b.invalidate("support", s)
    assert seen == [("support", True), ("support", False)]

def test_nothing_written_to_disk(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for k in ("APPDATA", "LOCALAPPDATA", "USERPROFILE", "TEMP", "TMP"):
        monkeypatch.setenv(k, str(tmp_path))
    b = SessionBroker({"support": lambda: {"cookies": [{"name": "s", "value": "v"}], "origins": []}})
    b.get_state("support")
    assert list(tmp_path.rglob("*")) == []
```

- [ ] **Step 2: Write the failing hooks tests.** These use a fake context and page.

```python
import pytest
from reporting_suite.auth import hooks
from reporting_suite.auth.broker import SessionBroker

class Page:
    def __init__(self, ctx): self.ctx = ctx; self.url = ""
    def goto(self, url, **k): self.url = ctx_route(self.ctx, url)
    def close(self): pass
    def wait_for_load_state(self, *a, **k): pass

def ctx_route(ctx, url):
    return url.rstrip("/") + ("/login" if ctx.cookies_value in ctx.expired else "/home")

class Ctx:
    def __init__(self, expired=()): self.cookies_value = None; self.expired = set(expired); self.scripts = []
    def add_cookies(self, c): self.cookies_value = c[0]["value"] if c else None
    def add_init_script(self, script=None, **k): self.scripts.append(script)
    def new_page(self): return Page(self)
    def storage_state(self): return {"cookies": [{"name": "s", "value": "fresh"}], "origins": []}

def make(states):
    it = iter(states)
    b = SessionBroker({"support": lambda: {"cookies": [{"name": "s", "value": next(it)}],
                                           "origins": [{"origin": "https://portal.contoso.example",
                                                        "localStorage": [{"name": "t", "value": "1"}]}]}})
    hooks.install(b, lambda: {"support": "https://portal.contoso.example"})
    return b

def test_attach_applies_state_and_localstorage():
    make(["ok"]); c = Ctx()
    hooks.attach_support(c, "https://portal.contoso.example")
    assert c.cookies_value == "ok" and any("localStorage.setItem" in s for s in c.scripts)

def test_attach_reprompts_when_landing_on_login():
    make(["old", "new"]); c = Ctx(expired={"old"})
    hooks.attach_support(c, "https://portal.contoso.example")
    assert c.cookies_value == "new"

def test_attach_gives_up_after_second_failure():
    make(["a", "b", "c"]); c = Ctx(expired={"a", "b", "c"})
    with pytest.raises(hooks.SessionRejected):
        hooks.attach_support(c, "https://portal.contoso.example")

def test_capture_stores_reports_state():
    b = make(["x"]); c = Ctx()
    hooks.capture("reports", c)
    assert b.peek("reports")["cookies"][0]["value"] == "fresh"
```

- [ ] **Step 3: Run them.** Expected: FAIL.

- [ ] **Step 4: Implement `broker.py`.**

```python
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
```

- [ ] **Step 5: Implement `state.py`.**

```python
from __future__ import annotations
import json

def _script(state: dict) -> str:
    origins = json.dumps(state.get("origins", []))
    return ("(() => { const o = " + origins + ".find(x => x.origin === location.origin);"
            " if (o) for (const kv of (o.localStorage || [])) localStorage.setItem(kv.name, kv.value); })();")

def apply_sync(context, state: dict) -> None:
    context.add_cookies(state.get("cookies", []))
    context.add_init_script(script=_script(state))

async def apply_async(context, state: dict) -> None:
    await context.add_cookies(state.get("cookies", []))
    await context.add_init_script(script=_script(state))
```

- [ ] **Step 6: Implement `hooks.py`.**

```python
"""The only surface the apps call. Install once at startup."""
from __future__ import annotations
from typing import Callable
from reporting_suite.auth import state as st
from reporting_suite.auth.broker import SessionBroker

_broker: SessionBroker | None = None
_urls: Callable[[], dict] = lambda: {}
_shutdown: list[Callable[[], None]] = []

class SessionRejected(RuntimeError):
    """The portal refused a freshly signed-in session twice."""

def install(broker: SessionBroker, urls: Callable[[], dict]) -> None:
    global _broker, _urls
    _broker, _urls = broker, urls

def _b() -> SessionBroker:
    if _broker is None:
        raise RuntimeError("reporting_suite.auth.hooks.install() was not called")
    return _broker

def _on_signin_page(url: str) -> bool:
    return "/login" in url or "/2fa/verify" in url

def attach_support(context, base: str) -> None:
    for _ in range(2):
        state = _b().get_state("support")
        st.apply_sync(context, state)
        page = context.new_page()
        try:
            page.goto(base.rstrip("/") + "/", wait_until="domcontentloaded")
            try: page.wait_for_load_state("networkidle", timeout=8_000)
            except Exception: pass
            landed = page.url
        finally:
            page.close()
        if not _on_signin_page(landed):
            return
        _b().invalidate("support", state)
    raise SessionRejected("The portal did not accept the sign-in. Try again from Settings → Sign out.")

async def attach_support_async(context, base: str) -> None:
    import asyncio
    for _ in range(2):
        state = await asyncio.to_thread(_b().get_state, "support")
        await st.apply_async(context, state)
        page = await context.new_page()
        try:
            await page.goto(base.rstrip("/") + "/", wait_until="domcontentloaded")
            try: await page.wait_for_load_state("networkidle", timeout=8_000)
            except Exception: pass
            landed = page.url
        finally:
            await page.close()
        if not _on_signin_page(landed):
            return
        _b().invalidate("support", state)
    raise SessionRejected("The portal did not accept the sign-in. Try again from Settings → Sign out.")

def capture(portal: str, context) -> None:
    _b().store(portal, context.storage_state())

def state_for(portal: str):
    return _b().peek(portal)

def on_shutdown(fn: Callable[[], None]) -> None:
    _shutdown.append(fn)

def run_shutdown() -> None:
    while _shutdown:
        try: _shutdown.pop()()
        except Exception: pass
    if _broker: _broker.clear()
```
Note: the fake `Page.goto` in the hooks test runs without `wait_until`; it accepts `**k`, so this works.

- [ ] **Step 7: Implement `portals.py`.**

```python
from __future__ import annotations
from reporting_suite.auth.broker import SignInCancelled
from reporting_suite.settings import secrets, store
from reporting_suite.settings.url_policy import check

class CredentialsMissing(RuntimeError):
    """No username/password saved for this portal — open Settings."""

def support_sign_in(code_provider):
    def run() -> dict:
        from wtr.portal.browser import PortalBrowser
        from wtr.portal.login import LoginFailed, login
        cfg = store.load()
        base = check("support", cfg["support_url"])
        user = cfg.get("support_username", "")
        pw = secrets.load_password("support", user)
        if not user or not pw:
            raise CredentialsMissing("Support portal sign-in is not set up. Open Settings.")
        with PortalBrowser(base, headless=True) as browser:
            try:
                login(browser, user, pw, code_provider=code_provider)
            except LoginFailed as e:
                if "cancelled" in str(e).lower():
                    raise SignInCancelled(str(e)) from None
                raise
            return browser.context.storage_state()
    return run
```

- [ ] **Step 8: Run.** `pytest tests/suite/test_broker.py tests/suite/test_hooks.py -v`. Expected: all PASS.

- [ ] **Step 9: Commit.** `git commit -m "feat(auth): in-memory session broker with shared sign-in and re-auth"`

### Task 6: Live feasibility spike — USER SIGN-IN REQUIRED

**Files:**
- Create: `scripts/spike_session_reuse.py` (dev-only; never bundled)

- [ ] **Step 1: Write the spike.** It signs in once using `portals.support_sign_in` with a console `input()` code provider. It then opens a SECOND fresh browser and context, applies the state with `state.apply_sync`, and navigates to these pages in turn: `/timeledger/incidents`, `/reports/custom`, `/admin/users` and `/timeledger/holidays`. For each one it prints the final URL and whether a sign-in page appeared. It also prints whether the token appears to be in `localStorage`, `sessionStorage` or cookies, as counts only; it never prints values.

```python
import sys
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[1] / "apps")]
from playwright.sync_api import sync_playwright
from reporting_suite.auth import portals, state
from reporting_suite.settings import store

s = portals.support_sign_in(lambda attempt, reason="": input(f"2FA code (attempt {attempt}) {reason}: "))()
print("cookies:", len(s["cookies"]), "origins:", [(o["origin"], len(o["localStorage"])) for o in s["origins"]])
base = store.load()["support_url"]
with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True); c = b.new_context(); state.apply_sync(c, s); p = c.new_page()
    for path in ("/timeledger/incidents", "/reports/custom", "/admin/users", "/timeledger/holidays"):
        p.goto(base + path, wait_until="domcontentloaded"); p.wait_for_timeout(3000)
        print(path, "->", p.url, "SIGN-IN PAGE" if ("/login" in p.url or "/2fa" in p.url) else "ok")
    print("sessionStorage keys:", p.evaluate("Object.keys(sessionStorage).length"))
    b.close()
```

- [ ] **Step 2: Ask the user to enter their support-portal username and password.** For this one spike they go into Settings → Credentials. Since the Settings UI doesn't exist yet, ask them to run this once:
`! .venv/Scripts/python -c "from reporting_suite.settings import secrets,store; import getpass; d=store.load(); d['support_username']=input('user: '); store.save(d); print(secrets.save_password('support', d['support_username'], getpass.getpass()))"`

- [ ] **Step 3: Ask the user to run the spike and enter the 2FA code.**
`! .venv/Scripts/python scripts/spike_session_reuse.py`
Expected: all four paths print `ok`.

- [ ] **Step 4: Decide.**
- If all four are `ok`, record the result in `docs/spike-session-reuse.md` and continue.
- If any page shows a sign-in page and `sessionStorage keys > 0`, extend `state.py` to also capture and restore `sessionStorage`. Capture it by evaluating `JSON.stringify(sessionStorage)` on a page in the signing-in context before it closes, then restore it in the same init script. Re-run the spike.
- If it still fails, STOP and report to the user. The spec's §6 feasibility gate applies.

- [ ] **Step 5: Commit.** `git commit -m "spike: verify portal accepts reused storage_state"`

---

## Phase C — Shell

### Task 7: Theme, footer, main window skeleton and Home tab

**Files:**
- Create: `reporting_suite/shell/theme.py`, `reporting_suite/shell/footer.py`, `reporting_suite/shell/main_window.py`, `reporting_suite/shell/home_tab.py`, `reporting_suite/assets/` (copy `Contoso-logo.png` from Report Downloader `assets/`; generate the suite icon in Task 8)
- Test: `tests/suite/test_shell.py`

**Interfaces:**
- Consumes: `credit.FOOTER`, `credit.verify`, and `SessionBroker.on_change`.
- Produces: `theme.PALETTE: dict[str, str]`, `theme.stylesheet() -> str`, and `theme.apply(app: QApplication) -> None` (sets the font and the global QSS).
- Produces: `footer.Footer(QWidget)`. Its `.label.text()` equals `credit.FOOTER`, and on paint it calls `credit.verify()`.
- Produces: `main_window.SuiteWindow(QMainWindow)` with these members:
  - `.tabs: QTabWidget`, holding in order `Home`, `Incident Reports`, `Resource Matrix`, `Weekly Time Ledger`, `Report Downloader`, `Settings`
  - `.set_app_widget(name: str, widget: QWidget)`
  - `.show_settings()`
  - `.help_button: QPushButton`
  - `.footer: Footer`
- Produces: `home_tab.HomeTab(QWidget)` with `.set_signed_in(portal: str, yes: bool)`, `.set_last_run(app: str, when: str, path: str | None)`, and `.status_label(portal) -> QLabel`.

- [ ] **Step 1: Write the failing tests.**

```python
from PySide6.QtWidgets import QApplication, QLabel
import pytest
from reporting_suite import credit

@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])

def test_tabs_in_order(app):
    from reporting_suite.shell.main_window import SuiteWindow
    w = SuiteWindow()
    assert [w.tabs.tabText(i) for i in range(w.tabs.count())] == [
        "Home", "Incident Reports", "Resource Matrix", "Weekly Time Ledger",
        "Report Downloader", "Settings"]

def test_footer_text_exact(app):
    from reporting_suite.shell.main_window import SuiteWindow
    assert SuiteWindow().footer.label.text() == credit.FOOTER

def test_set_app_widget_replaces_placeholder(app):
    from reporting_suite.shell.main_window import SuiteWindow
    w = SuiteWindow(); lab = QLabel("x")
    w.set_app_widget("Resource Matrix", lab)
    assert w.tabs.widget(2) is lab

def test_home_status(app):
    from reporting_suite.shell.home_tab import HomeTab
    h = HomeTab(); h.set_signed_in("support", True)
    assert "Signed in" in h.status_label("support").text()

def test_stylesheet_uses_brand(app):
    from reporting_suite.shell import theme
    assert "#51639e" in theme.stylesheet().lower()
```

- [ ] **Step 2: Run them.** Expected: FAIL.

- [ ] **Step 3: Implement `theme.py`.** Write one QSS covering `QMainWindow`, `QWidget` background `#eef1f7`, `QTabWidget::pane`, `QTabBar::tab` (selected tab gets a brand underline 3px `#51639e`), `QPushButton` (primary brand fill, white text, 6px radius, padding 6px 14px, hover `#3f4f82`, disabled `#b7bfd6`), `QPushButton[secondary="true"]` (white with brand border), `QLineEdit`/`QComboBox`/`QDateEdit`/`QSpinBox` (white, 1px `#cdd3e3` border, 6px radius, focus border brand), `QTableView`/`QTreeView` (alternate rows `#f7f8fb`, header brand-deep text on `#e4e8f2`), `QProgressBar::chunk` (warm `#de9b6f`), `QGroupBox` (title brand-deep, semibold), and `QToolTip`.

```python
from PySide6.QtGui import QFont
PALETTE = {"brand": "#51639e", "brand_deep": "#3f4f82", "warm": "#de9b6f",
           "bg": "#eef1f7", "text": "#1e2536", "muted": "#6b7480", "border": "#cdd3e3",
           "surface": "#ffffff", "stripe": "#f7f8fb", "header": "#e4e8f2"}

def stylesheet() -> str:
    p = PALETTE
    return f"""
    QWidget {{ color: {p['text']}; font-family: 'Segoe UI'; font-size: 10pt; }}
    QMainWindow, QDialog {{ background: {p['bg']}; }}
    QTabWidget::pane {{ border: 1px solid {p['border']}; border-radius: 8px; background: {p['surface']}; top: -1px; }}
    QTabBar::tab {{ padding: 8px 16px; margin-right: 2px; color: {p['muted']}; background: transparent; border-bottom: 3px solid transparent; }}
    QTabBar::tab:selected {{ color: {p['brand_deep']}; border-bottom: 3px solid {p['brand']}; font-weight: 600; }}
    QTabBar::tab:hover {{ color: {p['brand']}; }}
    QPushButton {{ background: {p['brand']}; color: white; border: none; border-radius: 6px; padding: 6px 14px; }}
    QPushButton:hover {{ background: {p['brand_deep']}; }}
    QPushButton:disabled {{ background: #b7bfd6; color: #eef1f7; }}
    QPushButton[secondary="true"] {{ background: {p['surface']}; color: {p['brand_deep']}; border: 1px solid {p['brand']}; }}
    QLineEdit, QComboBox, QDateEdit, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit {{
        background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 6px; padding: 4px 6px; }}
    QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QSpinBox:focus, QPlainTextEdit:focus {{ border: 1px solid {p['brand']}; }}
    QTableView, QTreeView, QListView {{ background: {p['surface']}; alternate-background-color: {p['stripe']};
        border: 1px solid {p['border']}; border-radius: 6px; gridline-color: {p['border']}; }}
    QHeaderView::section {{ background: {p['header']}; color: {p['brand_deep']}; padding: 4px 6px; border: none; font-weight: 600; }}
    QProgressBar {{ border: 1px solid {p['border']}; border-radius: 6px; background: {p['surface']}; text-align: center; }}
    QProgressBar::chunk {{ background: {p['warm']}; border-radius: 5px; }}
    QGroupBox {{ border: 1px solid {p['border']}; border-radius: 8px; margin-top: 14px; padding: 8px; background: {p['surface']}; }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 10px; color: {p['brand_deep']}; font-weight: 600; }}
    QToolTip {{ background: {p['text']}; color: white; border: none; padding: 4px 8px; }}
    """

def apply(app) -> None:
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(stylesheet())
```

- [ ] **Step 4: Implement `footer.py`, `home_tab.py` and `main_window.py`.**
- **Header:** a 56px bar with the Contoso logo at 28px high, the title "Contoso Reporting Tools Suite", a muted pill reading `v2.0.0`, and a right-aligned **Help** button with `secondary=true`.
- **Footer:** a 28px strip with the `credit.FOOTER` label in muted 9pt, centred. `paintEvent` calls `credit.verify()` before painting.
- **HomeTab:** two status cards (Support portal / Reports portal), each with a dot (green `#3f8f5b` signed in, muted grey signed out), a label "Signed in" or "Not signed in", and a "Sign in now" button. Below them are four app cards (name, one-line description, "Last run: never", "Open output" link button) and a static diagram drawn with QPainter in a `PortalDiagram(QWidget)`. The diagram has three app boxes with arrows to a "Support portal (portal.contoso.example)" box, and Report Downloader with an arrow to a "Reports portal (reports.contoso.example)" box.

```python
# main_window.py (core)
from PySide6.QtWidgets import QMainWindow, QTabWidget, QWidget, QVBoxLayout, QLabel
from reporting_suite.shell.footer import Footer
from reporting_suite.shell.header import Header
from reporting_suite.shell.home_tab import HomeTab

APP_TABS = ["Incident Reports", "Resource Matrix", "Weekly Time Ledger", "Report Downloader"]

class SuiteWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        from reporting_suite import PRODUCT_NAME, SUITE_VERSION
        self.setWindowTitle(f"{PRODUCT_NAME} v{SUITE_VERSION}")
        self.resize(1440, 900)
        root = QWidget(); lay = QVBoxLayout(root); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(0)
        self.header = Header(); self.help_button = self.header.help_button
        self.tabs = QTabWidget(); self.tabs.setDocumentMode(True)
        self.home = HomeTab(); self.tabs.addTab(self.home, "Home")
        for name in APP_TABS:
            self.tabs.addTab(QLabel(f"{name} is loading…"), name)
        self.settings_placeholder = QLabel("Settings"); self.tabs.addTab(self.settings_placeholder, "Settings")
        self.footer = Footer()
        lay.addWidget(self.header); lay.addWidget(self.tabs, 1); lay.addWidget(self.footer)
        self.setCentralWidget(root)

    def set_app_widget(self, name, widget):
        i = [self.tabs.tabText(k) for k in range(self.tabs.count())].index(name)
        old = self.tabs.widget(i); self.tabs.removeTab(i); self.tabs.insertTab(i, widget, name); old.deleteLater()

    def show_settings(self):
        self.tabs.setCurrentIndex(self.tabs.count() - 1)
```
Also create `reporting_suite/shell/header.py` with the `Header` widget described above.

- [ ] **Step 5: Run.** Expected: PASS.

- [ ] **Step 6: Visual check.** Run `.venv/Scripts/python -c "import sys; sys.path[:0]=['.','apps']; from PySide6.QtWidgets import QApplication; from reporting_suite.shell import theme; from reporting_suite.shell.main_window import SuiteWindow; a=QApplication([]); theme.apply(a); w=SuiteWindow(); w.show(); w.grab().save('build/out/shell.png')"`, then open the PNG and confirm that the header, tabs and footer render.

- [ ] **Step 7: Commit.** `git commit -m "feat(shell): themed main window, header, footer, home tab"`

### Task 8: Animated splash and icon

**Files:**
- Create: `scripts/make_assets.py`, `reporting_suite/assets/splash/frag_*.png` (generated), `reporting_suite/assets/suite.ico`, `reporting_suite/shell/splash.py`
- Test: `tests/suite/test_splash.py`

**Interfaces:**
- Produces: `splash.AnimatedSplash(QWidget)` with `.start(on_finished: Callable[[], None])`. The sequence is:
  1. Fragments assemble (1400 ms).
  2. The banner slides up and fades in (600 ms).
  3. Hold (500 ms).
  4. Fade out (400 ms), then call `on_finished`.
- Produces: `splash.TOTAL_MS = 2900`.
- The splash shows `PRODUCT_NAME`, `v2.0.0` and `credit.CREDIT`, and calls `credit.verify()` on start.

- [ ] **Step 1: Write the asset generator.** It slices `Contoso-logo.png` into a 4×3 grid of fragments, saves `frag_<row>_<col>.png` plus `manifest.json` (each fragment's final x/y), and builds `suite.ico` at sizes 16–256 from the logo mark on a rounded brand-colour square.

```python
from pathlib import Path
import json
from PIL import Image, ImageDraw
ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "reporting_suite" / "assets" / "Contoso-logo.png"
OUT = ROOT / "reporting_suite" / "assets" / "splash"
OUT.mkdir(parents=True, exist_ok=True)
logo = Image.open(SRC).convert("RGBA")
W = 420; logo = logo.resize((W, int(logo.height * W / logo.width)), Image.LANCZOS)
R, C = 3, 4; fw, fh = logo.width // C, logo.height // R
man = []
for r in range(R):
    for c in range(C):
        box = (c * fw, r * fh, logo.width if c == C - 1 else (c + 1) * fw, logo.height if r == R - 1 else (r + 1) * fh)
        name = f"frag_{r}_{c}.png"; logo.crop(box).save(OUT / name); man.append({"file": name, "x": box[0], "y": box[1]})
(OUT / "manifest.json").write_text(json.dumps({"w": logo.width, "h": logo.height, "frags": man}))
ico = Image.new("RGBA", (256, 256), (0, 0, 0, 0)); d = ImageDraw.Draw(ico)
d.rounded_rectangle((0, 0, 255, 255), 48, fill="#51639e")
mark = Image.open(SRC).convert("RGBA"); mark.thumbnail((200, 200)); ico.alpha_composite(mark, ((256 - mark.width) // 2, (256 - mark.height) // 2))
ico.save(ROOT / "reporting_suite" / "assets" / "suite.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
```
Run it, then commit the generated files (logo derivatives, not PII).

- [ ] **Step 2: Write the failing tests.**

```python
from PySide6.QtWidgets import QApplication, QLabel
from PySide6.QtCore import QEventLoop, QTimer
from reporting_suite import credit

def test_splash_shows_credit_and_finishes():
    app = QApplication.instance() or QApplication([])
    from reporting_suite.shell.splash import AnimatedSplash, TOTAL_MS
    s = AnimatedSplash(); done = []
    s.start(lambda: done.append(1))
    texts = [l.text() for l in s.findChildren(QLabel)]
    assert credit.CREDIT in texts and "v2.0.0" in " ".join(texts)
    loop = QEventLoop(); QTimer.singleShot(TOTAL_MS + 800, loop.quit); loop.exec()
    assert done == [1]
```

- [ ] **Step 3: Implement `splash.py`.**
- **Window:** a frameless, translucent, always-on-top 560×380 widget, centred on the primary screen, with a white rounded card and a soft shadow.
- **Fragments:** each fragment is a `QLabel` holding its pixmap, starting at a random offset (seeded `random.Random(7)` so the motion is the same every launch) between ±260px x and ±180px y, with opacity 0 via `QGraphicsOpacityEffect`.
- **Assembly:** a `QParallelAnimationGroup` moves each fragment to its manifest position with `QEasingCurve.OutCubic` over 1400 ms, staggered by 40 ms per fragment, and fades its opacity 0→1.
- **Banner:** a `QFrame` with a brand background and white text holding three labels (`PRODUCT_NAME` 14pt semibold, `v2.0.0`, and `credit.CREDIT` 9pt). It slides from y+30 to its rest position while fading in (600 ms, `OutCubic`).
- **Exit:** after a 500 ms hold, the window opacity animates 1→0 over 400 ms, then `on_finished` is called.

- [ ] **Step 4: Run.** Expected: PASS.

- [ ] **Step 5: Commit.** `git commit -m "feat(shell): animated logo-assembly splash and suite icon"`

### Task 9: Settings tab, shared 2FA prompt, credential import, and app bootstrap

**Files:**
- Create: `reporting_suite/auth/code_prompt.py`, `reporting_suite/settings/settings_tab.py`, `reporting_suite/settings/migrate.py`, `reporting_suite/__main__.py`
- Test: `tests/suite/test_code_prompt.py`, `tests/suite/test_settings_tab.py`, `tests/suite/test_migrate.py`, `tests/suite/test_bootstrap.py`

**Interfaces:**
- Produces: `code_prompt.GuiCodeProvider(QObject)`, created on the GUI thread, with `__call__(attempt: int, reason: str = "") -> str | None`. It can be called from any thread: it emits a queued signal, then waits on a `threading.Event` for at most 300 s and returns `None` on timeout or cancel.
- The dialog is a branded `QDialog` with the brand logo, the heading "Two-factor verification", the text "Enter the 6-digit code from your authenticator app.", a code field limited by `QRegularExpressionValidator(r"\d{6}")`, a reason line in red when `attempt > 1`, and Verify/Cancel buttons.
- Produces: `settings_tab.SettingsTab(QWidget)` with sections "Support portal" and "Reports portal". Each section has an address `QLineEdit`, a username `QLineEdit`, a password `QLineEdit` (Password echo mode, always starts empty with placeholder "•••••••• saved" when one exists), and buttons **Save**, **Test sign-in** and **Sign out of this session**. Below them are "Import sign-in from the old separate apps" and an "App settings" area where Tasks 10–13 add each app's own non-secret settings widgets via `.add_app_section(title: str, widget: QWidget)`.
- Produces: `settings_tab.has_credentials(portal) -> bool`.
- Produces: `migrate.find_legacy() -> list[migrate.Legacy]` and `migrate.import_legacy(item: Legacy) -> bool`. `Legacy` is a dataclass with `portal`, `source`, `username` and `password_getter`. It reads:
  - keyring `ContosoKBScraper-TicketPortal` (username from `~/.contoso/wtr_settings.json` or `incident_settings.json`)
  - keyring `ContosoResourceMatrix` (username key `portal-username`)
  - Report Downloader `%LOCALAPPDATA%\ReportDownloader\config.json` (DPAPI password via `report_downloader.config` load function)
- Produces: `reporting_suite.__main__.main() -> int` with this startup order:
  1. Insert `apps/` on `sys.path`.
  2. Run `credit.verify()`; on failure show a `QMessageBox.critical` and return 3.
  3. Apply the theme.
  4. Show the splash.
  5. While the splash animates, build the `SuiteWindow`, the broker (`{"support": portals.support_sign_in(GuiCodeProvider())}`), call `hooks.install(...)`, and mount the app adapters (Tasks 10–13).
  6. On splash finish, show the window. If `not has_credentials("support") and not has_credentials("reports")`, switch to Settings and show the "Welcome — set up sign-in" banner.
  7. `aboutToQuit` → `hooks.run_shutdown()`.

- [ ] **Step 1: Write the failing tests.** Key cases:

```python
def test_code_prompt_timeout_returns_none(qtbot_like, monkeypatch):
    from reporting_suite.auth import code_prompt
    monkeypatch.setattr(code_prompt, "WAIT_SECONDS", 0.2)
    p = code_prompt.GuiCodeProvider(auto_answer=lambda *a: None, show=False)
    assert p(1) is None

def test_code_prompt_returns_code_from_worker_thread():
    import threading
    from reporting_suite.auth.code_prompt import GuiCodeProvider
    p = GuiCodeProvider(auto_answer=lambda attempt, reason: "123456", show=False)
    out = []
    t = threading.Thread(target=lambda: out.append(p(1))); t.start()
    from PySide6.QtCore import QCoreApplication
    import time
    end = time.time() + 3
    while t.is_alive() and time.time() < end: QCoreApplication.processEvents()
    assert out == ["123456"]

def test_missing_credentials_routes_to_settings(memory_vault, tmp_appdata):
    from reporting_suite.__main__ import build_window
    w = build_window(show_splash=False)
    assert w.tabs.tabText(w.tabs.currentIndex()) == "Settings"

def test_settings_save_writes_vault_not_file(memory_vault, tmp_appdata):
    from reporting_suite.settings.settings_tab import SettingsTab
    from reporting_suite.settings import store
    t = SettingsTab(); t.support.username.setText("alice"); t.support.password.setText("S3cret!")
    t.support.save()
    assert memory_vault.d[("ContosoReportingSuite/SupportPortal", "alice")] == "S3cret!"
    assert "S3cret!" not in store.settings_path().read_text("utf-8")
    assert t.support.password.text() == ""

def test_settings_rejects_foreign_url(memory_vault, tmp_appdata):
    from reporting_suite.settings.settings_tab import SettingsTab
    t = SettingsTab(); t.support.url.setText("https://evil.example.com")
    assert t.support.save() is False and "not an allowed" in t.support.error.text().lower()

def test_migrate_finds_rmx_entry(memory_vault):
    memory_vault.d[("ContosoResourceMatrix", "portal-username")] = "bob"
    memory_vault.d[("ContosoResourceMatrix", "bob")] = "pw"
    from reporting_suite.settings import migrate
    found = [l for l in migrate.find_legacy() if l.source == "Resource Matrix"]
    assert found and migrate.import_legacy(found[0])
    assert memory_vault.d[("ContosoReportingSuite/SupportPortal", "bob")] == "pw"
```
Put the `memory_vault`, `tmp_appdata` (sets `APPDATA`, `LOCALAPPDATA` and `USERPROFILE` to `tmp_path`) and `qtbot_like` (a `QApplication` instance) fixtures in `tests/suite/conftest.py`. `GuiCodeProvider` accepts `auto_answer` and `show` keyword arguments for tests only. In production it is constructed with no arguments.

- [ ] **Step 2: Run them.** Expected: FAIL.

- [ ] **Step 3: Implement** the four modules as specified in the Interfaces above.
- **`__main__.py`:** expose `build_window(show_splash=True) -> SuiteWindow` for tests, and have `main()` call it.
- **Test sign-in:** for the support portal it calls `broker.invalidate`, then `broker.get_state("support")` in a `QThread`. For the reports portal it launches a headless browser, logs in with `report_downloader.automation.browser.login`, and calls `hooks.capture("reports", context)`. On success it shows "Signed in ✓"; on failure it shows a red message without any password.
- **Sign out of this session:** invalidates the broker state for that portal.

- [ ] **Step 4: Run.** Expected: PASS.

- [ ] **Step 5: Manual check.** Run `.venv/Scripts/python -m reporting_suite`. The splash plays, the window opens on Settings, saving credentials works, and the Credential Manager (`control /name Microsoft.CredentialManager`) shows `ContosoReportingSuite/SupportPortal`.

- [ ] **Step 6: Commit.** `git commit -m "feat(settings): keyring-backed settings tab, shared 2FA prompt, legacy import, bootstrap"`

---

## Phase D — App integration

> In every task in this phase, finish by running `pytest tests/apps/<app> tests/golden -q`. Both must pass, and the golden test must still match the original exactly.

### Task 10: Weekly Time Ledger tab

**Files:**
- Modify: `apps/wtr/cli.py:78-145` (the two fetchers)
- Modify: `apps/wtr/portal/browser.py:30-36` (the launch)
- Modify: `apps/wtr/gui/main_window.py` (stylesheet line 138; scheduler-related wiring)
- Modify: `apps/wtr/gui/email_panel.py` (remove the schedule group)
- Modify: `apps/wtr/gui/__main__.py` (drop `wants_cli`/`--headless-email` routing)
- Modify: `apps/wtr/store/config.py` (portal_url/username come from suite settings)
- Create: `reporting_suite/adapters/wtr.py`
- Test: `tests/suite/test_adapter_wtr.py`; update affected tests in `tests/apps/wtr/`

**Interfaces:**
- Consumes: `hooks.attach_support(context, base)` and `store.load()["support_url"]`.
- Produces: `reporting_suite.adapters.wtr.mount(window: SuiteWindow, settings_tab: SettingsTab) -> QWidget`. It embeds `wtr.gui.main_window.MainWindow` as a child widget with flag `Qt.Widget`, keeps its menu bar inside the tab, and adds WTR's rules/email settings panes into Settings via `add_app_section("Weekly Time Ledger", ...)` only if they are currently separate dialogs. If they are tabs inside WTR's window, they stay as sub-tabs.

- [ ] **Step 1: Write the failing adapter tests.**

```python
def test_fetcher_uses_broker_not_login(monkeypatch, tmp_appdata):
    import wtr.cli as cli
    called = {}
    monkeypatch.setattr("reporting_suite.auth.hooks.attach_support", lambda ctx, base: called.setdefault("base", base))
    class FakeBrowser:
        def __init__(self, base, headless=True): self.base = base; self.context = object()
        def __enter__(self): return self
        def __exit__(self, *a): pass
    monkeypatch.setattr("wtr.portal.browser.PortalBrowser", FakeBrowser)
    for mod, fn, ret in [("wtr.portal.ledger", "fetch_ledger", ([], [], [])), ("wtr.portal.leaves", "fetch_leaves", ([], [])),
                         ("wtr.portal.holidays", "fetch_holidays", ([], [])), ("wtr.portal.roster", "fetch_users", ([], []))]:
        monkeypatch.setattr(f"{mod}.{fn}", lambda *a, _r=ret, **k: _r)
    import wtr.portal.login as L
    monkeypatch.setattr(L, "login", lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not log in")))
    from datetime import date
    cli._default_fetcher({"portal_url": "https://portal.contoso.example"}, date(2026, 10, 5), date(2026, 10, 8))
    assert called["base"] == "https://portal.contoso.example"

def test_no_schedule_widgets(qapp):
    from wtr.gui.email_panel import EmailPanel
    p = EmailPanel()
    assert not hasattr(p, "enable_button") and not hasattr(p, "schedule_status")

def test_mount_embeds(qapp, tmp_appdata, memory_vault):
    from reporting_suite.shell.main_window import SuiteWindow
    from reporting_suite.settings.settings_tab import SettingsTab
    from reporting_suite.adapters import wtr as ad
    w = SuiteWindow(); widget = ad.mount(w, SettingsTab())
    assert w.tabs.widget(3) is widget
```
Before writing the second test, check the real constructor name and signature in `apps/wtr/gui/email_panel.py`, and use it exactly.

- [ ] **Step 2: Run them.** Expected: FAIL.

- [ ] **Step 3: Edit `cli.py`.** In both `_default_fetcher` and `_default_ticket_fetcher`, replace

```python
from wtr.portal.login import login
from wtr.store.creds import load_password
...
username = settings.get("username")
if not username:
    raise SystemExit(...)
...
login(browser, username, load_password(username), code_provider=code_provider)
```
with
```python
from reporting_suite.auth.hooks import attach_support
...
attach_support(browser.context, browser.base)
```
Keep the `code_provider` parameter in both signatures (it is unused now; the worker still passes it). Leave everything else in these functions byte-for-byte unchanged.

- [ ] **Step 4: Edit `portal/browser.py`.** Remove `channel="chrome"` from `launch(...)` (bundled Chromium per spec §11.8). Wrap it so that if the bundled browser is missing it retries with `channel="chrome"`:

```python
try:
    self._browser = self._pw.chromium.launch(headless=self.headless, slow_mo=self.slow_mo_ms,
                                             args=[] if self.headless else ["--start-maximized"])
except Exception:
    self._browser = self._pw.chromium.launch(headless=self.headless, channel="chrome", slow_mo=self.slow_mo_ms,
                                             args=[] if self.headless else ["--start-maximized"])
```

- [ ] **Step 5: Remove the scheduler.**
- In `email_panel.py`, delete the schedule recipients, schedule status, enable/disable/check buttons, the schedule form and `SCHEDULE_HINT`, along with their handlers and the `wtr.notify.schedule` import. Keep everything for "Email now".
- In `gui/__main__.py`, delete `wants_cli` routing. The suite never runs the WTR CLI.
- Delete `apps/wtr/notify/schedule.py`.
- Delete tests that only cover the scheduler: grep `tests/apps/wtr` for `schedule` and remove those test functions or files. List each one in `docs/test-baseline.md` under `## Adjusted tests` with the reason "WTR scheduler removed (spec §11.3)".

- [ ] **Step 6: Edit `store/config.py`.** `portal_url` resolves from `reporting_suite.settings.store.load()["support_url"]`. `username` is no longer required. Output root default: `Documents\Contoso Reports\Weekly Time Ledger` when the user has not set one. Every other config key (standard hours, thresholds, holiday locations, email settings) keeps the same values and the same storage file `~/.contoso/wtr_settings.json`.

- [ ] **Step 7: Styling.** In `main_window.py:138`, replace `self.setStyleSheet(palette.stylesheet())` with nothing (the suite QSS is global). In `gui/palette.py`, keep the colour constants that other widgets read for semantic highlights. Remove the window title and version subtitle header from WTR's own window when embedded (an `embedded=True` constructor kwarg defaulting to False hides it). The About text moves to the suite: WTR's version shows in Help → About as "Weekly Time Ledger 1.0.2".

- [ ] **Step 8: Write the adapter.**

```python
from PySide6.QtCore import Qt
def mount(window, settings_tab):
    from wtr.gui.main_window import MainWindow
    inner = MainWindow(embedded=True)
    inner.setWindowFlags(Qt.Widget)
    window.set_app_widget("Weekly Time Ledger", inner)
    return inner
```

- [ ] **Step 9: Run.** `pytest tests/suite/test_adapter_wtr.py tests/apps/wtr tests/golden -q`. Expected: all PASS, golden unchanged.

- [ ] **Step 10: Commit.** `git commit -m "feat(wtr): embed as tab, shared sign-in, scheduler removed"`

### Task 11: Resource Matrix tab

**Files:**
- Modify: `apps/rmx/gui/refresh.py:100-200` (sign-in + creds dialog)
- Modify: `apps/rmx/portal/browser.py:46-48` (launch fallback, same code as Task 10 Step 4)
- Modify: `apps/rmx/gui/palette.py` (chrome colours to suite palette; keep BEHIND/OVER)
- Modify: `apps/rmx/gui/main_window.py` (header title/version hidden when embedded; per-widget `setStyleSheet` colour literals that are brand chrome → suite palette)
- Modify: `apps/rmx/store/settings.py:app_dir` (data stays where it is; no change unless it points at the project root — if `project_root()` is used for runtime data, redirect to `%APPDATA%\Contoso Reporting Suite\rmx`)
- Create: `reporting_suite/adapters/rmx.py`
- Test: `tests/suite/test_adapter_rmx.py`

**Interfaces:**
- Consumes: `hooks.attach_support` and `settings_tab.has_credentials("support")`.
- Produces: `reporting_suite.adapters.rmx.mount(window, settings_tab) -> QWidget`.

- [ ] **Step 1: Write the failing tests.**
  - `PortalWorker.run` calls `attach_support(browser.context, browser.base)` and never calls `rmx.portal.login.sign_in`. Monkeypatch `sign_in` to raise, and patch `fetch_all` to return `ScrapeResult()`.
  - `refresh_from_portal` with no support credentials calls `window.suite_show_settings()` and does not open `SignInDialog`.
  - `palette.BRAND == "#51639e"` while `palette.BEHIND == "#b3261e"` and `palette.OVER == "#a15c00"`.

- [ ] **Step 2: Run them.** Expected: FAIL.

- [ ] **Step 3: Edit `refresh.py`.**
  - In `PortalWorker.run`, replace `sign_in(browser, self._username, self._password, code_provider=self._ask_for_code)` with `attach_support(browser.context, browser.base)`, and construct `PortalBrowser(base=store.load()["support_url"], headless=True)`.
  - In `refresh_from_portal`, replace the username/password/`SignInDialog` block with:

```python
from reporting_suite.settings.settings_tab import has_credentials
if not has_credentials("support"):
    QMessageBox.information(window, "Sign in", "Set up your support portal sign-in in Settings first.")
    getattr(window, "suite_show_settings", lambda: None)()
    return
```
  and construct `PortalWorker("", "", Path(window.settings.resolved_data_folder()), window)`. Keep `on_needs_code` wired (it will no longer fire) so the existing tests that exercise it still pass. Leave `rmx/store/creds.py` in place (its tests stay green); it is just no longer called by the GUI.

- [ ] **Step 4: Palette.** Set `BRAND="#51639e"`, `BRAND_DEEP="#3f4f82"`, `INK="#1e2536"`, `MUTED="#6b7480"`. Leave `BEHIND` and `OVER` untouched. Then grep `apps/rmx/gui` for `#0f4c81` and `#0b3a63` and replace them with the palette constants.

- [ ] **Step 5: Adapter.** It mirrors Task 10 Step 8, using `rmx.gui.main_window.MainWindow(splash=None)`. It sets `inner.suite_show_settings = window.show_settings`, and `window.set_app_widget("Resource Matrix", inner)`. rmx's existing tabs (Matrix, Roster, and the detail tabs it opens) are its sub-tabs.

- [ ] **Step 6: Exclusions.** Confirm that `scripts/`, `live/` and `sql/` were not copied into `apps/rmx`. The SQL is not part of this exe (the user chose a one-time portal restore, Task 19).

- [ ] **Step 7: Run.** `pytest tests/suite/test_adapter_rmx.py tests/apps/rmx tests/golden -q`. Expected: PASS.

- [ ] **Step 8: Commit.** `git commit -m "feat(rmx): embed as tab, shared sign-in, suite palette"`

### Task 12: Incident Reports tab

**Files:**
- Modify: `apps/incident_scraper/run.py:31-45` (`_LiveOps._ensure`)
- Modify: `apps/incident_scraper/portal/async_browser.py:16-23`
- Modify: `apps/incident_scraper/creds.py`
- Modify: `apps/incident_scraper/gui/settings_dialog.py`, `gui/main_window.py`, `theme.py`
- Create: `reporting_suite/adapters/incident.py`
- Test: `tests/suite/test_adapter_incident.py`

**Interfaces:**
- Consumes: `hooks.attach_support_async(context, base)`.
- Produces: `reporting_suite.adapters.incident.mount(window, settings_tab) -> QWidget`.

- [ ] **Step 1: Write the failing tests.**

```python
async def test_ensure_attaches_via_broker(monkeypatch):
    from incident_scraper import run
    seen = {}
    async def fake_attach(ctx, base): seen["base"] = base
    monkeypatch.setattr("reporting_suite.auth.hooks.attach_support_async", fake_attach)
    class FakeBr:
        context = object()
        async def open(self): return self
    monkeypatch.setattr("incident_scraper.portal.async_browser.AsyncBrowser", lambda **k: FakeBr())
    ops = run._LiveOps("https://portal.contoso.example", "", "", 4)
    await ops._ensure()
    assert seen["base"] == "https://portal.contoso.example"

def test_tls_errors_not_ignored():
    import inspect
    from incident_scraper.portal import async_browser
    assert "ignore_https_errors" not in inspect.getsource(async_browser)

def test_no_hardcoded_user_path():
    import inspect
    from incident_scraper import creds
    assert "USER" not in inspect.getsource(creds)

def test_load_credentials_from_suite(memory_vault, tmp_appdata):
    from reporting_suite.settings import store, secrets
    d = store.load(); d["support_username"] = "u"; store.save(d); secrets.save_password("support", "u", "p")
    from incident_scraper.creds import load_credentials
    assert load_credentials() == ("https://portal.contoso.example", "u", "p")
```

- [ ] **Step 2: Run them.** Expected: FAIL.

- [ ] **Step 3: Edit `run.py`.** In `_ensure`, replace the `tradedesk_login_once` block with:

```python
from reporting_suite.auth.hooks import attach_support_async
self._br = await AsyncBrowser(headless=True, base=self.base).open()
log.info("Signing in to the portal...")
await attach_support_async(self._br.context, self.base)
```
This change adds 2FA support for the Incident app, which today has none while the portal now requires it. It falls under spec §11.1 (shared sign-in).

- [ ] **Step 4: Edit `async_browser.py`.** Change to `new_context(accept_downloads=False)` (TLS verified, spec §11.4). Apply the bundled-Chromium-first launch with the `channel="chrome"` fallback, mirroring Task 10 Step 4 in async form.

- [ ] **Step 5: Edit `creds.py`.** Rewrite `load_credentials(settings_path=None)` to return `(store.load()["support_url"], store.load()["support_username"], secrets.load_password("support", username))` and raise `RuntimeError("No portal username found; configure credentials first.")` when either is empty (the same message as today). Remove `KB_SETTINGS` and the hardcoded path. Then update `tests/apps/incident` tests that reference `KB_SETTINGS` or the KB fallback: replace each 1:1 with the suite-store equivalent and note it in `docs/test-baseline.md`.

- [ ] **Step 6: Settings dialog split.** The credential fields (username, password, portal URL) are removed from `gui/settings_dialog.py`; they live in the suite Settings tab now. The weights and other non-secret fields stay. Turn the dialog's content into a `QWidget` page (`SettingsPage`) and show it as a sub-tab "Weights & settings" in the Incident tab. `MainWindow`'s left/right splitter becomes the sub-tab "Run & report". The last-report bar stays where it is. Remove `theme.py`'s stylesheet application; keep its colour constants.

- [ ] **Step 7: Output folder.** The default output dir becomes `Documents\Contoso Reports\Incident Reports` when the user has not set one (spec §11.6). Leave `--selftest` in `app.py` but do not route to it from the suite.

- [ ] **Step 8: Adapter.** Create a `QTabWidget` containing "Run & report" (the embedded `MainWindow` with `Qt.Widget`) and "Weights & settings" (`SettingsPage`), then call `window.set_app_widget("Incident Reports", tabs)`.

- [ ] **Step 9: Run.** `pytest tests/suite/test_adapter_incident.py tests/apps/incident tests/golden -q`. Expected: PASS.

- [ ] **Step 10: Commit.** `git commit -m "feat(incident): embed as tab, shared sign-in with 2FA, TLS verified"`

### Task 13: Report Downloader tab (Tkinter → PySide6 port)

**Files:**
- Create: `apps/report_downloader/qt/__init__.py`, `apps/report_downloader/qt/panel.py`, `apps/report_downloader/qt/client_list.py`, `apps/report_downloader/qt/roster_dialog.py`, `apps/report_downloader/qt/suite_automation.py`
- Unchanged: `apps/report_downloader/automation/browser.py`. Its launch args, including `--disable-blink-features=AutomationControlled`, stay as they are because the portal flow depends on them. This is noted in the security report.
- Modify: `apps/report_downloader/config.py:68-72` (surface errors)
- Delete: `apps/report_downloader/gui.py`, `splash.py`, `client_list.py`, `roster_dialog.py` (Tk). Their tests are replaced 1:1.
- Create: `reporting_suite/adapters/downloader.py`
- Test: `tests/apps/downloader/test_qt_panel.py`, `test_qt_client_list.py`, `test_qt_roster_dialog.py`, `test_suite_automation.py`

**Interfaces:**
- Consumes: `worker.run_job(spec, auto, events, stop_flag)` unchanged, `events.*` unchanged, `roster.*` unchanged, `folders.*` unchanged, `validators.*` unchanged, `config.*`, `hooks.state_for/capture/on_shutdown`.
- Produces: `qt.panel.DownloaderPanel(QWidget)` with exactly the fields of `gui.py:_build_ui`:
  - portal URL (read-only, from suite settings), username and password (read-only display "from Settings")
  - start date / end date (`QDateEdit` with calendar popup; default = `_previous_month_range(today)`, same function moved verbatim into `qt/panel.py`)
  - report checkboxes (Total Effort, Momentum)
  - the client checklist (`qt.client_list.ClientList`) with a "Manage clients…" button that opens `qt.roster_dialog.RosterDialog`
  - "Choose output folder…" plus four folder fields (Effort PDF, Effort Excel, Momentum, Billing)
  - "Show browser" (headless toggle), Start, Stop, the progress bar (overall plus report label), and the log pane (read-only, with Copy / Save / Clear)
- Produces: `qt.suite_automation.SuiteAutomation(PlaywrightAutomation)`:
  - `launch(...)` wraps the parent context manager and applies `hooks.state_for("reports")` via `state.apply_sync` when present.
  - `login(page, ...)` calls the parent, then `hooks.capture("reports", page.context)`.
  - `disconnect(page)` returns `True` without clicking; the log line "Disconnected cleanly." becomes "Session kept for this launch; it disconnects when the suite closes." That one string edit in `worker.py` is the only worker change.
  - At mount, the adapter registers `hooks.on_shutdown(_disconnect_reports)`. That function, if a reports state exists, launches headless, applies the state, goes to the reports URL, and calls `browser.disconnect(page)`.
- Behaviour parity rules: validation messages, defaults, config save/load (`Remember` checkbox semantics move to Settings, while folders and clients keep saving to `%LOCALAPPDATA%\ReportDownloader`), and the event polling interval (`_poll_events` every 100 ms via `QTimer`) are all copied from `gui.py`.

- [ ] **Step 1: Inventory.** Read `apps/report_downloader/gui.py` fully. Write `docs/rd-port-inventory.md` as a table of every widget, default, validator call, message box text, and handler, each mapped to its Qt equivalent. This table is the acceptance checklist for Step 6.

- [ ] **Step 2: Write the failing tests.**

```python
def test_start_builds_same_jobspec(qapp, tmp_appdata, memory_vault, monkeypatch):
    from report_downloader.qt.panel import DownloaderPanel
    captured = {}
    monkeypatch.setattr("report_downloader.qt.panel.start_worker", lambda spec, auto: captured.setdefault("spec", spec))
    from reporting_suite.settings import store, secrets
    d = store.load(); d["reports_username"] = "u"; store.save(d); secrets.save_password("reports", "u", "p")
    p = DownloaderPanel(); p.set_test_state(clients=["Acme"], parent_dir=tmp_appdata)
    p.start_button.click()
    s = captured["spec"]
    assert s.username == "u" and s.password == "p" and s.clients == ["Acme"]
    assert s.url == "http://reports.contoso.example"

def test_validation_blocks_empty_clients(qapp, tmp_appdata, memory_vault):
    from report_downloader.qt.panel import DownloaderPanel
    p = DownloaderPanel(); p.set_test_state(clients=[], parent_dir=tmp_appdata)
    p.start_button.click()
    assert "client" in p.last_error.lower()

def test_previous_month_range_unchanged():
    from datetime import date
    from report_downloader.qt.panel import _previous_month_range
    assert _previous_month_range(date(2026, 3, 15)) == (date(2026, 2, 1), date(2026, 2, 28))

def test_suite_automation_reuses_and_captures(monkeypatch):
    from report_downloader.qt.suite_automation import SuiteAutomation
    stored = {}
    monkeypatch.setattr("reporting_suite.auth.hooks.capture", lambda portal, ctx: stored.setdefault(portal, ctx))
    monkeypatch.setattr("report_downloader.automation.browser.login", lambda page, **k: None)
    class P: context = "CTX"
    SuiteAutomation().login(P(), username="u", password="p")
    assert stored == {"reports": "CTX"}
    assert SuiteAutomation().disconnect(object()) is True

def test_config_corrupt_is_reported(tmp_path, monkeypatch):
    from report_downloader import config
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    p = tmp_path / "ReportDownloader" / "config.json"; p.parent.mkdir(); p.write_text("{bad")
    cfg = config.load_config()
    assert cfg.load_error
```
Match `load_config`/`load_error` to the real function names in `config.py`. If the loader is named differently, use its name and add a `load_error: str = ""` field to its returned dataclass.

- [ ] **Step 3: Run them.** Expected: FAIL.

- [ ] **Step 4: Implement `qt/client_list.py` and `qt/roster_dialog.py`.** Port each from its Tk original method by method, with the same public methods (`checked()`, `set_clients()`, select all / none, filter box) and the same dialog actions (add / rename / remove, with the same confirmation texts). Port the Tk tests `test_client_list.py` and `test_roster_dialog.py` to Qt assertions 1:1 in the new test files, then delete the Tk tests.

- [ ] **Step 5: Implement `qt/panel.py` and `qt/suite_automation.py`.** The worker runs in a `threading.Thread` exactly as `gui.py:_on_start` does today. A `QTimer` polls `events.drain(q)` every 100 ms and applies `LogEvent`, `ProgressEvent` and `SummaryEvent` exactly as `_poll_events` does. The password comes from `secrets.load_password("reports", username)` at Start and is placed only into `JobSpec`.

- [ ] **Step 6: Inventory check.** Go row by row through `docs/rd-port-inventory.md` and tick each item against the running panel.

- [ ] **Step 7: Config errors.** In `config.py:68-72`, a decrypt failure or corrupt JSON sets `load_error` with a plain message instead of silently resetting. The panel shows it in its banner. The file is moved aside to `config.json.corrupt` (spec §11.7).

- [ ] **Step 8: Adapter.** Sub-tabs "Run" (dates, reports, Start/Stop, progress, log), "Clients" (checklist plus manage), and "Save folders" (four pickers). One `DownloaderPanel` owns all the widgets; the adapter just places its three child containers (`panel.run_page`, `panel.clients_page`, `panel.folders_page`) in a `QTabWidget`.

- [ ] **Step 9: Run.** `pytest tests/apps/downloader tests/golden -q`. Expected: PASS. `test_worker.py` must pass unmodified except for the single disconnect-message string assertion; update only that line and note it.

- [ ] **Step 10: Commit.** `git commit -m "feat(downloader): PySide6 port, shared reports-portal session"`

### Task 14: Credit and version in generated outputs

**Files:**
- Modify: `apps/incident_scraper/report/html_dashboard.py:501` (footer), `apps/incident_scraper/report/excel_writer.py` (cover sheet: one added row at the bottom of existing content)
- Modify: `apps/rmx/gui/pdf_export.py:339` (`_footer`: add a centred credit line beside "Page x of y")
- Modify: `apps/wtr/report/pdf_writer.py` (page footer), `apps/wtr/report/excel_writer.py` (one row two rows below the grand total, in a merged muted cell), `apps/wtr/notify/outlook.py` (one line appended to the body)
- Modify: `apps/report_downloader/worker.py` (RUN SUMMARY first line)
- Test: `tests/suite/test_output_credit.py`

**Interfaces:**
- Consumes: `credit.credit_line_for_reports(app_name, app_version)`, with app names `"Incident Report Scraper"`, `"Resource Matrix"`, `"Weekly Time Ledger"` and `"Report Downloader"`, and versions from each package's existing `__version__`/`APP_VERSION`.

- [ ] **Step 1: Write the failing tests.** Generate each output from the same fixtures the app tests already use and assert that the credit string appears:
  - Incident: `report.html` text and the `incidents.xlsx` cover sheet cell values
  - rmx: render a PDF with `export_pdf` and extract its text with `QPdfDocument`; if that is unavailable, assert that `_footer` draws the string by monkeypatching `QPainter.drawText` and collecting the strings
  - WTR: workbook cell values; the PDF via the same `drawText` capture; the email body string from the function that builds it
  - Downloader: the first `LogEvent` of the summary

- [ ] **Step 2: Run them.** Expected: FAIL.

- [ ] **Step 3: Implement** the additive lines. Do NOT shift any existing cell. In WTR the credit row goes at `total_row + 2`; confirm that no existing content lives there by reading `excel_writer.py:310-356`. If it does, use the first empty row below all content.

- [ ] **Step 4: Run.** `pytest tests/suite/test_output_credit.py tests/apps tests/golden -q`. Expected: PASS. The golden harness ignores the credit strings by design. Any other golden diff means the insert moved content, which is a bug.

- [ ] **Step 5: Commit.** `git commit -m "feat: credit and version line on every generated report"`

### Task 15: Home tab wiring, Help and About

**Files:**
- Modify: `reporting_suite/shell/home_tab.py`, `reporting_suite/__main__.py`
- Create: `reporting_suite/shell/help.py`, `reporting_suite/shell/about.py`
- Test: `tests/suite/test_home_wiring.py`

**Interfaces:**
- `broker.on_change` → `HomeTab.set_signed_in`, marshalled to the GUI thread via a queued signal.
- Each adapter's `mount` returns its widget and also exposes `last_run() -> tuple[str, str | None]`, read from the app's existing last-run records:
  - incident: `last_report.json`
  - wtr: `store/last_run.py`
  - rmx: the settings' last period refresh time, if recorded; otherwise "—"
  - downloader: the newest file in the billing folder
- `help.open_guide()` opens the bundled `docs/user-guide/Contoso-Reporting-Suite-User-Guide.pdf` via `QDesktopServices.openUrl`. The PDF is copied to `%LOCALAPPDATA%\Contoso Reporting Suite\` first, because the PyInstaller temp dir path is ugly.
- `about.AboutDialog` shows the logo, suite version, credit, the four app names with their own versions, and a "Security report" link.

- [ ] **Step 1: Write the failing tests.** Covered behaviours: `on_change` from a worker thread updates the label text; the Help button calls `open_guide`; the About dialog contains `credit.CREDIT` and all four app versions.

- [ ] **Step 2: Implement.**

- [ ] **Step 3: Run.** Expected: PASS.

- [ ] **Step 4: Commit.** `git commit -m "feat(shell): live home status, help and about"`

---

## Phase E — Hardening and packaging

### Task 16: Security pass and report

**Files:**
- Create: `reporting_suite/security/redact.py`, `reporting_suite/security/logs.py`, `docs/SECURITY-REPORT.md`
- Modify: `apps/report_downloader/worker.py:_redact` and `automation/browser.py:~140` to call `reporting_suite.security.redact.redact`
- Test: `tests/suite/test_redact.py`, `tests/suite/test_bundle_contents.py`

**Interfaces:**
- Produces: `redact.redact(text: str, secret: str) -> str`. It masks the raw secret, `urllib.parse.quote(secret)`, `quote_plus(secret)`, the HTML-escaped form, and the JSON-escaped form, but leaves secrets shorter than 4 chars alone except for an exact full-string match.
- Produces: `logs.log_dir() -> Path` (`%LOCALAPPDATA%\Contoso Reporting Suite\logs`, created with the user's default ACL) and `logs.install()`, which sets up a rotating file handler (5 × 2 MB) plus a `logging.Filter` that redacts the current support and reports passwords, loaded lazily.

- [ ] **Step 1: Write the failing tests.**

```python
from reporting_suite.security.redact import redact
def test_redact_url_encoded():
    s = "p@ss w&rd%"
    msg = f"raw={s} url=p%40ss%20w%26rd%25 plus=p%40ss+w%26rd%25"
    out = redact(msg, s)
    assert s not in out and "p%40ss" not in out
def test_redact_empty_secret_noop():
    assert redact("hello", "") == "hello"
```
`test_bundle_contents.py` (skipped until `dist/` exists) walks the built folder and fails if any file matches `*.csv`, `portal_users.json`, `contoso_users.json`, `*holidays_all*.json`, `Sample Output`, `Raw Data`, `recon`, `live`, `cmd.json`, `*.sql`, `.env` or `client_key.json`.

- [ ] **Step 2: Implement and run.** Expected: PASS.

- [ ] **Step 3: Write the audit.** Run `git grep -nE "(password|secret|token)\s*=\s*['\"][^'\"]+" -- apps reporting_suite` and `git grep -n "verify=False\|ignore_https_errors\|shell=True\|eval(\|exec("`. Fix or justify every hit.

- [ ] **Step 4: Write `docs/SECURITY-REPORT.md`.** For each finding: ID, app, severity (High/Medium/Low/Info), description, evidence (file:line in the original project), action taken in the suite, and residual risk. Include every survey finding:
  - HTTP reports portal
  - TLS ignore (fixed)
  - hardcoded user path (fixed)
  - silent config reset (fixed)
  - weak redaction (fixed)
  - PII in project folders synced to OneDrive (not shipped; recommend moving them out of OneDrive)
  - `live/cmd.json` arbitrary JS (not shipped)
  - `.claude/settings.local.json` broad allow (dev only)
  - hardcoded seed rosters (kept, functional; flagged)
  - `@UserId = 76` in SQL (portal-side; flagged)
  - plaintext customer data in Incident `output/` (now under Documents; flagged)
  - `client_key.json` de-pseudonymisation map (flagged)
  - the exe is unsigned (recommend a code-signing cert)
  - the decompilable bytecode limitation of the credit lock
  - the probe result for HTTPS on reports (see Step 5)

- [ ] **Step 5: HTTPS probe.** Run `.venv/Scripts/python -c "import urllib.request,ssl; print(urllib.request.urlopen('https://reports.contoso.example', timeout=10).status)"`. If it returns 200 with a valid certificate, STOP and ask the user whether to switch the default `reports_url` to https. Record the outcome in the report.

- [ ] **Step 6: Commit.** `git commit -m "security: redaction, log location, bundle-content guard, security report"`

### Task 17: Packaging (one exe, bundled Chromium, version resource)

**Files:**
- Create: `build/suite.spec`, `build/version_info.txt`, `build/build.bat`
- Test: re-enable the `tests/apps/downloader/test_build_spec.py` checks retargeted to `build/suite.spec`

**Interfaces:**
- Produces: `dist/ContosoReportingSuite-v2.0.0/ContosoReportingSuite.exe` (one-dir build; the folder is zipped for distribution as `ContosoReportingSuite-v2.0.0.zip`). One-dir is used because one-file with about 300 MB of Chromium extracts to temp on every launch, which would slow startup beyond the splash.

- [ ] **Step 1: `version_info.txt`.** A PyInstaller `VSVersionInfo` with FileVersion/ProductVersion `2.0.0.0`, CompanyName `Contoso Ltd`, FileDescription `Contoso Reporting Tools Suite`, ProductName `Contoso Reporting Tools Suite`, LegalCopyright `© 2026 Contoso Ltd · Developed by Abdul Raqeeb Khatri & Claude`, and Comments `Developed by Abdul Raqeeb Khatri & Claude`.

- [ ] **Step 2: `suite.spec`.**
- **Entry and paths:** `reporting_suite/__main__.py`; `pathex=['.', 'apps']`.
- **datas:** `reporting_suite/assets`, each `apps/<pkg>/_assets`, `docs/user-guide/*.pdf`, `docs/SECURITY-REPORT.md`, and Playwright's Chromium for revision 1.49.0. Copy the `browsers.json`-driven selection logic from the original `Report Downloader/build.spec`; set `PLAYWRIGHT_BROWSERS_PATH` at runtime in `__main__.py` when frozen, the same way `report_downloader/main.py` does.
- **Collection:** `collect_all` for playwright, PySide6 and vaderSentiment; hiddenimports for the keyring Windows backends and `win32timezone`.
- **excludes:** the union of the three apps' Qt excludes plus numpy/pandas.
- **Build options:** `icon='reporting_suite/assets/suite.ico'`, `version='build/version_info.txt'`, `console=False`, `upx=False`.

- [ ] **Step 3: Build.** `build\build.bat` runs `.venv\Scripts\python -m PyInstaller build\suite.spec --noconfirm --distpath dist --workpath build\out`.

- [ ] **Step 4: Bundle guard.** Run `pytest tests/suite/test_bundle_contents.py tests/apps/downloader/test_build_spec.py -q`. Expected: PASS.

- [ ] **Step 5: Clean-profile smoke.** Create a fresh local Windows test user, or run with `APPDATA`, `LOCALAPPDATA` and `USERPROFILE` pointed at an empty temp folder, with Chrome removed from PATH influence (the launch should not need it). Launch the exe and check that:
  - the splash plays
  - Settings opens with the welcome banner
  - the exe properties (right-click → Properties → Details) show the version and credit
  - closing the app leaves no `storage_state`/cookie file anywhere under the temp profile (`dir /s` for `*.json` newer than launch; only `settings.json` is allowed)

- [ ] **Step 6: Tamper smoke.** Copy the dist folder, patch the string `Abdul Raqeeb Khatri` inside `_internal/base_library.zip` or the PYZ with any same-length text (a hex editor on the PYZ entry is fine), and launch. Expected: the tamper notice, and the app exits. Delete the copy.

- [ ] **Step 7: Commit.** `git commit -m "build: single suite exe with bundled Chromium and version resource"`

---

## Phase F — Live runs and documentation (user present)

### Task 18: Live end-to-end smoke — USER SIGN-IN REQUIRED

- [ ] **Step 1: Prompt the user.** Message: "Ready for the live test. Please open the exe at `dist/...`, enter credentials in Settings if they are not imported, and keep your authenticator handy. You should be asked for a code exactly once."
- [ ] **Step 2: Have them run the apps in order.**
  1. Resource Matrix → Refresh from portal (expect one 2FA prompt).
  2. Weekly Time Ledger → Run report for last week (expect no prompt).
  3. Incident Reports → Run (expect no prompt).
  4. Report Downloader → one client, Total Effort, last month (expect no 2FA; it is a different portal).
- [ ] **Step 3: Check the outputs.** Compare each output against the same run made with the original app the same day. For each of rmx, wtr and incident, ask the user to run the original exe once for the comparison. Numbers must match.
- [ ] **Step 4: Record the results** in `docs/live-smoke-2026-xx-xx.md`, with no PII (counts and pass/fail only).

### Task 19: Restore "Resource Matrix monthly v2 (fast)" on the portal — USER SIGN-IN REQUIRED

- [ ] **Step 1: Prepare the SQL source.** From the original project (not the suite), confirm that `Resource Matrix monthly v2 (fast).txt` equals `sql/corrected-copy2.sql` apart from line endings: `diff <(tr -d '\r' < A) <(tr -d '\r' < B)`. Expected: no diff.
- [ ] **Step 2: Check the portal first.** Ask the user to sign in on the portal in their browser and check Reports → Custom Reports for the name. Either the report is missing entirely (use `create_report.py`), or it exists with blank SQL (use `update_report.py` with its hardcoded `NAME`/`SQL_FILE` pointed at v2, passed as a temporary local edit in the original project's scripts folder and reverted afterwards).
- [ ] **Step 3: Open the session.** Ask the user to run `! cd "../Projects to Compile/resource-matrix" && python scripts/live_session.py` and enter the 2FA code.
- [ ] **Step 4: Fill the form.** Run `python scripts/create_report.py "Resource Matrix monthly v2 (fast).txt" "Resource Matrix monthly v2 (fast)"`. It fills the form and does NOT save.
- [ ] **Step 5: STOP.** Show the user what was filled (the name, the first and last 5 SQL lines, and the line count) and ask for explicit approval before Save. Only on a "yes" does the user (or the script's Save step, if the user asks for it) save.
- [ ] **Step 6: Verify.** In the suite, use Resource Matrix → Refresh from portal. The export must find exactly one "Resource Matrix monthly v2 (fast)", download it, and the matrix must load with 35 columns. Record this in `docs/live-smoke-*.md`.
- [ ] **Step 7: Clean up.** Delete `live/cmd.json` and stop `live_session.py`.

### Task 20: Screenshot capture, blur and annotation

**Files:**
- Create: `scripts/capture_screens.py`, `scripts/annotate.py`, `docs/user-guide/screens/` (blurred and annotated only; raw captures go to the gitignored `docs/user-guide/raw-screens/`)

**Interfaces:**
- `capture_screens.py` launches the suite in-process with `SUITE_CAPTURE=1`. It walks a list of `(id, tab path, setup callable)` entries, calls `widget.grab()` for each, and saves the PNG plus a JSON of named widget rectangles (`objectName` → rect in screenshot coordinates). It also emits `blur` rectangles for widgets tagged `setProperty("pii", True)`: name columns in tables, the client checklist, roster lists, the log panes and usernames. Tasks 10–13 widgets must be tagged; add the tags here where missing.
- `annotate.py` (Pillow) applies a Gaussian blur of radius 12 to each blur rect, then draws numbered brand-coloured circular callouts (28 px, white bold number) and warm-coloured arrows to the target rect centres from a per-screenshot `callouts.yaml` (`id`, `target objectName`, `label`). It writes `screens/<id>.png`, plus `screens/<id>.legend.json` (number → label) for the guide.

- [ ] **Step 1: Write the screen list.** It covers at least: splash (frame at about 1.5 s), Home, Settings (empty), Settings (filled, password masked), the 2FA dialog, every app tab and sub-tab in both the before-run and after-run states, the progress state, the About dialog, and one sample of each output (opened HTML dashboard, Excel, PDF; captured via screenshot of the file opened in its viewer, then blurred).
- [ ] **Step 2: User present for the after-run states.** These need real runs, so sign-in is required.
- [ ] **Step 3: Review the blur.** Generate the screens, then review every image manually for unblurred names, client names or figures. Fix the rects and regenerate. Do not proceed until every image is clean.
- [ ] **Step 4: Commit** only `docs/user-guide/screens/` and the scripts.

### Task 21: Beginner user guide (PDF + in-app Help)

**Files:**
- Create: `docs/user-guide/guide.html` (source), `scripts/build_guide.py`, `docs/user-guide/Contoso-Reporting-Suite-User-Guide.pdf`

- [ ] **Step 1: Write the guide** in plain, short sentences ("Click the blue **Start** button. A green bar fills up while it works."). Each step has a screenshot with numbered callouts and a legend under it. Chapters:
  1. What this app is and what it is for (one paragraph per tool, written for someone new to the job)
  2. Before you start: what you need (Windows, your portal username and password, the authenticator app on your phone)
  3. Installing: unzip, where to put the folder, making a desktop shortcut, the "Windows protected your PC" prompt (unsigned exe) and how to proceed
  4. First launch: the animation, the Welcome banner, Settings step by step (each field explained, the Test sign-in button, what "Saved" means, where the password is kept and why that is safe), and importing from the old apps
  5. The 2FA code: what it is, where it comes from, the 30-second rule, what "refused" means, and that you only enter it once per launch
  6. Home tab: every element
  7. Incident Reports: Run & report and Weights & settings. Every button and field, what each metric means (troublemakers, resolvers, effort score with its weights, sentiment, backlog age; taken from each app's existing docs/specs with no reinterpretation), and where outputs go and how to open them
  8. Resource Matrix: every control, Capacity, Utilisation, Load, Sprint Accuracy, the red/amber meanings, Roster unticking, Save as PDF, Refresh from portal
  9. Weekly Time Ledger: choosing the week, People/Roster, Members/Departments/Billable review, Rules, Email now, every column of the General Report and every flag colour
  10. Report Downloader: dates, reports, clients, folders, Start/Stop, reading the log and run summary, the Litware billing CSV
  11. Signing out and closing; what happens to your session
  12. Troubleshooting: an A–Z of every user-visible error message string in the four apps (collected via `git grep -n "QMessageBox\|LogLevel.ERROR\|raise LoginFailed\|banner.setText" apps reporting_suite`), each with "what it means" and "what to do"
  13. FAQ and glossary
  14. About: version 2.0.0, Developed by Abdul Raqeeb Khatri & Claude

  Every page footer: `Contoso Reporting Tools Suite v2.0.0 · Developed by Abdul Raqeeb Khatri & Claude · Page N`.

- [ ] **Step 2: Build the PDF.** `build_guide.py` renders `guide.html` to PDF with Playwright Chromium (`page.pdf(format="Letter", display_header_footer=True, footer_template=...)`), embedding the screens from Step 1 of Task 20.
- [ ] **Step 3: Accuracy pass.** For every instruction in the guide, perform it in the built exe and tick it. Fix any wording that does not match the UI exactly (button labels are quoted verbatim).
- [ ] **Step 4: Rebuild the exe** (Task 17 Step 3) so Help opens the final PDF, then re-run `tests/suite` and `tests/apps`.
- [ ] **Step 5: Commit.** `git commit -m "docs: beginner user guide with annotated screenshots"`

---

## Final verification

- [ ] `pytest -q` from the suite root passes: all suite tests, all app tests (counts match `docs/test-baseline.md` minus the documented adjustments), and all golden tests.
- [ ] The exe launches on a clean profile, and the live smoke (Task 18) is recorded.
- [ ] `docs/SECURITY-REPORT.md` is complete, and the user has decided on the HTTPS question.
- [ ] Use superpowers:requesting-code-review for a whole-branch review, then superpowers:finishing-a-development-branch.
