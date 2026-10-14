import html
import json
import logging

import pytest

from reporting_suite.security.redact import redact


def test_redact_url_encoded():
    s = "p@ss w&rd%"
    msg = f"raw={s} url=p%40ss%20w%26rd%25 plus=p%40ss+w%26rd%25"
    out = redact(msg, s)
    assert s not in out and "p%40ss" not in out


def test_redact_empty_secret_noop():
    assert redact("hello", "") == "hello"


@pytest.mark.parametrize("secret", ["p@ss w&rd%", "a<b>\"c'd", "pässwörd✓", "tab\there\\x"])
def test_every_form_is_masked(secret):
    from urllib.parse import quote, quote_plus
    forms = [secret, quote(secret), quote(secret, safe=""), quote_plus(secret),
             html.escape(secret), html.escape(secret, quote=False),
             json.dumps(secret)[1:-1], json.dumps(secret, ensure_ascii=False)[1:-1]]
    msg = " | ".join(f"<{f}>" for f in forms)
    out = redact(msg, secret)
    for f in forms:
        assert f not in out
    assert out.count("***") >= len(set(forms))


def test_lowercase_percent_hex_is_masked():
    s = "p@ss/w"
    out = redact("a=p%40ss%2fw b=P%40ss%2Fw c=p%40ss%2Fw", s)
    assert "p%40ss%2fw" not in out and "p%40ss%2Fw" not in out
    assert "P%40ss%2Fw" in out                  # literal letters still match exactly


def test_apostrophe_html_variants_are_masked():
    s = "it's-pw1"
    out = redact("x=it&#39;s-pw1 y=it&apos;s-pw1 z=it&#x27;s-pw1", s)
    assert "s-pw1" not in out and out.count("***") == 3


def test_short_secret_only_masked_as_whole_text():
    assert redact("abc", "abc") == "***"
    assert redact("the abc of it", "abc") == "the abc of it"


def test_text_without_secret_unchanged():
    assert redact("nothing to see", "dummy-pass-22") == "nothing to see"


def test_rd_redact_masks_more_and_keeps_short_raw():
    from report_downloader.worker import _redact
    assert _redact("x ab y", "ab") == "x *** y"          # original raw replace kept
    out = _redact("u=p%40ss%20w%26rd%25 raw=p@ss w&rd%", "p@ss w&rd%")
    assert "p%40ss" not in out and "p@ss" not in out
    assert _redact("hello", "") == "hello"


# ---- log filter ----------------------------------------------------------------

def _record(msg, *args, exc_info=None):
    return logging.LogRecord("t", logging.INFO, __file__, 1, msg, args, exc_info)


def test_filter_masks_message_args_and_traceback():
    from reporting_suite.security.logs import RedactFilter
    f = RedactFilter(lambda: ("dummy-pass!pw",))
    r = _record("login %s failed for %s", "dummy-pass%21pw", "alice")
    assert f.filter(r) is True
    assert "dummy-pass" not in r.getMessage() and "alice" in r.getMessage()
    try:
        raise RuntimeError("fill('dummy-pass!pw') failed")
    except RuntimeError:
        import sys
        r = _record("boom", exc_info=sys.exc_info())
    f.filter(r)
    assert "dummy-pass" not in r.exc_text


def test_filter_never_drops_and_survives_bad_source():
    from reporting_suite.security.logs import RedactFilter
    def bad():
        raise RuntimeError("vault locked")
    r = _record("hello")
    assert RedactFilter(bad).filter(r) is True and r.getMessage() == "hello"


def test_secrets_loaded_lazily_cached_and_invalidated(memory_vault, tmp_appdata, monkeypatch):
    from reporting_suite.security import logs
    from reporting_suite.settings import secrets, store
    logs.invalidate()
    calls = []
    real = secrets.load_password
    monkeypatch.setattr(secrets, "load_password",
                        lambda p, u: calls.append(p) or real(p, u))
    store.save({**store.DEFAULTS, "support_username": "alice"})
    memory_vault.set_password(secrets.SERVICES["support"], "alice", "firstPW1")
    logs.invalidate()
    assert calls == []                                  # nothing read until a record needs it
    f = logs.RedactFilter()
    for _ in range(5):
        r = _record("pw firstPW1")
        f.filter(r)
        assert "firstPW1" not in r.getMessage()
    assert calls == ["support"]                         # one vault read, then the cache
    secrets.save_password("support", "alice", "secondPW2")   # Settings save invalidates
    r = _record("pw secondPW2")
    f.filter(r)
    assert "secondPW2" not in r.getMessage()
    assert calls == ["support", "support"]
    logs.invalidate()


def test_install_writes_masked_file(memory_vault, tmp_appdata):
    from reporting_suite.security import logs
    from reporting_suite.settings import secrets, store
    store.save({**store.DEFAULTS, "reports_username": "bob"})
    secrets.save_password("reports", "bob", "reportsPW9")
    h = logs.install()
    try:
        assert logs.log_dir() == tmp_appdata / "Contoso Reporting Suite" / "logs"
        logging.getLogger("reporting_suite.test").warning("leak reportsPW9 here")
        h.flush()
        text = (logs.log_dir() / logs.LOG_NAME).read_text("utf-8")
        assert "leak *** here" in text and "reportsPW9" not in text
        assert h.maxBytes == 2 * 1024 * 1024 and h.backupCount == 4
        assert logs.install() is h                      # idempotent
    finally:
        logs.uninstall()
        logs.invalidate()
