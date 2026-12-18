"""The pictures: the scan in blue, the text set in the book's type in red, one over the other.
Where they agree they make black; any colour left is a difference.

Taken from the Bonitz overlay page (bonitz-text, `bonitz_pipeline/overlay_review.py`).
"""
from __future__ import annotations

import html
import re
from pathlib import Path

import numpy as np

from . import typefit as tf


def laid_over(ink, type_, other=None):
    """The scan in blue and the text in red (each 0 to 1, 1 = ink).  `other` is the ink of the lines
    above and below that reaches into this strip: drawn grey, not taken away.  Nothing here marks
    where a difference is."""
    a, b = (np.clip((x[..., None] - .08) / .8, 0, 1) for x in (ink, type_))
    grey = 1 if other is None else 1 - .3 * np.clip(other[..., None], 0, 1)
    return grey * (1 - a * (1 - np.array([0, .35, 1.]))) * (1 - b * (1 - np.array([1., .05, .05])))


def line_images(l: dict, ty: tf.Type) -> dict[str, np.ndarray]:
    """The ink, the type, and the two together, as RGB arrays (0 to 1) of one size."""
    lo, hi = l.get('edge', (tf.PAD, l['P'].shape[1] - tf.PAD))
    cut = slice(max(0, lo - 20), min(l['P'].shape[1], hi + 20))
    a = l['P'][tf.EDGE:-tf.EDGE, cut]
    b = np.clip(tf.render(l, ty.T)[tf.EDGE:-tf.EDGE, cut], 0, 1)
    own = tf._own(l)[tf.EDGE:-tf.EDGE, cut]
    grey = lambda x: np.repeat((1 - x)[..., None], 3, 2)
    return {'ink': grey(a), 'type': grey(b), 'both': laid_over(own, b, a - own)}


def save(im: np.ndarray, path: Path) -> None:
    from PIL import Image
    Image.fromarray(np.uint8(255 * np.clip(im, 0, 1))).save(path)


def sheet(ty: tf.Type, path: Path, per: int = 14) -> None:
    """Every learned sort, with its name and how many samples it was learned from: look at this
    before trusting the type."""
    from PIL import Image, ImageDraw, ImageFont
    order = sorted(range(len(ty.sorts)), key=lambda k: (ty.sorts[k].lower(), ty.sorts[k]))
    w, h = tf.W, tf.H + 20
    im = Image.new('L', (per * w, max(1, -(-len(order) // per)) * h), 255)
    d, font = ImageDraw.Draw(im), ImageFont.load_default(13)
    for n, k in enumerate(order):
        x, y = n % per * w, n // per * h
        im.paste(Image.fromarray(np.uint8(255 * (1 - np.clip(ty.T[k], 0, 1)))), (x, y))
        d.text((x + 4, y + tf.H + 2), f'{ty.sorts[k]}  {int(ty.count[k])}', font=font,
               fill=0 if ty.count[k] >= tf.MIN_CHECK else 150)
        d.rectangle((x, y, x + w - 1, y + h - 1), outline=215)
    im.save(path)


PAGE = '''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
body{{font:16px/1.5 Georgia,serif;margin:0 auto;max-width:1400px;padding:1rem;color:#111;background:#fafaf7}}
header{{position:sticky;top:0;background:#fafaf7;padding:.5rem 0;border-bottom:1px solid #ccc;z-index:1}}
.key b.scan{{color:#1a5ae0}} .key b.ours{{color:#d01010}}
.line{{margin:1.2rem 0;padding-bottom:.8rem;border-bottom:1px solid #e4e4e4}}
.id{{font:12px monospace;color:#777}}
.pic{{overflow-x:auto}} .pic img{{display:block;max-width:none;height:{height}px}}
.pic img.alt{{display:none}} body.flip .pic img.both{{display:none}} body.flip .pic img.alt{{display:block}}
.text{{font:18px/1.4 Georgia,serif;margin:.3rem 0}}
.flags{{font:13px monospace;color:#a33}} .flags:empty{{display:none}}
button{{font:14px Georgia,serif;padding:.3rem .7rem}}
</style></head><body>
<header><b>{title}</b> · <span class="key"><b class="scan">blue</b> = scan, <b class="ours">red</b> = text, black = match.
Any colour left is a difference.</span> <button onclick="document.body.classList.toggle('flip')">scan alone (o)</button>
{flagnote}</header>
{body}
<script>
document.addEventListener('keydown', e => {{
  if (e.key === 'o') document.body.classList.toggle('flip');
  if (e.key === ' ' && !e.repeat) {{ document.body.classList.add('flip'); e.preventDefault(); }}
}});
document.addEventListener('keyup', e => {{ if (e.key === ' ') document.body.classList.remove('flip'); }});
</script></body></html>
'''


def page(columns: list[tuple[list[dict], tf.Type]], out: Path, title: str, show_flags: bool = False,
         flags=None) -> Path:
    """One HTML page, a card a line: the overlay, then the text.  Hold space (or press o) for the scan
    alone.  With `show_flags`, each card lists the program's own flags beneath it; leave them off
    while a person reads, so the two readings stay independent."""
    out.mkdir(parents=True, exist_ok=True)
    (out / 'img').mkdir(exist_ok=True)
    cards = []
    for col, here in columns:
        for l in col:
            stem = re.sub(r'[^\w.-]', '_', f"{l.get('page', '')}-{l['id']}".strip('-'))   # Windows refuses : ? * and the like
            ims = line_images(l, here)
            save(ims['both'], out / 'img' / f'{stem}-both.png')
            save(ims['ink'], out / 'img' / f'{stem}-ink.png')
            F = ''
            if show_flags and flags is not None:
                F = '; '.join(f"{f['kind']} {f['has']}" + (f"→{f['fits']}" if f['fits'] else '') for f in flags(l, here))
            cards.append(f'<div class="line"><div class="id">{html.escape(stem)}</div>'
                         f'<div class="pic"><img class="both" src="img/{stem}-both.png" alt="">'
                         f'<img class="alt" src="img/{stem}-ink.png" alt=""></div>'
                         f'<div class="text">{html.escape(l["text"])}</div><div class="flags">{html.escape(F)}</div></div>')
    note = 'The program\'s own flags are listed under each line.' if show_flags else ''
    path = out / 'index.html'
    path.write_text(PAGE.format(title=html.escape(title), body='\n'.join(cards), height=tf.H,
                                flagnote=note), encoding='utf-8')
    return path
