"""tests/suite fixtures.

Qt widgets left in reference cycles by earlier tests must be collected on the GUI
(main) thread. If the cyclic collector happens to run on a worker thread (an
asyncio.to_thread executor, a home-refresh thread) it destroys them there, and Qt
answers with an access violation that kills the whole run. That was an
order- and timing-dependent crash. Collecting before each test keeps the
collector's work on the main thread.
"""
import gc

import pytest


@pytest.fixture(autouse=True)
def _collect_on_main_thread():
    gc.collect()
    yield


@pytest.fixture(autouse=True)
def _restore_adapter_wrappers():
    """Adapters wrap export_pdf / write_pdf / build_context / build_report at mount; unwrap them after each test so
    wrappers never stack or leak. Modules first imported during the test are covered
    too: whatever wrapper is found is replaced by its recorded original."""
    import sys
    targets = [("rmx.gui.pdf_export", "export_pdf"), ("wtr.report.pdf_writer", "write_pdf"),
               ("incident_scraper.report_build", "build_context"),
               ("incident_scraper.gui.worker", "build_report")]
    before = {}
    for mod, name in targets:
        m = sys.modules.get(mod)
        if m is not None:
            before[mod] = getattr(m, name)
    yield
    for mod, name in targets:
        m = sys.modules.get(mod)
        if m is None:
            continue
        if mod in before:
            setattr(m, name, before[mod])
        else:
            current = getattr(m, name)
            while getattr(current, "_suite_wrapped", False):
                current = current._suite_original
            setattr(m, name, current)
