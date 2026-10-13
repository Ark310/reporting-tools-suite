import threading
import time

from PySide6.QtCore import QCoreApplication


def _wait(cond, seconds=3):
    end = time.time() + seconds
    while not cond() and time.time() < end:
        QCoreApplication.processEvents()
        time.sleep(0.005)
    return cond()


def test_settings_save_writes_vault_not_file(memory_vault, tmp_appdata, qapp):
    from reporting_suite.settings.settings_tab import SettingsTab
    from reporting_suite.settings import store
    t = SettingsTab(); t.support.username.setText("alice"); t.support.password.setText("S3cret!")
    t.support.save()
    assert memory_vault.d[("ContosoReportingSuite/SupportPortal", "alice")] == "S3cret!"
    assert "S3cret!" not in store.settings_path().read_text("utf-8")
    assert t.support.password.text() == ""


def test_settings_rejects_foreign_url(memory_vault, tmp_appdata, qapp):
    from reporting_suite.settings.settings_tab import SettingsTab
    t = SettingsTab(); t.support.url.setText("https://evil.example.com")
    assert t.support.save() is False and "not an allowed" in t.support.error.text().lower()


def test_sections_fields_and_status_line(memory_vault, tmp_appdata, qapp):
    from PySide6.QtWidgets import QLineEdit
    from reporting_suite.settings.settings_tab import SettingsTab, has_credentials
    t = SettingsTab()
    assert t.support.title.text() == "Support portal" and t.reports.title.text() == "Reports portal"
    assert t.reports.password.echoMode() == QLineEdit.Password
    assert [b.text() for b in t.reports.buttons()] == ["Save", "Test sign-in", "Sign out of this session"]
    assert not has_credentials("reports")
    assert "Password saved in Windows Credential Manager" not in t.reports.status.text()
    t.reports.username.setText("rep"); t.reports.password.setText("Pw1")
    assert t.reports.save() is True
    assert has_credentials("reports")
    assert t.reports.status.text() == "Password saved in Windows Credential Manager"
    assert t.reports.password.text() == "" and t.reports.password.placeholderText() == "•••••••• saved"
    # A fresh tab (next launch) starts with an empty password field and the placeholder.
    t2 = SettingsTab()
    assert t2.reports.username.text() == "rep" and t2.reports.password.text() == ""
    assert t2.reports.password.placeholderText() == "•••••••• saved"


def test_save_needs_password_for_new_user(memory_vault, tmp_appdata, qapp):
    from reporting_suite.settings.settings_tab import SettingsTab
    t = SettingsTab(); t.support.username.setText("nopw")
    assert t.support.save() is False and t.support.error.text()


def test_changing_username_forgets_old_password(memory_vault, tmp_appdata, qapp):
    from reporting_suite.settings.settings_tab import SettingsTab
    t = SettingsTab(); t.support.username.setText("a1"); t.support.password.setText("p1"); t.support.save()
    t.support.username.setText("a2"); t.support.password.setText("p2"); t.support.save()
    assert ("ContosoReportingSuite/SupportPortal", "a1") not in memory_vault.d
    assert memory_vault.d[("ContosoReportingSuite/SupportPortal", "a2")] == "p2"


class FakeBroker:
    def __init__(self, result=None, exc=None):
        self.states, self.result, self.exc = {}, result, exc
        self.invalidated, self.threads = [], []

    def peek(self, p):
        return self.states.get(p)

    def invalidate(self, p, stale):
        if self.states.get(p) is stale:
            self.invalidated.append(p); del self.states[p]

    def get_state(self, p):
        self.threads.append(threading.current_thread())
        if self.exc:
            raise self.exc
        self.states[p] = self.result
        return self.result


def test_support_test_sign_in_runs_off_gui_thread(memory_vault, tmp_appdata, qapp):
    from reporting_suite.settings.settings_tab import SettingsTab
    b = FakeBroker(result={"cookies": []})
    old = {"old": 1}; b.states["support"] = old
    t = SettingsTab(broker=b)
    t.support.test_sign_in()
    assert _wait(lambda: "Signed in ✓" in t.support.result.text())
    assert b.invalidated == ["support"]
    assert b.threads and b.threads[0] is not threading.main_thread()


def test_support_test_sign_in_failure_is_friendly(memory_vault, tmp_appdata, qapp):
    from wtr.portal.login import LoginFailed
    from reporting_suite.settings.settings_tab import SettingsTab
    t = SettingsTab(broker=FakeBroker(exc=LoginFailed("bad sign-in for pw Hunter2xyz")))
    t.support.username.setText("al"); t.support.password.setText("Hunter2xyz")
    t.support.test_sign_in()
    assert _wait(lambda: t.support.error.text() != "")
    assert "Hunter2xyz" not in t.support.error.text()
    assert t.support.password.text() == ""


def test_friendly_messages(qapp):
    from reporting_suite.auth.broker import SignInCancelled
    from reporting_suite.auth.portals import CredentialsMissing
    from reporting_suite.settings.settings_tab import friendly_error
    from reporting_suite.settings.url_policy import UrlRejected
    assert "Save" in friendly_error(CredentialsMissing("x"), "")
    assert "cancel" in friendly_error(SignInCancelled("x"), "").lower()
    assert "not an allowed" in friendly_error(UrlRejected("Not an allowed support portal address."), "").lower()
    assert "secretpw" not in friendly_error(RuntimeError("boom secretpw"), "secretpw")
    assert "secretpw" not in friendly_error(RuntimeError("secretpw"), "")


def test_sign_out_invalidates_broker(memory_vault, tmp_appdata, qapp):
    from reporting_suite.settings.settings_tab import SettingsTab
    b = FakeBroker(); st = {"s": 1}; b.states["reports"] = st
    t = SettingsTab(broker=b)
    t.reports.sign_out()      # off the GUI thread: invalidate can wait on a sign-in lock
    assert _wait(lambda: "Signed out" in t.reports.result.text())
    assert b.invalidated == ["reports"]


def test_app_sections_and_import_area(memory_vault, tmp_appdata, qapp):
    from PySide6.QtWidgets import QLabel
    from reporting_suite.settings.settings_tab import SettingsTab
    t = SettingsTab()
    assert t.import_button.text().startswith("Import sign-in from the old separate apps")
    w = QLabel("rmx options")
    t.add_app_section("Resource Matrix", w)
    assert t.app_sections["Resource Matrix"].isAncestorOf(w)


def test_import_requires_confirmation(memory_vault, tmp_appdata, qapp):
    memory_vault.d[("ContosoResourceMatrix", "portal-username")] = "bob"
    memory_vault.d[("ContosoResourceMatrix", "bob")] = "pw"
    from reporting_suite.settings.settings_tab import SettingsTab
    t = SettingsTab()
    shown = []
    t.run_import(confirm=lambda items: shown.append(items) or [])   # user declines
    assert ("ContosoReportingSuite/SupportPortal", "bob") not in memory_vault.d
    assert shown and shown[0][0].username == "bob"
    t.run_import(confirm=lambda items: items)
    assert memory_vault.d[("ContosoReportingSuite/SupportPortal", "bob")] == "pw"
    assert t.support.username.text() == "bob"
    assert t.support.status.text() == "Password saved in Windows Credential Manager"


def test_import_confirm_text_shows_usernames_not_passwords(memory_vault, tmp_appdata, qapp):
    memory_vault.d[("ContosoResourceMatrix", "portal-username")] = "bob"
    memory_vault.d[("ContosoResourceMatrix", "bob")] = "TopSecretPw"
    from reporting_suite.settings import migrate
    from reporting_suite.settings.settings_tab import ImportDialog
    d = ImportDialog(migrate.find_legacy())
    text = " ".join(c.text() for c in d.checks)
    assert "bob" in text and "TopSecretPw" not in text
    assert [l.username for l in d.selected()] == ["bob"]


def test_welcome_banner(memory_vault, tmp_appdata, qapp):
    from reporting_suite.settings.settings_tab import SettingsTab
    t = SettingsTab()
    assert t.banner.isHidden()
    t.show_welcome("Settings file was unreadable and was set aside (ValueError).")
    assert not t.banner.isHidden()
    assert t.banner_title.text() == "Welcome — set up sign-in"
    assert "unreadable" in t.banner_error.text()


def test_banner_hides_after_save(memory_vault, tmp_appdata, qapp):
    from reporting_suite.settings.settings_tab import SettingsTab
    t = SettingsTab(); t.show_welcome()
    t.support.username.setText("u"); t.support.password.setText("p")
    assert t.support.save() and t.banner.isHidden()
