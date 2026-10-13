import os
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

def pytest_configure(config):
    config.addinivalue_line("markers", "gui: constructs Qt widgets (offscreen)")

def pytest_collection_modifyitems(config, items):
    if os.environ.get("RUN_LIVE") == "1":
        return
    skip_live = pytest.mark.skip(reason="live test; set RUN_LIVE=1 to run")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip_live)

@pytest.fixture(scope="session")
def qapp():
    try:
        from PySide6.QtWidgets import QApplication
    except Exception:
        pytest.skip("PySide6 not available")
    app = QApplication.instance() or QApplication([])
    yield app
