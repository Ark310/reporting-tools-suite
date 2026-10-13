import pytest
from reporting_suite.settings.url_policy import check, UrlRejected

@pytest.mark.parametrize("url,out", [
    ("https://portal.contoso.example/", "https://portal.contoso.example"),
    ("https://portal.contoso.example", "https://portal.contoso.example"),
])
def test_support_ok(url, out): assert check("support", url) == out

@pytest.mark.parametrize("url", [
    "http://portal.contoso.example", "https://portal.contoso.example.evil.com",
    "https://evilportal.contoso.example", "https://user@portal.contoso.example", "javascript:alert(1)", "",
])
def test_support_rejected(url):
    with pytest.raises(UrlRejected): check("support", url)

@pytest.mark.parametrize("url", ["http://reports.contoso.example", "https://reports.contoso.example/"])
def test_reports_ok(url): assert check("reports", url).endswith("reports.contoso.example")

@pytest.mark.parametrize("url", ["http://reports.contoso.example.evil.io", "ftp://reports.contoso.example"])
def test_reports_rejected(url):
    with pytest.raises(UrlRejected): check("reports", url)

@pytest.mark.parametrize("portal,url", [
    ("support", "https://evil.com\.portal.contoso.example"),
    ("reports", "http://evil.com\.contoso.example"),
    ("support", "https://portal.contoso.example:99999"),
    ("support", "https://portal.contoso.example:abc"),
    ("support", "https://℀portal.contoso.example"),
    ("support", "https://sup portal.contoso.example"),
    ("support", "https://portal.contoso.example\t"),
    ("support", "https://portal.contoso.example."),
    ("support", "https://.portal.contoso.example"),
    ("support", "https://support..portal.contoso.example"),
])
def test_malformed_rejected_as_urlrejected(portal, url):
    with pytest.raises(UrlRejected):
        check(portal, url)

def test_rejection_message_does_not_echo_credentials():
    with pytest.raises(UrlRejected) as ei:
        check("support", "https://u:Secr3t@portal.contoso.example")
    assert "Secr3t" not in str(ei.value)
    assert "not an allowed" in str(ei.value).lower()
