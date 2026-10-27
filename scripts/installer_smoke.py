"""Dev-only real install / upgrade / uninstall smoke of the per-user installer.

    .venv/Scripts/python scripts/installer_smoke.py [path\\to\\Setup.exe]

Side effects (all undone at the end): a silent install into a temp folder creates the
real per-user desktop + Start-menu shortcuts and the HKCU uninstall entry, exactly as
a user install would. The script refuses to run if that uninstall entry or either
shortcut already exists (a real install must never be overwritten or removed).

The installed exe runs with APPDATA / LOCALAPPDATA / USERPROFILE / HOME / TEMP
pointed at a temp profile (pre-seeded with a fake settings.json), so the user's real
%APPDATA%\\Contoso Reporting Suite is never read or written. The fake settings have
no usernames, so the keyring is never queried. No screenshots are taken.

Steps: install -> tree equals the Nuitka dist byte-for-byte, no unins* in {app},
shortcuts + HKCU entry present -> launch alive (no tamper exit) and suite.log says
"opened on Settings" -> plant a stale .dll, re-run the same installer over it
(upgrade) -> stale file gone, tree equal again, launch alive -> silent uninstall via
the registered UninstallString -> program dir, uninstaller dir, shortcuts and HKCU
entry gone; the temp profile's settings.json still present.
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import winreg
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist" / "nuitka" / "ContosoReportingSuite.dist"
SETUP = ROOT / "dist" / "ContosoReportingSuite-Setup-2.0.0.exe"
EXE = "ContosoReportingSuite.exe"
APP_NAME = "Contoso Reporting Tools Suite"
APP_ID = "{8C1F6A2E-5B7D-4E3A-9D21-DA7A50F7C0DE}"
UNINST_KEY = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}_is1"
ALIVE_S = 20
RESULTS: list[tuple[str, bool, str]] = []


def record(name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}{': ' + detail if detail else ''}", flush=True)
    return ok


def shell_folder(csidl: int) -> Path:
    buf = ctypes.create_unicode_buffer(260)
    ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buf)
    return Path(buf.value)


DESKTOP_LNK = shell_folder(0x10) / f"{APP_NAME}.lnk"      # CSIDL_DESKTOPDIRECTORY
PROGRAMS_LNK = shell_folder(0x02) / f"{APP_NAME}.lnk"     # CSIDL_PROGRAMS


def uninstall_entry() -> dict | None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINST_KEY) as k:
            out, i = {}, 0
            while True:
                try:
                    name, val, _ = winreg.EnumValue(k, i)
                except OSError:
                    return out
                out[name] = val
                i += 1
    except FileNotFoundError:
        return None


def tree(root: Path) -> dict[str, tuple[int, str]]:
    out = {}
    for p in root.rglob("*"):
        if p.is_file():
            h = hashlib.sha256()
            with p.open("rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
            out[p.relative_to(root).as_posix().lower()] = (p.stat().st_size, h.hexdigest())
    return out


def run_setup(setup: Path, app_dir: Path, log: Path) -> int:
    return subprocess.call([str(setup), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
                            "/CURRENTUSER", f"/DIR={app_dir}", f"/LOG={log}"])


def profile_env(profile: Path) -> dict:
    env = dict(os.environ)
    env.update(APPDATA=str(profile / "AppData" / "Roaming"),
               LOCALAPPDATA=str(profile / "AppData" / "Local"),
               USERPROFILE=str(profile), HOME=str(profile),
               TEMP=str(profile / "Temp"), TMP=str(profile / "Temp"),
               SUITE_TAMPER_AUTODISMISS="1")
    return env


def launch_check(label: str, app_dir: Path, profile: Path) -> None:
    log = profile / "AppData" / "Local" / "Contoso Reporting Suite" / "logs" / "suite.log"
    start = log.stat().st_size if log.is_file() else 0
    proc = subprocess.Popen([str(app_dir / EXE)], cwd=str(app_dir), env=profile_env(profile),
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    rc = None
    end = time.monotonic() + ALIVE_S
    while time.monotonic() < end and (rc := proc.poll()) is None:
        time.sleep(0.5)
    if rc is None:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
    record(f"{label}: alive {ALIVE_S}s (no tamper exit)", rc is None, f"exit code {rc}" if rc is not None else "")
    text = log.read_text("utf-8", errors="replace")[start:] if log.is_file() else ""
    record(f"{label}: suite.log 'opened on Settings'", "opened on Settings" in text)


def wait_for(cond, timeout: float) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.5)
    return cond()


def main() -> int:
    setup = Path(sys.argv[1]) if len(sys.argv) > 1 else SETUP
    if not setup.is_file():
        sys.exit(f"installer not found: {setup}")
    if uninstall_entry() is not None:
        sys.exit(f"STOP: HKCU\\{UNINST_KEY} already exists (a real install?); not touching it")
    for lnk in (DESKTOP_LNK, PROGRAMS_LNK):
        if lnk.exists():
            sys.exit(f"STOP: shortcut already exists: {lnk}; not touching it")

    tmp = Path(tempfile.mkdtemp(prefix="suite_inst_"))
    app_dir = tmp / "Programs" / APP_NAME
    uninst_dir = tmp / "Programs" / f"{APP_NAME} Uninstall"
    profile = tmp / "profile"
    settings = profile / "AppData" / "Roaming" / "Contoso Reporting Suite" / "settings.json"
    settings.parent.mkdir(parents=True)
    (profile / "Temp").mkdir()
    settings.write_text(json.dumps({"support_username": "", "reports_username": "",
                                    "smoke_marker": "installer_smoke"}), "utf-8")
    print(f"temp root: {tmp}")
    try:
        want = tree(DIST)

        # 1. fresh install
        t0 = time.monotonic()
        rc = run_setup(setup, app_dir, tmp / "install.log")
        record("install exit 0", rc == 0, f"rc={rc}, {time.monotonic() - t0:.0f}s")
        record("exe installed", (app_dir / EXE).is_file())
        got = tree(app_dir)
        record("{app} == dist byte-for-byte", got == want,
               f"{len(got)} files" if got == want else
               f"extra={sorted(set(got) - set(want))[:5]} missing={sorted(set(want) - set(got))[:5]} "
               f"diff={[k for k in want if k in got and got[k] != want[k]][:5]}")
        record("no unins* in {app}", not list(app_dir.glob("unins*")))
        record("uninstaller in sibling dir", (uninst_dir / "unins000.exe").is_file()
               and (uninst_dir / "unins000.dat").is_file())
        record("desktop shortcut", DESKTOP_LNK.is_file(), str(DESKTOP_LNK))
        record("Start-menu shortcut", PROGRAMS_LNK.is_file(), str(PROGRAMS_LNK))
        entry = uninstall_entry() or {}
        record("HKCU uninstall entry", bool(entry) and "unins000.exe" in entry.get("UninstallString", "")
               and str(uninst_dir).lower() in entry.get("UninstallString", "").lower(),
               f"DisplayName={entry.get('DisplayName')!r} DisplayVersion={entry.get('DisplayVersion')!r}")
        record("uninstall entry credit", entry.get("Comments") == "Developed by Abdul Raqeeb Khatri & Claude")
        launch_check("first launch", app_dir, profile)

        # 2. upgrade over itself, with a planted stale code file that must be cleared
        stale = app_dir / "stale_extra.dll"
        stale.write_bytes(b"MZ stale")
        rc = run_setup(setup, app_dir, tmp / "upgrade.log")
        record("upgrade exit 0", rc == 0, f"rc={rc}")
        record("upgrade cleared stale .dll", not stale.exists())
        got = tree(app_dir)
        record("{app} == dist after upgrade", got == want, f"{len(got)} files")
        record("still no unins* in {app}", not list(app_dir.glob("unins*")))
        launch_check("launch after upgrade", app_dir, profile)

        # 3. silent uninstall through the registered entry
        entry = uninstall_entry() or {}
        cmd = entry.get("QuietUninstallString") or entry.get("UninstallString", "")
        exe_path = cmd.split('"')[1] if cmd.startswith('"') else cmd.split(" /")[0]
        rc = subprocess.call([exe_path, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"])
        gone = wait_for(lambda: uninstall_entry() is None and not app_dir.exists()
                        and not uninst_dir.exists(), 120)
        record("uninstall exit 0", rc == 0, f"rc={rc}")
        record("program dir removed", not app_dir.exists())
        record("uninstaller dir removed", not uninst_dir.exists())
        record("HKCU uninstall entry removed", uninstall_entry() is None)
        record("desktop shortcut removed", not DESKTOP_LNK.exists())
        record("Start-menu shortcut removed", not PROGRAMS_LNK.exists())
        record("user settings.json kept", settings.is_file()
               and "installer_smoke" in settings.read_text("utf-8"))
        _ = gone
    finally:
        leftovers = [p for d in (DESKTOP_LNK.parent, PROGRAMS_LNK.parent)
                     for p in d.glob(f"*{APP_NAME}*.lnk")]
        for p in leftovers:
            print(f"removing leftover shortcut: {p}")
            p.unlink(missing_ok=True)
        if uninstall_entry() is not None:
            print(f"WARNING: HKCU\\{UNINST_KEY} still present")
        shutil.rmtree(tmp, ignore_errors=True)

    failed = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} passed" + (f"; FAILED: {failed}" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
