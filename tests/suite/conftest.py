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
