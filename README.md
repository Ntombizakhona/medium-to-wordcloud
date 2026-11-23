# Medium to Word Cloud

Paste a public Medium article URL and get a cloud-shaped word cloud of its text.

![Sample](docs/sample.png)

## How it works

1. The browser posts the URL to `POST /api/cloud`.
2. The server checks that the URL is an `https://*.medium.com` address that resolves to a public IP. It re-checks every redirect.
3. It downloads the page (5 MB cap, 10 s timeout) and extracts the article text.
4. The `wordcloud` library renders the words into a cloud-shaped mask and returns a PNG as a data URL.

Nothing is stored. There is no database and no disk writes.

## Run locally

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt pytest
.\.venv\Scripts\python -m flask --app app run --port 8000
```

Open http://127.0.0.1:8000. Run the tests with `python -m pytest`.

With Docker:

```
docker build -t medium-wordcloud .
docker run --rm -p 8000:8000 medium-wordcloud
```

## Security

- Only `https` URLs on `medium.com` and its subdomains are accepted. Credentials in the URL and custom ports are rejected.
- Hosts that resolve to private or loopback addresses are rejected, and redirects are validated hop by hop (SSRF protection).
- Strict Content-Security-Policy (no inline scripts or styles), HSTS, `nosniff`, no referrer.
- In-memory rate limit of 10 requests per minute per client IP. This is per process, so put a shared limiter (WAF or gateway) in front for multi-instance deployments.
- The container runs as a non-root user.
- Behind a proxy or load balancer, `request.remote_addr` is the proxy's address. Configure `ProxyFix` for your proxy before relying on the rate limit.

## Deploying

The app is a single container listening on port 8000 with a `/healthz` endpoint, so it runs on any container platform. On AWS, App Runner or ECS Fargate behind an Application Load Balancer both fit. TLS must terminate at the platform, because the app serves plain HTTP. Infrastructure code (Terraform) is not included yet.

## Limits

- Members-only (paywalled) articles return only the preview text.
- Medium can change its page markup or block automated requests. Extraction looks at the `<article>` element and its headings, paragraphs, list items and quotes.
- English stopwords only.

## Article

A write-up of the build is in [docs/article.md](docs/article.md).
