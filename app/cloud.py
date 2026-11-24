"""Render a word cloud shaped like a cloud."""
import io
import zlib

import numpy as np
from PIL import Image, ImageDraw
from wordcloud import STOPWORDS, WordCloud

WIDTH, HEIGHT = 1200, 760
EXTRA_STOPWORDS = {"s", "t", "re", "ve", "ll", "d", "m", "will", "one", "also", "even", "get", "like", "just", "can", "us"}


def cloud_mask() -> np.ndarray:
    """White = excluded, black = where words go. Draws a cloud silhouette."""
    img = Image.new("L", (WIDTH, HEIGHT), 255)
    d = ImageDraw.Draw(img)
    # (x0, y0, x1, y1) ellipses forming the puffs, plus a flat-ish base.
    for box in [
        (60, 330, 460, 700),
        (300, 120, 760, 600),
        (540, 40, 1010, 560),
        (800, 230, 1160, 700),
        (220, 400, 980, 720),
    ]:
        d.ellipse(box, fill=0)
    d.rounded_rectangle((200, 480, 1000, 720), radius=120, fill=0)
    return np.array(img)


# Monochrome shades on white. All are dark enough to read on the light background.
PALETTE = ["#000000", "#1a1a1a", "#333333", "#4d4d4d", "#666666"]


def _color(word, font_size, position, orientation, random_state=None, **kwargs):
    # Largest words are pure black; smaller ones get a stable grey by hash.
    if font_size >= 60:
        return PALETTE[0]
    return PALETTE[zlib.crc32(word.encode()) % len(PALETTE)]


def render_png(text: str) -> bytes:
    # Medium uses curly apostrophes; normalise so "don’t" matches the "don't" stopword.
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    wc = WordCloud(
        width=WIDTH,
        height=HEIGHT,
        mask=cloud_mask(),
        background_color="white",
        color_func=_color,
        regexp=r"[A-Za-z][A-Za-z'-]{2,}",  # words of 3+ letters; drops "e", "g" from "e.g."
        stopwords=STOPWORDS | EXTRA_STOPWORDS,
        max_words=200,
        collocations=False,
        random_state=42,
    ).generate(text)
    buf = io.BytesIO()
    wc.to_image().save(buf, format="PNG")
    return buf.getvalue()
