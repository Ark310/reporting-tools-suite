import incident_scraper.creds as creds

# Retargeted for the Contoso Reporting Suite: credentials come from the suite's
# settings store + the suite's Support-portal keyring entry, not a local JSON file,
# the KB scraper's ticket_settings.json, or the KB keyring service.

def _suite(username):
    from reporting_suite.settings import store
    d = store.load(); d["support_username"] = username; store.save(d)


def test_load_credentials_prefers_local_and_reads_keyring(memory_vault, tmp_appdata):
    from reporting_suite.settings import secrets
    _suite("abc")
    secrets.save_password("support", "abc", "secret14chars!")
    base, user, pw = creds.load_credentials()
    assert base == "https://portal.contoso.example"
    assert user == "abc"
    assert pw == "secret14chars!"

def test_load_credentials_raises_without_password(memory_vault, tmp_appdata):
    _suite("abc")
    try:
        creds.load_credentials()
        assert False, "expected RuntimeError"
    except RuntimeError:
        pass
