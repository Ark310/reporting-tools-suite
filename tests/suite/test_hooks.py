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
