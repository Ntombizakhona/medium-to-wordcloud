import pytest

from app import create_app, medium, cloud

SAMPLE = "<html><body><article>" + "<p>" + "cloud computing makes deployment portable and simple " * 10 + "</p></article></body></html>"


@pytest.mark.parametrize("url", [
    "http://medium.com/x",
    "https://evil.com/medium.com",
    "https://medium.com.evil.com/x",
    "https://user:pw@medium.com/x",
    "https://127.0.0.1/x",
    "https://medium.com:8443/x",
    "",
])
def test_rejects_bad_urls(url):
    with pytest.raises(medium.MediumError):
        medium.validate_url(url)


def test_extract_article():
    _, text = medium.extract_article(SAMPLE)
    assert "cloud" in text


def test_extract_too_short():
    with pytest.raises(medium.MediumError):
        medium.extract_article("<article><p>hi</p></article>")


def test_render_png():
    assert cloud.render_png("alpha beta gamma " * 50)[:8] == b"\x89PNG\r\n\x1a\n"


def test_api(monkeypatch):
    monkeypatch.setattr(medium, "get_article", lambda url: ("T", "alpha beta gamma " * 50))
    c = create_app().test_client()
    r = c.post("/api/cloud", json={"url": "https://medium.com/x"})
    assert r.status_code == 200 and r.json["image"].startswith("data:image/png")
    assert "Content-Security-Policy" in r.headers


def test_api_error():
    c = create_app().test_client()
    r = c.post("/api/cloud", json={"url": "http://nope"})
    assert r.status_code == 400


def test_proxy_ip_only_trusted_when_configured(monkeypatch):
    monkeypatch.setattr(medium, "get_article", lambda url: ("T", "alpha beta gamma " * 50))
    spoof = lambda c, ip: c.post("/api/cloud", json={"url": "x"}, headers={"X-Forwarded-For": ip}).status_code

    # Default: the header is ignored, so changing it cannot dodge the limit.
    c = create_app().test_client()
    assert [spoof(c, f"1.1.1.{i}") for i in range(11)][-1] == 429

    # Behind one proxy: each forwarded IP gets its own limit.
    monkeypatch.setenv("TRUSTED_PROXIES", "1")
    c = create_app().test_client()
    assert all(spoof(c, f"1.1.1.{i}") == 200 for i in range(11))


def test_no_usable_words_returns_400(monkeypatch):
    monkeypatch.setattr(medium, "get_article", lambda url: ("T", "a b c " * 50))
    r = create_app().test_client().post("/api/cloud", json={"url": "x"})
    assert r.status_code == 400


ARTICLE = "https://karpathy.medium.com/software-2-0-a64152b37c35"
RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss xmlns:content="http://purl.org/rss/1.0/modules/content/" version="2.0"><channel>
<item><title>Other post</title><guid>https://medium.com/p/aaaaaaaaaaaa</guid>
<content:encoded><![CDATA[<p>nope</p>]]></content:encoded></item>
<item><title>Software 2.0</title>
<link>https://karpathy.medium.com/software-2-0-a64152b37c35?source=rss</link>
<guid isPermaLink="false">https://medium.com/p/a64152b37c35</guid>
<content:encoded><![CDATA[<h3>Intro</h3><p>""" + "neural networks replace handwritten code " * 10 + """</p>]]></content:encoded></item>
</channel></rss>"""


def _fetch_only(pages):
    """Fake fetch_html: return known pages, act blocked (403) for everything else."""
    def fetch(url):
        if url in pages:
            return pages[url]
        raise medium.FetchFailed("Medium returned status 403.")
    return fetch


@pytest.mark.parametrize("url,feed", [
    (ARTICLE, "https://karpathy.medium.com/feed"),
    ("https://medium.com/@karpathy/software-2-0-a64152b37c35", "https://medium.com/feed/@karpathy"),
    ("https://medium.com/towards-data-science/some-post-0123456789ab", "https://medium.com/feed/towards-data-science"),
    ("https://medium.com/p/a64152b37c35", None),
])
def test_feed_url(url, feed):
    assert medium.feed_url(url) == feed


def test_article_id():
    assert medium.article_id(ARTICLE) == "a64152b37c35"
    assert medium.article_id("https://medium.com/p/a64152b37c35/") == "a64152b37c35"
    assert medium.article_id("https://medium.com/@karpathy") is None


def test_falls_back_to_feed_when_page_blocked(monkeypatch):
    monkeypatch.setattr(medium, "fetch_html", _fetch_only({"https://karpathy.medium.com/feed": RSS}))
    title, text = medium.get_article(ARTICLE)
    assert title == "Software 2.0" and "neural" in text and "nope" not in text


def test_asks_for_paste_when_post_not_in_feed(monkeypatch):
    monkeypatch.setattr(medium, "fetch_html", _fetch_only({"https://karpathy.medium.com/feed": RSS}))
    with pytest.raises(medium.FetchFailed):
        medium.get_article("https://karpathy.medium.com/an-old-post-bbbbbbbbbbbb")


def test_invalid_url_does_not_try_the_feed(monkeypatch):
    calls = []

    def fetch(url):
        calls.append(url)
        raise medium.InvalidURL("Only medium.com article URLs are supported.")

    monkeypatch.setattr(medium, "fetch_html", fetch)
    with pytest.raises(medium.InvalidURL):
        medium.get_article("https://medium.com/@x/post-0123456789ab")
    assert len(calls) == 1


def test_api_offers_paste_when_blocked(monkeypatch):
    def blocked(url):
        raise medium.FetchFailed(medium.PASTE_HINT)

    monkeypatch.setattr(medium, "get_article", blocked)
    r = create_app().test_client().post("/api/cloud", json={"url": ARTICLE})
    assert r.status_code == 400 and r.json["can_paste"] is True


def test_api_bad_url_does_not_offer_paste():
    r = create_app().test_client().post("/api/cloud", json={"url": "http://nope"})
    assert r.status_code == 400 and "can_paste" not in r.json


def test_api_accepts_pasted_text():
    r = create_app().test_client().post("/api/cloud", json={"text": "alpha beta gamma delta " * 20})
    assert r.status_code == 200 and r.json["title"] == "Pasted text"


@pytest.mark.parametrize("body", [
    {"text": ""},
    {"text": "too short"},
    {"text": "word " * 50_000},  # 250,000 characters
    {"text": 123},
    [1, 2, 3],
])
def test_api_rejects_bad_input(body):
    r = create_app().test_client().post("/api/cloud", json=body)
    assert r.status_code == 400


def test_procfile_is_shell_safe():
    # Elastic Beanstalk runs the Procfile through /bin/sh; parentheses break it.
    from pathlib import Path
    import wsgi

    line = Path(__file__).resolve().parent.parent.joinpath("Procfile").read_text()
    assert "(" not in line and "wsgi:application" in line
    assert wsgi.application.test_client().get("/healthz").status_code == 200


def test_rate_limit(monkeypatch):
    monkeypatch.setattr(medium, "get_article", lambda url: ("T", "a b c " * 50))
    c = create_app().test_client()
    codes = [c.post("/api/cloud", json={"url": "x"}).status_code for _ in range(12)]
    assert codes[-1] == 429
