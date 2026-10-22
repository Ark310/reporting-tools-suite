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
    """Adapters wrap export_pdf / write_pdf / the WTR workbook writer at mount; put the
    originals back after each test so wrappers never stack or leak across tests."""
    import sys
    targets = [("rmx.gui.pdf_export", "export_pdf"), ("wtr.report.pdf_writer", "write_pdf"),
               ("wtr.report.excel_writer", "write_workbook")]
    saved = []
    for mod, name in targets:
        m = sys.modules.get(mod)
        if m is not None:
            saved.append((m, name, getattr(m, name)))
    yield
    for mod, name in targets:
        m = sys.modules.get(mod)
        if m is not None and not any(m is s[0] and name == s[1] for s in saved):
            saved.append((m, name, None))
    for m, name, original in saved:
        if original is not None:
            wrapped = getattr(m, name)
            setattr(m, name, getattr(original, "_suite_original", original)
                    if getattr(original, "_suite_wrapped", False) else original)
