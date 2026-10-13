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
    for attempt in range(2):
        state = _b().get_state("support")
        if attempt:
            context.clear_cookies()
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
    raise SessionRejected("The portal did not accept the sign-in. Try again from Settings \u2192 Sign out.")

async def attach_support_async(context, base: str) -> None:
    import asyncio
    for attempt in range(2):
        state = await asyncio.to_thread(_b().get_state, "support")
        if attempt:
            await context.clear_cookies()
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
    raise SessionRejected("The portal did not accept the sign-in. Try again from Settings \u2192 Sign out.")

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
    if _broker:
        try: _broker.clear()
        except Exception: pass

# --- close vetoes (ruling R17) ----------------------------------------------------
# An app whose original refused to close mid-run registers the same refusal here;
# the suite window asks before it closes.
_close_vetoes: list[Callable[[], "str | None"]] = []

def installed() -> bool:
    return _broker is not None

def on_close_request(fn: Callable[[], "str | None"]) -> None:
    """fn returns None when closing is fine, or the message saying why not."""
    _close_vetoes.append(fn)

def close_blockers() -> list[str]:
    out = []
    for fn in list(_close_vetoes):
        try:
            msg = fn()
        except Exception:          # a broken check must not trap the user in the app
            msg = None
        if msg:
            out.append(str(msg))
    return out
