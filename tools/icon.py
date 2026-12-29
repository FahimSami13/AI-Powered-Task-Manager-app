"""Draws the app's icon and the picture shown while it opens: a tick inside the progress ring.

Run it only to change them:  python tools/icon.py
"""

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ASSETS = Path(__file__).resolve().parents[1] / "assets"
TOP, LOW, RING, TRACK, TICK = (22, 52, 68), (54, 122, 140), (255, 200, 61), (255, 255, 255, 46), (255, 255, 255)
FINE = 4  # drawn this much bigger, then made smaller, for smooth edges


def ground(size):
    """A soft slope from dark to light, the colours of the Misty hills background."""
    down = np.linspace(0, 1, size)[:, None] * .8 + np.linspace(0, 1, size)[None, :] * .2
    return Image.fromarray((np.array(TOP) + (np.array(LOW) - TOP) * down[..., None]).astype(np.uint8)).convert("RGBA")


def mark(size, part):
    """The ring and tick in the middle, taking up this part of the size."""
    s, r = size * FINE, size * FINE * part / 2
    c, wide = s / 2, r * .19
    art = Image.new("RGBA", (s, s))
    draw = ImageDraw.Draw(art)

    def dot(x, y, radius, color):
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=color)

    box = (c - r, c - r, c + r, c + r)
    draw.arc(box, 0, 360, TRACK, round(wide))
    draw.arc(box, -90, 180, RING, round(wide))
    for angle in (-90, 180):  # round ends
        a = np.radians(angle)
        dot(c + np.cos(a) * (r - wide / 2), c + np.sin(a) * (r - wide / 2), wide / 2, RING)
    points = [(c + r * x, c + r * y) for x, y in ((-.36, .04), (-.09, .31), (.40, -.24))]
    draw.line(points, TICK, round(r * .2), joint="curve")
    for x, y in points:
        dot(x, y, r * .1, TICK)
    shadow = Image.new("RGBA", art.size, (8, 26, 36, 0))
    shadow.putalpha(art.getchannel("A").point(lambda a: a * .45).filter(ImageFilter.GaussianBlur(r * .05)))
    under = Image.new("RGBA", art.size)
    under.paste(shadow, (0, round(r * .05)))
    return Image.alpha_composite(under, art).resize((size, size), Image.LANCZOS)


def main():
    rounded = Image.new("L", (512 * FINE, 512 * FINE))
    ImageDraw.Draw(rounded).rounded_rectangle((0, 0, 512 * FINE, 512 * FINE), 116 * FINE, fill=255)
    icon = Image.alpha_composite(ground(512), mark(512, .66))
    icon.putalpha(rounded.resize((512, 512), Image.LANCZOS))
    icon.save(ASSETS / "icon.png", optimize=True)
    # Newer phones cut the icon to their own shape and use only the middle two thirds
    ground(432).convert("RGB").save(ASSETS / "icon_back.png", optimize=True)
    mark(432, .46).save(ASSETS / "icon_front.png", optimize=True)
    Image.alpha_composite(Image.new("RGBA", (720, 720), (*TOP, 255)), mark(720, .42)).convert("RGB").save(ASSETS / "presplash.png", optimize=True)


if __name__ == "__main__":
    main()
