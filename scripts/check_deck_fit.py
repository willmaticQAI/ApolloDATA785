"""Approximate text-overflow check for a .pptx without rendering it.

For every text box, wraps its text with Arial metrics (wider than Calibri, so conservative) and compares the needed height
with the box height. Also flags shapes that leave the slide. Usage: python scripts/check_deck_fit.py deck.pptx
"""
import sys

from PIL import ImageFont
from pptx import Presentation
from pptx.util import Emu

FONT = "/System/Library/Fonts/Supplemental/Arial.ttf"
BOLD = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
cache = {}


def font(size, bold):
    k = (round(size * 4), bold)
    if k not in cache:
        cache[k] = ImageFont.truetype(BOLD if bold else FONT, int(size * 4))  # 4 px per pt for precision
    return cache[k]


def lines_needed(par, width_in):
    runs = [(r.text, (r.font.size.pt if r.font.size else 14), bool(r.font.bold)) for r in par.runs]
    if not runs:
        return 1, 14
    size = max(r[1] for r in runs)
    words = []
    for t, sz, b in runs:
        for w in t.replace("\n", " \n ").split(" "):
            words.append((w, sz, b))
    max_px = width_in * 72 * 4
    n, cur = 1, 0
    for w, sz, b in words:
        if w == "\n":
            n += 1; cur = 0; continue
        wpx = font(sz, b).getlength(w + " ")
        if cur + wpx > max_px and cur > 0:
            n += 1; cur = wpx
        else:
            cur += wpx
    return n, size


prs = Presentation(sys.argv[1])
SW, SH = Emu(prs.slide_width).inches, Emu(prs.slide_height).inches
bad = 0
for si, slide in enumerate(prs.slides, 1):
    for sh in slide.shapes:
        x, y, w, h = [Emu(v).inches for v in (sh.left, sh.top, sh.width, sh.height)]
        if x < -0.01 or y < -0.01 or x + w > SW + 0.01 or y + h > SH + 0.01:
            print(f"slide {si}: '{sh.name}' leaves the slide ({x:.2f},{y:.2f},{w:.2f},{h:.2f})"); bad += 1
        if sh.has_text_frame and sh.text_frame.text.strip():
            tf = sh.text_frame
            need = 0.0
            for par in tf.paragraphs:
                n, size = lines_needed(par, w - 0.02)
                need += n * size * 1.2 / 72
            if need > h + 0.05:
                print(f"slide {si}: text may overflow '{sh.text_frame.text[:45]!r}' needs {need:.2f}in, box {h:.2f}in"); bad += 1
print("issues:", bad)
