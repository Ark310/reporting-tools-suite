"""Shared fixtures for tests/suite and tests/apps (ruling R4)."""
import keyring
import pytest
from keyring.backend import KeyringBackend


class MemoryVault(KeyringBackend):
    priority = 1

    def __init__(self):
        self.d = {}

    def get_password(self, s, u):
        return self.d.get((s, u))

    def set_password(self, s, u, p):
        self.d[(s, u)] = p

    def delete_password(self, s, u):
        self.d.pop((s, u), None)


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def qtbot_like(qapp):
    return qapp


@pytest.fixture
def memory_vault():
    old = keyring.get_keyring()
    v = MemoryVault()
    keyring.set_keyring(v)
    try:
        yield v
    finally:
        keyring.set_keyring(old)


@pytest.fixture
def tmp_appdata(tmp_path, monkeypatch):
    for k in ("APPDATA", "LOCALAPPDATA", "USERPROFILE", "HOME"):
        monkeypatch.setenv(k, str(tmp_path))
    return tmp_path
