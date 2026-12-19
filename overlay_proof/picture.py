"""The pictures: the scan in blue, the transcription set in the book's type in red, one over the other.
Where they agree they make black; any colour left is a difference.

Taken from the Bonitz overlay page (bonitz-text, `bonitz_pipeline/overlay_review.py`).
"""
from __future__ import annotations

import html
from pathlib import Path

import numpy as np

from . import typefit as tf


def laid_over(ink, type_, other=None):
    """The scan in blue and the transcription in red (each 0 to 1, 1 = ink).  `other` is the ink of the lines
    above and below that reaches into this strip: drawn grey, not taken away.  Nothing here marks
    where a difference is."""
    a, b = (np.clip((x[..., None] - .08) / .8, 0, 1) for x in (ink, type_))
    grey = 1 if other is None else 1 - .3 * np.clip(other[..., None], 0, 1)
    return grey * (1 - a * (1 - np.array([0, .35, 1.]))) * (1 - b * (1 - np.array([1., .05, .05])))


YELLOW = np.array([1., .93, .55])


def unlearned(l: dict) -> list[int]:
    """The letters of the line the type has no picture of, because the pages it learned from never
    had them.  A letter seen fewer than MIN_CHECK times is drawn, so the reader can judge it by eye,
    and is left out."""
    return [i for i, k in enumerate(l['k']) if k < 0]


def line_images(l: dict, ty: tf.Type) -> dict[str, np.ndarray]:
    """The ink, the type, and the two together, as RGB arrays (0 to 1) of one size.  In the two
    together, a yellow band lies behind each letter the type has no picture of, so its blue is not
    taken for an error."""
    lo, hi = tf.span(l, (tf.PAD, l['P'].shape[1] - tf.PAD))
    cut = slice(max(0, lo - 20), min(l['P'].shape[1], hi + 20))
    a = l['P'][tf.EDGE:-tf.EDGE, cut]
    b = np.clip(tf.render(l, ty.T)[tf.EDGE:-tf.EDGE, cut], 0, 1)
    own = tf._own(l)[tf.EDGE:-tf.EDGE, cut]
    grey = lambda x: np.repeat((1 - x)[..., None], 3, 2)
    both = laid_over(own, b, a - own)
    both[:, bands(np.asarray(l['xi']) - cut.start, l['k'], l['gap'], ty.T, both.shape[1])] *= YELLOW
    return {'ink': grey(a), 'type': grey(b), 'both': both}


def bands(xi, k, gap, T: np.ndarray, width: int) -> np.ndarray:
    """The columns the yellow bands cover.  For each letter with no picture, the band runs from the
    drawn ink of the letter before it to that of the letter after it, in the same word, since the
    OCR's place for an unlearned letter can sit off its middle (on the breathing of a capital, say).
    Across a word space, or with no drawn neighbour near, that side reaches half a letter from its
    place.  Bands that overlap are tinted once."""
    half, reach = int(.3 * tf.H), int(1.2 * tf.H)
    band = np.zeros(width, bool)
    gone = unlearned({'k': k})
    if not gone:
        return band
    ink = {}
    def edges(s):                                        # first and last column a sort draws ink in
        if s not in ink:
            cols = np.flatnonzero(T[s].max(0) > .08)
            ink[s] = (cols[0] - tf.HALF, cols[-1] - tf.HALF) if len(cols) else None
        return ink[s]
    for i in gone:
        x = xi[i]
        lft, rgt = x - half, x + half
        if i and not gap[i] and k[i - 1] >= 0 and 0 < x - xi[i - 1] < reach and edges(k[i - 1]):
            e = xi[i - 1] + edges(k[i - 1])[1] + 1
            if e < x:
                lft = e
        if i + 1 < len(xi) and not gap[i + 1] and k[i + 1] >= 0 and 0 < xi[i + 1] - x < reach and edges(k[i + 1]):
            e = xi[i + 1] + edges(k[i + 1])[0]
            if e > x:
                rgt = e
        band[max(0, lft):max(0, rgt)] = True
    return band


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




def _palette():
    """Every colour `laid_over` can make, in steps: scan ink and type ink at eight strengths each
    on white (close together near none, so a faint stroke is not lost to white), at five on the
    grey of a neighbouring line, all with and without the yellow band.  A palette picked by how
    common each colour is would drop the reds, which are few on any line and the point of it."""
    from PIL import Image
    def mixes(s):
        a, b = (x.ravel() for x in np.meshgrid(s, s))
        return laid_over(a[None], b[None])[0]
    fine, coarse = mixes(np.array([0, .05, .12, .22, .36, .55, .77, 1])), mixes(np.linspace(0, 1, 5))
    cols = np.concatenate([m * g * y for m, g in ((fine, 1), (coarse, .85), (coarse, .7))
                           for y in (np.ones(3), YELLOW)])
    pal = Image.new('P', (1, 1))
    pal.putpalette(list(np.uint8(np.round(255 * cols)).ravel()))
    return pal


def png_data(im: np.ndarray) -> str:
    """The picture as a data: address, so the page needs no folder of images beside it.  Grey
    pictures are kept grey and coloured ones cut to the colours `_palette` lists: the page then
    weighs a third as much, and every red and blue keeps its full strength."""
    import base64
    import io
    from PIL import Image
    b = io.BytesIO()
    pic = Image.fromarray(np.uint8(255 * np.clip(im, 0, 1)))
    pic = (pic.convert('L') if np.ptp(im, axis=-1).max() < 1e-6
           else pic.quantize(palette=_palette(), dither=Image.Dither.NONE))
    if pic.mode == 'P':                                  # keep only the colours the picture uses
        pic = pic.remap_palette([int(i) for i in np.unique(np.asarray(pic))])
    pic.save(b, format='PNG', optimize=True)
    return 'data:image/png;base64,' + base64.b64encode(b.getvalue()).decode('ascii')


PAGE = '''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
body{{font:16px/1.5 Georgia,serif;margin:0 auto;max-width:1400px;padding:1rem;color:#111;background:#fafaf7}}
header{{position:sticky;top:0;background:#fafaf7;padding:.5rem 0;border-bottom:1px solid #ccc;z-index:1;
  display:flex;flex-wrap:wrap;align-items:center;gap:.4rem .8rem}}
header .title{{font-weight:bold}} #count{{color:#555;font-size:14px}}
.seg{{display:inline-flex}} .seg button{{border:1px solid #888;background:#fff;margin:0}}
.seg button:first-child{{border-radius:4px 0 0 4px}} .seg button:last-child{{border-radius:0 4px 4px 0;border-left:0}}
.seg button[aria-pressed="true"]{{background:#1a5ae0;color:#fff;border-color:#1a5ae0}}
.scan{{color:#1a5ae0}} .ours{{color:#d01010}} .unl{{background:#ffed8c;padding:0 .2em}}
.how{{max-width:60rem;color:#333}}
h2.pg{{font-size:1.1rem;margin:2rem 0 .5rem;border-bottom:2px solid #999}} h2.pg label{{font-weight:normal;font-size:.95rem;margin-left:1rem}}
.line{{margin:1.2rem 0;padding-bottom:.8rem;border-bottom:1px solid #e4e4e4}}
.id{{font:12px monospace;color:#777}}
.pic{{overflow-x:auto}} .pic img{{display:block;max-width:none;height:{height}px}}
.pic{{cursor:pointer}} .pic img.alt{{display:none}}
body.flip .line:not(.flip) .pic img.both, body:not(.flip) .line.flip .pic img.both{{display:none}}
body.flip .line:not(.flip) .pic img.alt, body:not(.flip) .line.flip .pic img.alt{{display:block}}
body:not(.flip) .line.flip .id::after{{content:" · scan only";color:#1a5ae0}} body.flip .line.flip .id::after{{content:" · overlay";color:#d01010}}
input.text{{font:18px/1.4 Georgia,serif;margin:.3rem 0;width:100%;box-sizing:border-box;border:1px solid transparent;background:transparent;padding:.1rem .2rem}}
input.text:hover,input.text:focus{{border-color:#bbb;background:#fff}}
.line.changed input.text{{background:#fff6d6;border-color:#d9b44a}}
.flags{{font:13px monospace;color:#a33}} .flags:empty{{display:none}}
button{{font:14px Georgia,serif;padding:.3rem .7rem}}
@media (max-width:600px){{header .title{{display:none}} header{{gap:.3rem .5rem}} button{{font-size:13px;padding:.25rem .45rem}} #count{{font-size:12px}}}}
</style></head><body>
<header><span class="title">{title}</span>
<span class="seg"><button id="overlay" aria-pressed="true">Show overlay</button><button id="scan" aria-pressed="false">Show scan only</button></span>
<button id="save">Save corrections</button> <span id="count"></span>
{flagnote}</header>
<p class="how">Each line of the book is shown as the scan and the transcription laid over each other.
Where they agree the letters are black; where they disagree you will see <b class="scan">blue</b> (only in the
scan) or <b class="ours">red</b> (only in the transcription). <b>Show scan only</b> and <b>Show overlay</b> at the top switch
every line (or press <kbd>o</kbd>, or hold the space bar); tap or click a picture to switch that line alone.
A <span class="unl">yellow</span> band marks a letter the tool has not learned yet (the pages it learned from never
had it), so it shows only in blue: check it by eye. The line's label names such letters. To fix a line, click its transcription
and type. Tick "read through" when you have read every line of a page, even if nothing on it needed fixing.
Your work is kept in this browser as you go. When you are done, press <b>Save corrections</b> and send the file
it gives you (<code>corrections.jsonl</code>) back to whoever sent you this page.</p>
{body}
<script>
const KEY = 'overlay-proof|' + document.title + '|';
const norm = s => s.trim().normalize('NFC');
const mem = new Map(), store = (() => {{ try {{ localStorage.getItem(KEY); return localStorage; }} catch (e) {{ return null; }} }})();
const get = k => mem.has(k) ? mem.get(k) : (store ? store.getItem(k) : null);
const put = (k, v) => {{ mem.set(k, v); try {{ if (store) v === null ? store.removeItem(k) : store.setItem(k, v); }} catch (e) {{}} }};
const hash = s => {{                     // cyrb53: work is kept against the text it was done on
  let h1 = 0xdeadbeef, h2 = 0x41c6ce57;
  for (let i = 0; i < s.length; i++) {{ const c = s.charCodeAt(i); h1 = Math.imul(h1 ^ c, 2654435761); h2 = Math.imul(h2 ^ c, 1597334677); }}
  h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
  h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
  return (4294967296 * (2097151 & h2) + (h1 >>> 0)).toString(36);
}};
const cards = [...document.querySelectorAll('.line')];
const boxes = [...document.querySelectorAll('input.read')];
function mark(card) {{
  card.classList.toggle('changed', norm(card.querySelector('input.text').value) !== norm(card.dataset.was));
}}
function count() {{
  const n = cards.filter(c => c.classList.contains('changed')).length, r = boxes.filter(b => b.checked).length;
  document.getElementById('count').textContent = n + (n === 1 ? ' line' : ' lines') + ' changed, ' + r + ' of ' + boxes.length + (boxes.length === 1 ? ' page' : ' pages') + ' read through';
}}
for (const c of cards) {{
  const box = c.querySelector('input.text'), k = KEY + c.dataset.page + '|' + c.dataset.id + '|' + hash(c.dataset.was);
  if (get(k) !== null) box.value = get(k);
  mark(c);
  box.addEventListener('input', () => {{
    put(k, norm(box.value) === norm(c.dataset.was) ? null : box.value);
    mark(c); count();
  }});
}}
for (const b of boxes) {{
  const k = KEY + 'read|' + b.dataset.page + '|' + hash(cards.filter(c => c.dataset.page === b.dataset.page).map(c => c.dataset.was).join('\\n'));
  b.checked = get(k) === '1';
  b.addEventListener('change', () => {{ put(k, b.checked ? '1' : null); count(); }});
}}
count();
document.getElementById('save').addEventListener('click', () => {{
  const read = new Set(boxes.filter(b => b.checked).map(b => b.dataset.page)), time = Math.round(Date.now() / 1000);
  const rows = cards.filter(c => c.classList.contains('changed') || read.has(c.dataset.page)).map(c => JSON.stringify(
    {{page: c.dataset.page, id: c.dataset.id, text: norm(c.querySelector('input.text').value), was: c.dataset.was, time}}));
  if (!rows.length) {{ alert('Nothing to save yet: no line is changed and no page is ticked as read through.'); return; }}
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([rows.join('\\n') + '\\n'], {{type: 'application/json'}}));
  a.download = 'corrections.jsonl';
  a.click();
}});
const [overlay, scan] = ['overlay', 'scan'].map(id => document.getElementById(id));
function flip(on) {{
  document.body.classList.toggle('flip', on);
  scan.setAttribute('aria-pressed', on);
  overlay.setAttribute('aria-pressed', !on);
}}
overlay.addEventListener('click', () => flip(false));
scan.addEventListener('click', () => flip(true));
for (const pic of document.querySelectorAll('.pic')) pic.addEventListener('click', () => pic.parentElement.classList.toggle('flip'));
let held = false, was = false;          // the space bar shows the other view while held, outside boxes and buttons
document.addEventListener('keydown', e => {{
  if (e.target.tagName === 'INPUT' || e.target.tagName === 'BUTTON') return;
  if (e.key === 'o') flip(!document.body.classList.contains('flip'));
  if (e.key === ' ' && !e.repeat && !held) {{ was = document.body.classList.contains('flip'); held = true; flip(!was); e.preventDefault(); }}
}});
const back = () => {{ if (held) {{ held = false; flip(was); }} }};
document.addEventListener('keyup', e => {{ if (e.key === ' ') back(); }});
window.addEventListener('blur', back);
</script></body></html>
'''


def page(columns: list[tuple[list[dict], tf.Type]], out: Path, title: str, show_flags: bool = False,
         flags=None) -> Path:
    """One HTML file, pictures and all, a card a line: the overlay, then the text in a box the reader
    can correct.  'Show scan only' (or o) shows every scan alone, and holding space the other view; a click on a
    picture, that line's alone.  'Save corrections' downloads the changed
    lines, and every line of pages ticked as read through, as a rulings file (see rulings.py).  With
    `show_flags`, each card lists the program's own flags beneath it; leave them off while a person
    reads, so the two readings stay independent."""
    out.mkdir(parents=True, exist_ok=True)
    cards, seen = [], {}
    for col, here in columns:
        for l in col:
            pg = l.get('page', '')
            seen[pg] = seen.get(pg, 0) + 1
            if seen[pg] == 1:
                cards.append(f'<h2 class="pg">{html.escape(pg)} <label><input type="checkbox" class="read" '
                             f'data-page="{html.escape(pg)}"> read through</label></h2>')
            ims = line_images(l, here)
            new = list(dict.fromkeys(l['ch'][i] for i in unlearned(l)))
            label = f'line {seen[pg]}' + (f'<span class="unl"> · not learned yet: {html.escape(" ".join(new))}</span>' if new else '')
            F = ''
            if show_flags and flags is not None:
                F = '; '.join(f"{f['kind']} {f['has']}" + (f"→{f['fits']}" if f['fits'] else '') for f in flags(l, here))
            cards.append(f'<div class="line" data-page="{html.escape(pg)}" data-id="{html.escape(l["id"])}" '
                         f'data-was="{html.escape(l["text"])}"><div class="id" title="{html.escape(l["id"])}">{label}</div>'
                         f'<div class="pic"><img class="both" src="{png_data(ims["both"])}" alt="">'
                         f'<img class="alt" src="{png_data(ims["ink"])}" alt=""></div>'
                         f'<input class="text" value="{html.escape(l["text"])}" spellcheck="false" autocomplete="off">'
                         f'<div class="flags">{html.escape(F)}</div></div>')
    note = 'The program\'s own flags are listed under each line.' if show_flags else ''
    path = out / 'index.html'
    path.write_text(PAGE.format(title=html.escape(title), body='\n'.join(cards), height=tf.H,
                                flagnote=note), encoding='utf-8')
    return path
