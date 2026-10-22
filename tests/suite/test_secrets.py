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


# --- SUITE_KEYRING_SERVICE_PREFIX: test/probe isolation from the real entries ---

REAL_PREFIX = "ContosoReportingSuite/"


def test_service_names_default_to_the_real_ones(monkeypatch):
    monkeypatch.delenv(secrets.SERVICES_OVERRIDE_ENV, raising=False)
    assert secrets.SERVICES_OVERRIDE_ENV == "SUITE_KEYRING_SERVICE_PREFIX"
    assert secrets.service("support") == "ContosoReportingSuite/SupportPortal"
    assert secrets.service("reports") == "ContosoReportingSuite/ReportsPortal"


def test_the_prefix_override_changes_the_service_names(monkeypatch):
    monkeypatch.setenv(secrets.SERVICES_OVERRIDE_ENV, "Contoso-Test-1234")
    assert secrets.service("support") == "Contoso-Test-1234/SupportPortal"
    assert secrets.service("reports") == "Contoso-Test-1234/ReportsPortal"


def test_with_the_prefix_set_nothing_touches_the_real_service_names(vault, monkeypatch):
    """Every read, write and delete goes to the prefixed names; a real entry
    sitting in the vault is neither read, overwritten nor deleted."""
    real = ("ContosoReportingSuite/SupportPortal", "alice")
    vault.d[real] = "the-real-one"
    calls = []
    for name in ("get_password", "set_password", "delete_password"):
        orig = getattr(vault, name)
        def spy(s, u, *a, _orig=orig, _name=name):
            calls.append((_name, s))
            return _orig(s, u, *a)
        monkeypatch.setattr(vault, name, spy)
    monkeypatch.setenv(secrets.SERVICES_OVERRIDE_ENV, "Contoso-Test-1234")
    for portal in ("support", "reports"):
        assert secrets.load_password(portal, "alice") == ""
        assert secrets.save_password(portal, "alice", "probe")
        assert secrets.load_password(portal, "alice") == "probe"
        secrets.forget(portal, "alice")
    assert calls and all(not s.startswith(REAL_PREFIX) for _, s in calls), calls
    assert vault.d == {real: "the-real-one"}
