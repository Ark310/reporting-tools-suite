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
