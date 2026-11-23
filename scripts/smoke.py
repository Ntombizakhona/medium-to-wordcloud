"""Call a running local server and save the resulting PNG: python scripts/smoke.py <medium-url>"""
import base64
import sys

import requests

url = sys.argv[1] if len(sys.argv) > 1 else "https://medium.com/@medium/about-medium-1c3c1f9b0b3f"
r = requests.post("http://127.0.0.1:8000/api/cloud", json={"url": url}, timeout=60)
print(r.status_code)
data = r.json()
if r.ok:
    print(data["title"])
    with open("docs/sample.png", "wb") as f:
        f.write(base64.b64decode(data["image"].split(",", 1)[1]))
else:
    print(data)
