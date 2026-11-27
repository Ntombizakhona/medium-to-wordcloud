"""Safe fetching and text extraction for Medium articles.

Order of attempts for a URL:
1. The article page itself.
2. The author's or publication's public RSS feed, which Medium publishes for apps
   to read. It only holds the most recent posts (about 10).
If both fail, the API asks the visitor to paste the text instead.
"""
import ipaddress
import re
import socket
import xml.etree.ElementTree as ET
from urllib.parse import quote, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

MAX_BYTES = 5 * 1024 * 1024
TIMEOUT = 10
MAX_REDIRECTS = 3
MIN_WORDS = 30
MAX_PASTE_CHARS = 200_000
USER_AGENT = "Mozilla/5.0 (compatible; MediumWordCloud/1.0)"

NOISE_TAGS = ["script", "style", "nav", "footer", "aside", "button", "svg"]
TEXT_TAGS = ["h1", "h2", "h3", "h4", "p", "li", "blockquote"]
CONTENT_ENCODED = "{http://purl.org/rss/1.0/modules/content/}encoded"
# Medium post IDs are the 8-12 hex characters at the end of the URL slug.
POST_ID = re.compile(r"(?:^|-)([0-9a-f]{8,12})$")

PASTE_HINT = (
    "Couldn't read this article from Medium. It may be blocked for servers, members-only, "
    "or not one of the author's recent posts. Paste the article text below instead."
)


class MediumError(ValueError):
    """Raised for any user-correctable problem with the URL or article."""


class InvalidURL(MediumError):
    """The URL itself is not allowed, so trying another way won't help."""


class FetchFailed(MediumError):
    """The URL is fine but the text couldn't be fetched. Pasting the text will work."""


def validate_url(url: str) -> str:
    """Return the URL if it is an https Medium URL that resolves to public IPs."""
    if not isinstance(url, str) or len(url) > 2048:
        raise InvalidURL("Please provide a valid URL.")
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or parsed.username or parsed.password:
        raise InvalidURL("The URL must start with https://")
    if parsed.port not in (None, 443):
        raise InvalidURL("Custom ports are not allowed.")
    if host != "medium.com" and not host.endswith(".medium.com"):
        raise InvalidURL("Only medium.com article URLs are supported.")
    _assert_public(host)
    return parsed.geturl()


def _assert_public(host: str) -> None:
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise InvalidURL("Could not resolve that host.")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise InvalidURL("That host is not allowed.")


def fetch_html(url: str) -> str:
    """Fetch a Medium URL, re-validating every redirect hop and capping size."""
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
            raise FetchFailed("Could not reach Medium. Try again later.")
        with resp:
            if resp.is_redirect:
                try:
                    current = validate_url(urljoin(current, resp.headers.get("Location", "")))
                except InvalidURL:
                    raise FetchFailed("Medium redirected somewhere unexpected.")
                continue
            if resp.status_code != 200:
                raise FetchFailed(f"Medium returned status {resp.status_code}.")
            body = b""
            for chunk in resp.iter_content(65536):
                body += chunk
                if len(body) > MAX_BYTES:
                    raise FetchFailed("The page is too large.")
            return body.decode(resp.encoding or "utf-8", errors="replace")
    raise FetchFailed("Too many redirects.")


def _collect_text(root) -> str:
    parts = [el.get_text(" ", strip=True) for el in root.find_all(TEXT_TAGS)]
    return "\n".join(p for p in parts if p)


def _enough(text: str) -> bool:
    return len(text.split()) >= MIN_WORDS


def extract_article(html: str) -> tuple[str, str]:
    """Return (title, text) from a Medium article page."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(NOISE_TAGS):
        tag.decompose()
    root = soup.find("article") or soup
    h1 = root.find("h1")
    og = soup.find("meta", property="og:title")
    title = (h1.get_text(" ", strip=True) if h1 else "") or (og.get("content") if og else "") or "Untitled"
    text = _collect_text(root)
    if not _enough(text):
        raise FetchFailed("Could not find enough article text. The post may be paywalled or not an article.")
    return title.strip(), text


def article_id(url: str) -> str | None:
    """The post ID at the end of a Medium URL, e.g. 'a64152b37c35'."""
    last = urlparse(url).path.rstrip("/").rsplit("/", 1)[-1]
    match = POST_ID.search(last)
    return match.group(1) if match else None


def feed_url(url: str) -> str | None:
    """The RSS feed that should contain this post, or None if it can't be worked out."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    parts = [p for p in parsed.path.split("/") if p]
    if host in ("medium.com", "www.medium.com"):
        # medium.com/@author/post or medium.com/publication/post. medium.com/p/ID has no author.
        if len(parts) >= 2 and parts[0] != "p":
            return f"https://medium.com/feed/{quote(parts[0], safe='@')}"
        return None
    if host.endswith(".medium.com"):
        return f"https://{host}/feed"  # author.medium.com/post
    return None


def _from_feed(url: str) -> tuple[str, str]:
    feed, wanted = feed_url(url), article_id(url)
    if not feed or not wanted:
        raise FetchFailed(PASTE_HINT)
    try:
        channel = ET.fromstring(fetch_html(feed)).find("channel")
    except ET.ParseError:
        raise FetchFailed("Medium's feed could not be read.")
    for item in channel.findall("item") if channel is not None else []:
        ids = f"{item.findtext('guid') or ''} {item.findtext('link') or ''}"
        if wanted not in ids:
            continue
        html = item.findtext(CONTENT_ENCODED) or item.findtext("description") or ""
        text = _collect_text(BeautifulSoup(html, "html.parser"))
        if _enough(text):
            return (item.findtext("title") or "Untitled").strip(), text
        break
    raise FetchFailed(PASTE_HINT)


def get_article(url: str) -> tuple[str, str]:
    """Try the article page, then the RSS feed. Raise FetchFailed if both fail."""
    try:
        return extract_article(fetch_html(url))
    except FetchFailed:
        pass  # Blocked, paywalled or unreachable: try the feed.
    try:
        return _from_feed(url)
    except MediumError:
        raise FetchFailed(PASTE_HINT)


def pasted_text(text) -> str:
    """Validate text the visitor pasted in themselves."""
    if not isinstance(text, str) or not text.strip():
        raise MediumError("Paste some text first.")
    if len(text) > MAX_PASTE_CHARS:
        raise MediumError(f"That text is too long. Paste up to {MAX_PASTE_CHARS:,} characters.")
    if not _enough(text):
        raise MediumError(f"Paste at least {MIN_WORDS} words.")
    return text
