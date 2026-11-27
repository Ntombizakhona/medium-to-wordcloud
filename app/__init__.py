import base64
import os
import threading
import time
from collections import defaultdict, deque

from flask import Flask, jsonify, render_template, request
from werkzeug.middleware.proxy_fix import ProxyFix

from . import cloud, medium

RATE_LIMIT = 10  # requests
RATE_WINDOW = 60  # seconds


def create_app() -> Flask:
    app = Flask(__name__)
    # Room for pasted article text (up to 200,000 characters, at most 4 bytes each).
    app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024

    # Number of reverse proxies in front of the app (nginx on Elastic Beanstalk = 1).
    # Only then is X-Forwarded-For trusted for the client IP. Default 0: never trust it.
    proxies = int(os.environ.get("TRUSTED_PROXIES", "0"))
    if proxies > 0:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=proxies, x_proto=proxies)

    hits: dict[str, deque] = defaultdict(deque)
    lock = threading.Lock()

    def limited(ip: str) -> bool:
        now = time.monotonic()
        with lock:
            q = hits[ip]
            while q and now - q[0] > RATE_WINDOW:
                q.popleft()
            if len(q) >= RATE_LIMIT:
                return True
            q.append(now)
            return False

    @app.after_request
    def security_headers(resp):
        resp.headers["Content-Security-Policy"] = (
            "default-src 'none'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; base-uri 'none'; "
            "form-action 'none'; frame-ancestors 'none'"
        )
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        resp.headers["Cache-Control"] = "no-store" if request.path.startswith("/api") else resp.headers.get("Cache-Control", "")
        return resp

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/healthz")
    def healthz():
        return {"status": "ok"}

    @app.post("/api/cloud")
    def make_cloud():
        if limited(request.remote_addr or "unknown"):
            return jsonify(error="Too many requests. Please wait a minute."), 429
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            data = {}
        try:
            if "text" in data:
                title, text = "Pasted text", medium.pasted_text(data["text"])
            else:
                title, text = medium.get_article(data.get("url", ""))
        except medium.FetchFailed as e:
            # The link is fine but Medium wouldn't give us the text: offer the paste box.
            return jsonify(error=str(e), can_paste=True), 400
        except medium.MediumError as e:
            return jsonify(error=str(e)), 400
        try:
            png = cloud.render_png(text)
        except ValueError:  # wordcloud raises this when no words survive filtering
            return jsonify(error="The article has no usable words for a cloud."), 400
        return jsonify(title=title, image="data:image/png;base64," + base64.b64encode(png).decode())

    return app
