"""Draws the app icon, the layers from the Smart tab. Needs Pillow. Run it only to change the icon."""
import math
import os

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
LAYERS = [("#1d7a66", .30), ("#4d9786", .12), ("#c98a26", .18), ("#b0730f", .09), ("#5d618f", .31)]


def draw(size=1024, smooth=4):
    s = size * smooth
    inset, left = s * .1, s * .1
    side = s - 2 * inset
    art = Image.new("RGBA", (s, s))
    pen = ImageDraw.Draw(art)
    top = inset
    for i, (color, share) in enumerate(LAYERS):
        edge = [(left + side * x / 200, top + (0 if i == 0 else side * .022 * math.sin(i * 2.4 + x / 200 * 4.6))) for x in range(201)]
        pen.polygon(edge + [(left + side, inset + side), (left, inset + side)], fill=color)
        top += side * share
    mask = Image.new("L", (s, s))
    ImageDraw.Draw(mask).rounded_rectangle((inset, inset, inset + side, inset + side), side * .225, fill=255)
    icon = Image.new("RGBA", (s, s))
    icon.paste(art, mask=mask)
    return icon.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    icon = draw()
    icon.resize((256, 256), Image.LANCZOS).save(os.path.join(HERE, "..", "docs", "icon.png"))
    icon.save(os.path.join(HERE, "icon.icns"))
