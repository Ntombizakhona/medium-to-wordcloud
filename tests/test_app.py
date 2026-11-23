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


def test_rate_limit(monkeypatch):
    monkeypatch.setattr(medium, "get_article", lambda url: ("T", "a b c " * 50))
    c = create_app().test_client()
    codes = [c.post("/api/cloud", json={"url": "x"}).status_code for _ in range(12)]
    assert codes[-1] == 429
