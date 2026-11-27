# Medium to Word Cloud

Paste a public Medium article URL and get a cloud-shaped word cloud of its text.

📖 **Step-by-step guide:** [Build a Word Cloud Generator and Deploy It to AWS from GitHub](https://builder.aws.com/content/3Mg6Lh7AyXtD4emLATj4GDYbMO2/build-a-word-cloud-generator-and-deploy-it-to-aws-from-github) on AWS Builder Center.

## How it works

1. The browser posts the URL to `POST /api/cloud`.
2. The server checks that the URL is an `https://*.medium.com` address that resolves to a public IP. It re-checks every redirect.
3. It downloads the page (5 MB cap, 10 s timeout) and extracts the article text. If Medium refuses the page, it tries the RSS feed, then asks the visitor to paste the text.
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
- Behind proxies, set the `TRUSTED_PROXIES` environment variable to the number of proxies in front of the app. The app then reads the client IP from `X-Forwarded-For`. The default is `0`, which ignores the header so clients can't spoof their IP.

## Deploying

**AWS Elastic Beanstalk, deployed from GitHub with CodePipeline.** `Procfile` starts Gunicorn, and `.ebextensions/options.config` sets the `/healthz` health check and `TRUSTED_PROXIES=1` for nginx on a single-instance environment. Use `2` if you add a load balancer. The [step-by-step guide](https://builder.aws.com/content/3Mg6Lh7AyXtD4emLATj4GDYbMO2/build-a-word-cloud-generator-and-deploy-it-to-aws-from-github) walks through the console setup.

**Anywhere else.** The `Dockerfile` builds a container that listens on port 8000, so it runs on any container platform. TLS must terminate at the platform, because the app serves plain HTTP.

## Limits

- Medium refuses many requests from cloud servers (HTTP 403). When the article page is refused, the app reads the author's or publication's public RSS feed (`medium.com/feed/@author`), which only holds the most recent posts (about 10). If the post isn't there, the page offers a box to paste the article text.
- Members-only (paywalled) articles return only the preview text.
- Medium can change its page markup or block automated requests. Extraction looks at the `<article>` element and its headings, paragraphs, list items and quotes.
- English stopwords only.
