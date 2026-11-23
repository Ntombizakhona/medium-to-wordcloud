"""Safe fetching and text extraction for Medium articles."""
import ipaddress
import socket
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

MAX_BYTES = 5 * 1024 * 1024
TIMEOUT = 10
MAX_REDIRECTS = 3
USER_AGENT = "Mozilla/5.0 (compatible; MediumWordCloud/1.0)"


class MediumError(ValueError):
    """Raised for any user-correctable problem with the URL or article."""


def validate_url(url: str) -> str:
    """Return the URL if it is an https Medium URL that resolves to public IPs."""
    if not isinstance(url, str) or len(url) > 2048:
        raise MediumError("Please provide a valid URL.")
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or parsed.username or parsed.password:
        raise MediumError("The URL must start with https://")
    if parsed.port not in (None, 443):
        raise MediumError("Custom ports are not allowed.")
    if host != "medium.com" and not host.endswith(".medium.com"):
        raise MediumError("Only medium.com article URLs are supported.")
    _assert_public(host)
    return parsed.geturl()


def _assert_public(host: str) -> None:
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise MediumError("Could not resolve that host.")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise MediumError("That host is not allowed.")


def fetch_html(url: str) -> str:
    """Fetch the page, re-validating every redirect hop and capping size."""
    current = validate_url(url)
    for _ in range(MAX_REDIRECTS + 1):
        try:
            resp = requests.get(
                current,
                headers={"User-Agent": USER_AGENT},
                timeout=TIMEOUT,
                allow_redirects=False,
                stream=True,
            )
        except requests.RequestException:
            raise MediumError("Could not reach Medium. Try again later.")
        with resp:
            if resp.is_redirect:
                current = validate_url(urljoin(current, resp.headers.get("Location", "")))
                continue
            if resp.status_code != 200:
                raise MediumError(f"Medium returned status {resp.status_code}.")
            body = b""
            for chunk in resp.iter_content(65536):
                body += chunk
                if len(body) > MAX_BYTES:
                    raise MediumError("The page is too large.")
            return body.decode(resp.encoding or "utf-8", errors="replace")
    raise MediumError("Too many redirects.")


def extract_article(html: str) -> tuple[str, str]:
    """Return (title, text) from a Medium article page."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "aside", "button", "svg"]):
        tag.decompose()
    root = soup.find("article") or soup
    h1 = root.find("h1")
    og = soup.find("meta", property="og:title")
    title = (h1.get_text(" ", strip=True) if h1 else "") or (og.get("content") if og else "") or "Untitled"
    parts = [el.get_text(" ", strip=True) for el in root.find_all(["h1", "h2", "h3", "h4", "p", "li", "blockquote"])]
    text = "\n".join(p for p in parts if p)
    if len(text.split()) < 30:
        raise MediumError("Could not find enough article text. The post may be paywalled or not an article.")
    return title.strip(), text


def get_article(url: str) -> tuple[str, str]:
    return extract_article(fetch_html(url))
