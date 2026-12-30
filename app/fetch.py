"""Safe page fetching: scheme/host validation, SSRF guard, timeouts, size cap."""
import ipaddress
import socket
from urllib.parse import urljoin, urlsplit

import httpx

MAX_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 5
TIMEOUT = httpx.Timeout(10.0, connect=5.0)
HEADERS = {"User-Agent": "URLContentExtractor/1.0", "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.1"}


class InvalidURL(ValueError):
    pass


class FetchError(Exception):
    def __init__(self, message, http_status=None):
        super().__init__(message)
        self.http_status = http_status


def validate_url(raw: str) -> str:
    raw = (raw or "").strip()
    if not raw or len(raw) > 2048:
        raise InvalidURL("URL is empty or too long (max 2048 characters).")
    if "://" not in raw:
        raw = "https://" + raw
    try:
        parts = urlsplit(raw)
        host, _ = parts.hostname, parts.port
    except ValueError:
        raise InvalidURL("URL is malformed.")
    if parts.scheme not in ("http", "https"):
        raise InvalidURL("Only http:// and https:// URLs are supported.")
    if not host or ("." not in host and ":" not in host and host != "localhost"):
        raise InvalidURL("URL must contain a valid host name.")
    if parts.username or parts.password:
        raise InvalidURL("URLs with embedded credentials are not allowed.")
    return parts._replace(fragment="").geturl()


def _assert_public(host: str, port: int):
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise FetchError("Host could not be resolved (DNS lookup failed).")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise InvalidURL("URL points to a private or internal address, which is blocked.")


def fetch_html(url: str):
    """Return (final_url, html_text, http_status, content_type). Raises InvalidURL/FetchError."""
    with httpx.Client(timeout=TIMEOUT, headers=HEADERS, follow_redirects=False) as client:
        current = url
        for _ in range(MAX_REDIRECTS + 1):
            p = urlsplit(current)
            _assert_public(p.hostname, p.port or (443 if p.scheme == "https" else 80))
            try:
                with client.stream("GET", current) as r:
                    if r.is_redirect and r.headers.get("location"):
                        current = validate_url(urljoin(current, r.headers["location"]))
                        continue
                    if r.status_code >= 400:
                        raise FetchError(f"Site responded with HTTP {r.status_code}.", r.status_code)
                    ctype = r.headers.get("content-type", "").split(";")[0].strip().lower()
                    if ctype and ctype not in ("text/html", "application/xhtml+xml", "text/plain"):
                        raise FetchError(f"Unsupported content type: {ctype}.", r.status_code)
                    buf = bytearray()
                    for chunk in r.iter_bytes():
                        buf += chunk
                        if len(buf) > MAX_BYTES:
                            raise FetchError("Page exceeds the 2 MB size limit.", r.status_code)
                    enc = r.encoding or "utf-8"
                    return current, bytes(buf).decode(enc, errors="replace"), r.status_code, ctype
            except httpx.TimeoutException:
                raise FetchError("The site timed out (no response within 10 seconds).")
            except httpx.TooManyRedirects:
                raise FetchError("Too many redirects.")
            except httpx.HTTPError as e:
                raise FetchError(f"Could not connect to the site ({type(e).__name__}).")
        raise FetchError("Too many redirects.")
