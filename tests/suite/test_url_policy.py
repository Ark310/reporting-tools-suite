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
