"""Regenerate docs/sample.png as a word cloud of docs/article.md itself.

Run from the project root: python scripts/make_sample.py
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import cloud  # noqa: E402

text = Path("docs/article.md").read_text(encoding="utf-8")
text = re.sub(r"```.*?```", " ", text, flags=re.S)  # code blocks (commands, file tree)
text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)  # images
text = re.sub(r"\]\([^)]*\)", "]", text)  # keep link text, drop URLs
text = re.sub(r"`[^`]*`", " ", text)  # inline code like `aws-elasticbeanstalk-ec2-role`
Path("docs/sample.png").write_bytes(cloud.render_png(text))
print("wrote docs/sample.png")
