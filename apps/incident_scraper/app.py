"""Entry point: QApplication + branded main window."""
from __future__ import annotations
import sys
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QIcon

import incident_scraper
from . import theme
from .gui.main_window import MainWindow

def _selftest() -> int:
    """Headless verification that the (possibly frozen) app can drive Playwright
    and log in — the Run path a window-open check can't verify. Mirrors
    ReportWorker's model (asyncio.run on a secondary thread). Writes the result +
    any traceback to %TEMP%/incident_selftest.txt (works even in console=False
    builds) and returns non-zero on failure. Never writes secrets."""
    import asyncio, os, tempfile, threading, traceback
    from .creds import load_credentials
    from .portal.async_browser import AsyncBrowser
    from .portal.tradedesk_login import tradedesk_login_once
    result = {}
    def work():
        async def go():
            base, user, pw = load_credentials()
            br = await AsyncBrowser(headless=True, base=base).open()
            try:
                result["login"] = await tradedesk_login_once(br, user, pw)
            finally:
                await br.close()
        try:
            asyncio.run(go())
            result["ok"] = True
        except Exception:
            result["ok"] = False
            result["tb"] = traceback.format_exc()
    t = threading.Thread(target=work)   # mirror ReportWorker's QThread
    t.start(); t.join()
    msg = "SELFTEST ok=%s login=%s\n%s" % (
        result.get("ok"), result.get("login"), result.get("tb", ""))
    print(msg)
    try:
        with open(os.path.join(tempfile.gettempdir(), "incident_selftest.txt"),
                  "w", encoding="utf-8") as f:
            f.write(msg)
    except Exception:
        pass
    return 0 if result.get("ok") else 1

def main() -> int:
    if "--selftest" in sys.argv:
        return _selftest()
    app = QApplication(sys.argv)
    app.setApplicationName("Contoso Incident Report Scraper")
    try:                                 # the suite theme, as in the suite's tab
        from reporting_suite.shell import theme as suite_theme
        suite_theme.apply(app)
    except ImportError:
        pass
    ico = theme.asset_path("incident_icon.ico")
    if ico:
        app.setWindowIcon(QIcon(str(ico)))
    win = MainWindow()
    win.show()
    return app.exec()

if __name__ == "__main__":
    raise SystemExit(main())
