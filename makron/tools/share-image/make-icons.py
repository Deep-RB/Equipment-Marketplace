# Makes favicon.ico, favicon-32.png and apple-touch-icon.png from logo-mark-dark.png.
#   python3 tools/share-image/make-icons.py web/public web/public
import sys
from PIL import Image, ImageDraw
pub = sys.argv[1]; out = sys.argv[2]
TEAL = (6, 78, 70, 255)
mark = Image.open(f"{pub}/logo-mark-dark.png").convert("RGBA")
print("mark", mark.size, mark.getbbox())
mark = mark.crop(mark.getbbox())

def tile(size, radius_frac, pad_frac):
    S = 1024  # draw large, then downscale for clean edges
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if radius_frac: d.rounded_rectangle([0, 0, S - 1, S - 1], radius=int(S * radius_frac), fill=TEAL)
    else: d.rectangle([0, 0, S, S], fill=TEAL)
    w = int(S * (1 - 2 * pad_frac)); h = int(w * mark.height / mark.width)
    m = mark.resize((w, h), Image.LANCZOS)
    im.alpha_composite(m, ((S - w) // 2, (S - h) // 2))
    return im.resize((size, size), Image.LANCZOS)

fav = tile(256, 0.22, 0.12)                      # browser tab: rounded tile, mark nearly edge to edge
fav.resize((32, 32), Image.LANCZOS).save(f"{out}/favicon-32.png", optimize=True)
fav.save(f"{out}/favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
tile(180, 0, 0.16).convert("RGB").save(f"{out}/apple-touch-icon.png", optimize=True)  # iOS rounds corners itself
prev = Image.new("RGBA", (420, 120), (255, 255, 255, 255))
x = 10
for s in (16, 32, 48, 64):
    prev.alpha_composite(fav.resize((s, s), Image.LANCZOS), (x, 30)); x += s + 20
dark = Image.new("RGBA", (420, 120), (53, 54, 58, 255))
x = 10
for s in (16, 32, 48, 64):
    dark.alpha_composite(fav.resize((s, s), Image.LANCZOS), (x, 30)); x += s + 20
both = Image.new("RGB", (420, 240)); both.paste(prev, (0, 0)); both.paste(dark, (0, 120))
both.save("/tmp/favicon-preview.png")  # contact sheet for a visual check; not shipped
