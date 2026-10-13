"""Async browser wrapper. One browser + one shared context; each worker opens its
own page (tab), so the signed-in session is shared.
Adapted from Knowledge Base/scraper/portal/async_browser.py (adds .base).

In the Contoso Reporting Suite: bundled Chromium first, installed Chrome only
when the bundled browser is missing (spec 11.8), and certificate errors are no
longer waved through -- a portal with a bad certificate now fails the run with a
readable error in the live log (spec 11.4)."""
from __future__ import annotations
from playwright.async_api import async_playwright

class AsyncBrowser:
    def __init__(self, headless: bool = True, timeout_ms: int = 30_000, base: str = ""):
        self.headless = headless
        self.timeout_ms = timeout_ms
        self.base = base.rstrip("/")
        self._pw = None
        self._browser = None
        self.context = None

    async def open(self) -> "AsyncBrowser":
        self._pw = await async_playwright().start()
        try:
            try:
                self._browser = await self._pw.chromium.launch(headless=self.headless)
            except Exception:
                self._browser = await self._pw.chromium.launch(
                    headless=self.headless, channel="chrome")
            # TLS verification stays on: the session cookie travels on this context.
            self.context = await self._browser.new_context(accept_downloads=False)
            self.context.set_default_timeout(self.timeout_ms)
        except Exception:
            # The caller never gets an object to close, so release the driver here.
            await self.close()
            raise
        return self

    async def new_page(self):
        page = await self.context.new_page()
        page.set_default_timeout(self.timeout_ms)
        return page

    async def close(self):
        for closer in (
            lambda: self._browser.close() if self._browser else None,
            lambda: self._pw.stop() if self._pw else None,
        ):
            try:
                res = closer()
                if res is not None:
                    await res
            except Exception:
                pass
