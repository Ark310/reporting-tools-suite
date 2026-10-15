"""Dev-only diagnostic: why do incident detail pages parse empty?

Signs in once (2FA dialog), lists incidents, opens ONE detail page and reports only
structure: landed URL path, sign-in page or not, element counts, field LABELS (UI
captions) and how many values are non-empty at 3s/8s/15s. Prints no incident content.
"""
import asyncio
import sys
import threading
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "apps")]

from PySide6.QtCore import QObject, Signal  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from reporting_suite.auth import hooks, portals  # noqa: E402
from reporting_suite.auth.broker import SessionBroker  # noqa: E402
from reporting_suite.auth.code_prompt import GuiCodeProvider  # noqa: E402
from reporting_suite.settings import store  # noqa: E402
from reporting_suite.shell import theme  # noqa: E402

COUNT_JS = """() => ({
  dropdowns: document.querySelectorAll('app-searchable-dropdown').length,
  floatingLabels: document.querySelectorAll('span.floating-input-label').length,
  floatingInputs: document.querySelectorAll('input.floating-input-field').length,
  inputs: document.querySelectorAll('input').length,
  textareas: document.querySelectorAll('textarea').length,
  labels: document.querySelectorAll('label').length,
  bodyChars: (document.body.innerText || '').length,
  hasSignInForm: !!document.querySelector('#password, input[type=password]'),
  customTags: Array.from(new Set(Array.from(document.querySelectorAll('*'))
     .map(e => e.tagName.toLowerCase()).filter(t => t.includes('-')))).slice(0, 40),
})"""


async def probe(out):
    from incident_scraper.creds import load_credentials
    from incident_scraper.parser import extract_incident_fields
    from incident_scraper.run import _LiveOps
    base, _, _ = load_credentials()
    ops = _LiveOps(base, "", "", 1)
    try:
        rows = await ops.discover()
        out(f"discovered rows: {len(rows)}; row keys: {sorted(rows[0].keys()) if rows else []}")
        iid = rows[0]["incident_id"]; pid = rows[0].get("portal_id") or ""
        def mask(u):
            path = urlsplit(u).path
            for v in (str(iid), str(pid)):
                if v: path = path.replace(v, "<id>" if v == str(iid) else "<portal_id>")
            return path
        pg = await ops._br.new_page()
        # 1) What a person clicks on the list page.
        await pg.goto(f"{ops.base}/timeledger/incidents", wait_until="domcontentloaded")
        await pg.wait_for_timeout(5000)
        info = await pg.evaluate("""() => {
          const norm = s => (s || '').replace(/ +/g, ' ').trim();
          const row = document.querySelector('tbody tr');
          if (!row) return {row: false};
          const ctrls = Array.from(row.querySelectorAll('a, button')).map(e => ({
            tag: e.tagName.toLowerCase(), title: e.getAttribute('title') || '',
            aria: e.getAttribute('aria-label') || '', text: norm(e.innerText).slice(0, 20),
            href: e.getAttribute('href') || '', routerLink: e.getAttribute('ng-reflect-router-link') || ''}));
          return {row: true, ctrls, rowClickable: !!row.getAttribute('ng-reflect-router-link') || row.style.cursor === 'pointer'};
        }""")
        for c in info.get("ctrls", []):
            for k in ("href", "routerLink", "text"):
                for v in (str(iid), str(pid)):
                    if v: c[k] = c[k].replace(v, "<id>")
        out(f"list first-row controls: {info}")
        # In-app (router) navigation from the loaded list page to several incidents, incl. old ones.
        sample = [rows[0]["incident_id"], rows[len(rows) // 2]["incident_id"], rows[-1]["incident_id"]]
        for n, target in enumerate(sample):
            await pg.evaluate("""(id) => { history.pushState({}, '', '/timeledger/incidents/' + id);
                                         window.dispatchEvent(new PopStateEvent('popstate', {state: {}})); }""", str(target))
            await pg.wait_for_timeout(3500)
            parsed = await extract_incident_fields(pg)
            filled = sum(1 for k in ("fields", "dropdowns", "textareas") for v in (parsed.get(k) or {}).values() if v)
            path = urlsplit(pg.url).path.replace(str(target), "<id>")
            out(f"router-nav sample {n}: path={path} non-empty values={filled}")
        # Full reload of the same address in this tab, for contrast.
        await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_timeout(3500)
        out(f"full reload of a detail address -> {urlsplit(pg.url).path.split('/')[1:3]}")
        await pg.close()
    finally:
        await ops.close()


class Done(QObject):
    finished = Signal()


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    theme.apply(app)
    provider = GuiCodeProvider()
    broker = SessionBroker({"support": portals.support_sign_in(provider)})
    hooks.install(broker, lambda: {"support": store.load()["support_url"]})
    done = Done()
    done.finished.connect(app.quit)

    def work():
        try:
            asyncio.run(probe(lambda s: print(s, flush=True)))
        except Exception as e:
            print("ERROR", type(e).__name__, str(e)[:300], flush=True)
        done.finished.emit()

    threading.Thread(target=work, daemon=True).start()
    app.exec()


if __name__ == "__main__":
    main()
