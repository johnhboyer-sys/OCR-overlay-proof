"""How the OCR writes the book's marks, and how they should be written.

An OCR model has habits of its own: Kraken's CATMuS models write ¬ for a hyphen at a line's end
and two commas for a low quotation mark „.  The overlay cannot see these, since the ink is the
same whichever way the mark is typed.  So once per book, before learning, list every mark the OCR
wrote with pictures of it in the scan, and say how each should be written:

    overlay-proof marks SCANS... --out marks       writes marks/marks.html and marks/marks.tsv

Fill in the `write as` column of marks.tsv (leave it as it is to keep the mark), then give
`--marks marks/marks.tsv` to learn, check and measure.  A space in `write as` is kept, so «
written as "« " puts a space after it; a space is never doubled or put at a line's end.  A row you add may
carry spaces on the left too (",, " written as " „" moves the space to the other side).  The
overlay does not check spaces, so this matters only for the text you keep.  Only lines whose
text is still the OCR's own reading are changed.
"""
from __future__ import annotations

import base64
import collections
import html
import io
import re
from pathlib import Path

MARK = re.compile(r'([^\w\s])\1*')  # one mark, or the same mark repeated (,, ...)
SHOW = 3                            # pictures of each mark


def survey(scans_lines: list[tuple[Path, list[dict]]]) -> dict[str, list[tuple]]:
    """Each run of marks the OCR wrote: [(scan, line, start, end), ...] in reading order."""
    seen = collections.defaultdict(list)
    for scan, lines in scans_lines:
        for l in lines:
            for m in MARK.finditer(l['read']):
                seen[m.group()].append((scan, l, m.start(), m.end()))
    return dict(sorted(seen.items(), key=lambda kv: -len(kv[1])))


def _crop(scan: Path, l: dict, i: int, j: int, cache: dict):
    """The mark with a little of the line either side, boxed in red."""
    from PIL import Image, ImageDraw
    im = cache.get(scan) or cache.setdefault(scan, Image.open(scan).convert('RGB'))
    x0, x1 = l['x'][i][0], l['x'][j - 1][1]
    top, foot = l['box'][1], l['box'][3]
    reach = (foot - top) * 2
    box = (int(max(0, x0 - reach)), int(max(0, top - 4)), int(min(im.width, x1 + reach)), int(min(im.height, foot + 4)))
    c = im.crop(box)
    ImageDraw.Draw(c).rectangle((x0 - box[0] - 2, 0, x1 - box[0] + 2, c.height - 1), outline=(220, 40, 40))
    return c


def _url(im) -> str:
    buf = io.BytesIO()
    im.save(buf, 'JPEG', quality=80)
    return 'data:image/jpeg;base64,' + base64.b64encode(buf.getvalue()).decode()


def _strip(ims: list):
    """The pictures side by side, for an agent that opens image files."""
    from PIL import Image
    h = max(im.height for im in ims)
    out = Image.new('RGB', (sum(im.width for im in ims) + 12 * (len(ims) - 1), h), 'white')
    x = 0
    for im in ims:
        out.paste(im, (x, 0))
        x += im.width + 12
    return out


def write(seen: dict[str, list[tuple]], out: Path) -> tuple[Path, Path, list[dict]]:
    """marks.tsv to fill in, marks.html to look at, and img/NN.jpg, one strip of pictures a mark.
    Returns the page, the table, and [{ocr writes, times, image}] in the table's order."""
    (out / 'img').mkdir(parents=True, exist_ok=True)
    tsv, page = out / 'marks.tsv', out / 'marks.html'
    with open(tsv, 'w', encoding='utf-8') as fh:       # plain tabs, no quoting: the marks are the data
        fh.write('ocr writes\ttimes\twrite as\n')
        for k, at in seen.items():
            fh.write(f'{k}\t{len(at)}\t{k}\n')
    cache, rows, listed = {}, [], []
    for n, (k, at) in enumerate(seen.items()):
        step = max(1, len(at) // SHOW)
        picked = at[::step][:SHOW]
        ims = [_crop(s, l, i, j, cache) for s, l, i, j in picked]
        img = out / 'img' / f'{n:02d}.jpg'
        _strip(ims).save(img, quality=85)
        listed.append({'ocr writes': k, 'times': len(at), 'image': str(img)})
        pics = ''.join(f'<img src="{_url(im)}" title="{html.escape(l["read"])}">'
                       for im, (s, l, i, j) in zip(ims, picked))
        rows.append(f'<tr><td class="k">{html.escape(k)}</td><td>{len(at)}</td><td>{pics}</td></tr>')
    page.write_text(f'''<!doctype html><meta charset="utf-8"><title>Marks</title>
<style>body{{font:15px/1.4 system-ui,sans-serif;margin:1.5em;max-width:70em}}
td{{border-top:1px solid #ddd;padding:.4em .6em;vertical-align:middle}}
.k{{font:1.6em ui-monospace,monospace;white-space:pre}} img{{margin:0 .4em .3em 0;max-height:5em}}</style>
<h1>How the OCR wrote the marks</h1>
<p>Each mark as the OCR typed it, with pictures from the scan (the mark is boxed in red).
Where the print's mark is not what the OCR typed, put the print's form in the <b>write as</b>
column of <code>{html.escape(tsv.name)}</code>, beside this page. A space you type there is kept,
but never doubled and never put at the start or end of a line.
The overlay does not check spaces.</p>
<table><tr><th>OCR writes</th><th>times</th><th>in the scan</th></tr>{"".join(rows)}</table>''',
                    encoding='utf-8')
    return page, tsv, listed


def load(path: Path) -> dict[str, str]:
    """{ocr writes: write as}, every row.  Rows left as they are matter too: a longer mark kept
    as it is (,,) is not broken up by a shorter one changed (,)."""
    out = {}
    for row in open(path, encoding='utf-8-sig', newline='').read().splitlines()[1:]:   # Notepad's BOM and CRLF
        if row.strip():
            k, _, *rest = row.split('\t')
            if k:
                out[k] = rest[0] if rest else k
    return out


def apply(text: str, table: dict[str, str]) -> str:
    """Rewrite each mark in the table where it stands.  Where two rows could match, the one that
    starts first wins, and of two starting at the same place the longer (,, before ,).  A space
    the rewrite brings next to another space is not doubled; the rest of the line is untouched."""
    if not any(k != w for k, w in table.items()):
        return text
    pick = re.compile('|'.join(map(re.escape, sorted(table, key=len, reverse=True))))
    out, at = [], 0
    for m in pick.finditer(text):
        out.append(text[at:m.start()])
        w = table[m.group()]
        if w != m.group():
            done = ''.join(out)
            if w.startswith(' ') and (not done or done.endswith(' ')):
                w = w[1:]                  # no space at the line's start, none doubled
            nxt = text[m.end():m.end() + 1]
            if w.endswith(' ') and (nxt in (' ', '') ):
                w = w[:-1]
            out = [done]
        out.append(w)
        at = m.end()
    out.append(text[at:])
    return ''.join(out)


def rewrite(lines: list[dict], table: dict[str, str]) -> int:
    """Apply the table to every line whose text is still the OCR's reading.  Returns lines changed."""
    n = 0
    for l in lines:
        if l['text'] == l['read']:
            new = apply(l['text'], table)
            n += new != l['text']
            l['text'] = new
    return n
