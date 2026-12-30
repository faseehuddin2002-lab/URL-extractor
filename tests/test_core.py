import pytest
from app.fetch import validate_url, InvalidURL, fetch_html, FetchError
from app.extract import extract

@pytest.mark.parametrize("bad", ["", "ftp://x.com", "http://", "javascript:alert(1)", "http://u:p@a.com", "nodots"])
def test_invalid(bad):
    with pytest.raises(InvalidURL):
        validate_url(bad)

def test_adds_scheme():
    assert validate_url("example.com/a#frag") == "https://example.com/a"

@pytest.mark.parametrize("u", ["http://127.0.0.1/", "http://localhost/", "http://169.254.169.254/latest", "http://10.0.0.1/", "http://[::1]/"])
def test_ssrf_blocked(u):
    with pytest.raises(InvalidURL):
        fetch_html(validate_url(u))

def test_extract():
    h = """<html lang=en><head><title> Hi  there </title><link rel="canonical" href="/c"><meta name=description content=d></head>
    <body><nav>menu</nav><article><h1>Head</h1><p>One two.</p><p>Three</p></article><script>x()</script></body></html>"""
    r = extract(h, "https://ex.com/p?x=1")
    assert r["title"] == "Hi there" and r["canonical_url"] == "https://ex.com/c"
    assert "menu" not in r["content"] and "x()" not in r["content"] and "One two." in r["content"]

def test_empty():
    assert extract("<html><body><script>a</script></body></html>", "https://e.com")["content"] == ""
