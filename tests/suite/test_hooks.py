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
    def clear_cookies(self): self.cookies_value = None; self.cleared = getattr(self, 'cleared', 0) + 1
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

def test_second_attempt_clears_cookies():
    make(["old", "new"]); c = Ctx(expired={"old"})
    hooks.attach_support(c, "https://portal.contoso.example")
    assert c.cleared == 1

class APage(Page):
    async def goto(self, url, **k): Page.goto(self, url, **k)
    async def close(self): pass
    async def wait_for_load_state(self, *a, **k): pass

class ACtx(Ctx):
    async def add_cookies(self, c): Ctx.add_cookies(self, c)
    async def add_init_script(self, script=None, **k): Ctx.add_init_script(self, script)
    async def clear_cookies(self): Ctx.clear_cookies(self)
    async def new_page(self): return APage(self)

async def test_async_attach_happy():
    make(["ok"]); c = ACtx()
    await hooks.attach_support_async(c, "https://portal.contoso.example")
    assert c.cookies_value == "ok" and c.scripts

async def test_async_attach_reprompts():
    make(["old", "new"]); c = ACtx(expired={"old"})
    await hooks.attach_support_async(c, "https://portal.contoso.example")
    assert c.cookies_value == "new"

def test_run_shutdown_survives_clear_error():
    b = make(["x"])
    def boom(): raise RuntimeError("x")
    b.clear = boom
    hooks.run_shutdown()
