import sys
import types
import pytest
import keyring
from keyring.backend import KeyringBackend
from reporting_suite.auth import portals
from reporting_suite.auth.broker import SignInCancelled
from reporting_suite.settings import secrets, store
from reporting_suite.settings.url_policy import UrlRejected

class MemoryVault(KeyringBackend):
    priority = 1
    def __init__(self): self.d = {}
    def get_password(self, s, u): return self.d.get((s, u))
    def set_password(self, s, u, p): self.d[(s, u)] = p
    def delete_password(self, s, u): self.d.pop((s, u), None)

@pytest.fixture
def vault(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    old = keyring.get_keyring(); v = MemoryVault(); keyring.set_keyring(v)
    yield v
    keyring.set_keyring(old)

class FakeLoginFailed(Exception):
    pass

def install_fakes(monkeypatch, login_fn, browser_cls=None):
    class Ctx:
        def storage_state(self): return {"cookies": [], "origins": [], "marker": 1}
    class PB:
        def __init__(self, base, headless=True): self.context = Ctx()
        def __enter__(self): return self
        def __exit__(self, *a): return False
    browser_mod = types.ModuleType("wtr.portal.browser"); browser_mod.PortalBrowser = browser_cls or PB
    login_mod = types.ModuleType("wtr.portal.login"); login_mod.LoginFailed = FakeLoginFailed; login_mod.login = login_fn
    monkeypatch.setitem(sys.modules, "wtr.portal.browser", browser_mod)
    monkeypatch.setitem(sys.modules, "wtr.portal.login", login_mod)

def configure(vault, user="alice", pw="pw", url="https://portal.contoso.example"):
    store.save({**store.load(), "support_url": url, "support_username": user})
    if pw:
        secrets.save_password("support", "alice" if not user else user, pw)

def test_cancelled_maps_to_signin_cancelled(vault, monkeypatch):
    configure(vault)
    def login(b, u, p, code_provider=None): raise FakeLoginFailed("Two-factor verification was cancelled.")
    install_fakes(monkeypatch, login)
    with pytest.raises(SignInCancelled):
        portals.support_sign_in(lambda: "1")()

def test_other_login_failure_reraised(vault, monkeypatch):
    configure(vault)
    def login(b, u, p, code_provider=None): raise FakeLoginFailed("Invalid username or password.")
    install_fakes(monkeypatch, login)
    with pytest.raises(FakeLoginFailed, match="Invalid username"):
        portals.support_sign_in(lambda: "1")()

def test_substring_cancelled_is_not_cancellation(vault, monkeypatch):
    configure(vault)
    def login(b, u, p, code_provider=None): raise FakeLoginFailed("Account was cancelled by admin")
    install_fakes(monkeypatch, login)
    with pytest.raises(FakeLoginFailed):
        portals.support_sign_in(lambda: "1")()

@pytest.mark.parametrize("user,pw", [("", "pw"), ("alice", "")])
def test_missing_credentials(vault, monkeypatch, user, pw):
    configure(vault, user=user, pw=pw if user else "")
    install_fakes(monkeypatch, lambda *a, **k: None)
    with pytest.raises(portals.CredentialsMissing):
        portals.support_sign_in(lambda: "1")()

def test_disallowed_url_rejected(vault, monkeypatch):
    configure(vault, url="https://evil.example.com")
    install_fakes(monkeypatch, lambda *a, **k: None)
    with pytest.raises(UrlRejected):
        portals.support_sign_in(lambda: "1")()

def test_success_returns_storage_state(vault, monkeypatch):
    configure(vault)
    install_fakes(monkeypatch, lambda *a, **k: None)
    assert portals.support_sign_in(lambda: "1")()["marker"] == 1

def test_works_inside_running_sync_playwright(vault, monkeypatch):
    from playwright.sync_api import sync_playwright
    configure(vault)
    class Ctx:
        def storage_state(self): return {"cookies": [], "origins": [], "marker": 2}
    class PB:
        def __init__(self, base, headless=True): self.context = Ctx()
        def __enter__(self): self._pw = sync_playwright().start(); return self
        def __exit__(self, *a): self._pw.stop(); return False
    install_fakes(monkeypatch, lambda *a, **k: None, browser_cls=PB)
    outer = sync_playwright().start()
    try:
        assert portals.support_sign_in(lambda: "1")()["marker"] == 2
    finally:
        outer.stop()
