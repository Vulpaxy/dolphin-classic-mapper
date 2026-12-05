"""Draws icon.ico for Dolphin Classic Mapper (run once; needs Pillow)."""
from pathlib import Path

from PIL import Image, ImageDraw

S = 1024  # draw big, scale down for smooth edges
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# Background tile: vertical blue gradient in a rounded square
grad = Image.new("RGBA", (S, S))
gd = ImageDraw.Draw(grad)
top, bot = (40, 120, 230), (18, 52, 140)
for y in range(S):
    t = y / (S - 1)
    gd.line([(0, y), (S, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(top, bot)) + (255,))
mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(mask).rounded_rectangle([40, 40, S - 40, S - 40], radius=200, fill=255)
img.paste(grad, (0, 0), mask)

# Controller body: a wide pill with two grips
body = (245, 247, 252)
shadow = (10, 30, 90, 110)
def pad(dr, off, col):
    ox, oy = off
    dr.rounded_rectangle([150 + ox, 330 + oy, 874 + ox, 640 + oy], radius=155, fill=col)
    dr.ellipse([170 + ox, 450 + oy, 420 + ox, 760 + oy], fill=col)
    dr.ellipse([604 + ox, 450 + oy, 854 + ox, 760 + oy], fill=col)
sh = Image.new("RGBA", (S, S), (0, 0, 0, 0))
pad(ImageDraw.Draw(sh), (0, 24), shadow)
img.alpha_composite(sh)
pad(d, (0, 0), body)

# D-pad
dc = (45, 52, 70)
cx, cy, w, l = 300, 470, 46, 92
d.rounded_rectangle([cx - w, cy - l, cx + w, cy + l], radius=14, fill=dc)
d.rounded_rectangle([cx - l, cy - w, cx + l, cy + w], radius=14, fill=dc)

# Face buttons in a diamond
bx, by, r, g = 724, 470, 40, 78
for (x, y), col in {(0, -g): (60, 200, 90), (g, 0): (235, 70, 70),
                    (0, g): (250, 190, 40), (-g, 0): (70, 140, 245)}.items():
    d.ellipse([bx + x - r, by + y - r, bx + x + r, by + y + r], fill=col)

# Sticks
for x in (420, 604):
    d.ellipse([x - 62, 560 - 62, x + 62, 560 + 62], fill=(200, 206, 220))
    d.ellipse([x - 44, 560 - 44, x + 44, 560 + 44], fill=dc)

# Plus / minus
d.rectangle([462, 404, 492, 416], fill=dc)
d.rectangle([532, 404, 562, 416], fill=dc)
d.rectangle([541, 395, 553, 425], fill=dc)

out = Path(__file__).with_name("icon.ico")
img.save(out, sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)])
img.resize((256, 256), Image.LANCZOS).save(out.with_suffix(".png"))
print(out)
