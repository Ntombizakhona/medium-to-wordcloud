"""Render a word cloud shaped like a cloud."""
import io
import zlib

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter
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
    mask = cloud_mask()
    wc = WordCloud(
        width=WIDTH,
        height=HEIGHT,
        mask=mask,
        background_color="white",
        contour_width=3,  # thin outline around the cloud shape
        contour_color="#bdbdbd",
        color_func=_color,
        regexp=r"[A-Za-z][A-Za-z'-]{2,}",  # words of 3+ letters; drops "e", "g" from "e.g."
        stopwords=STOPWORDS | EXTRA_STOPWORDS,
        max_words=200,
        collocations=False,
        random_state=42,
    ).generate(text)
    buf = io.BytesIO()
    _add_depth(wc.to_image(), mask).save(buf, format="PNG")
    return buf.getvalue()


PAD = 40  # room around the cloud for the shadow to spread into
SHADOW_DROP = 18  # how far the shadow sits below the cloud, in px


def _add_depth(img: Image.Image, mask: np.ndarray) -> Image.Image:
    """Give the flat cloud a 3D look: soft drop shadow plus a faint bottom shade."""
    # Silhouette of the cloud, widened slightly so the outline is included.
    inside = Image.fromarray(np.where(mask == 0, 255, 0).astype(np.uint8))
    inside = inside.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(1))

    # Darken the cloud gently toward the bottom so it reads as rounded.
    shade = Image.linear_gradient("L").resize((WIDTH, HEIGHT)).point(lambda v: 255 - int(v * 0.07))
    img = ImageChops.multiply(img.convert("RGB"), Image.merge("RGB", [shade] * 3))

    w, h = WIDTH + 2 * PAD, HEIGHT + 2 * PAD + SHADOW_DROP
    shadow = Image.new("L", (w, h), 0)
    shadow.paste(inside, (PAD, PAD + SHADOW_DROP))
    shadow = shadow.filter(ImageFilter.GaussianBlur(16)).point(lambda v: int(v * 0.35))

    canvas = Image.new("RGB", (w, h), "white")
    canvas.paste((0, 0, 0), (0, 0, w, h), shadow)
    canvas.paste(img, (PAD, PAD), inside)
    return canvas
