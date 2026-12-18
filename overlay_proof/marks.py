"""How the OCR writes the book's marks, and how they should be written.

An OCR model has habits of its own: Kraken's CATMuS models write ¬ for a hyphen at a line's end
and two commas for a low quotation mark „.  The overlay cannot see these, since the ink is the
same whichever way the mark is typed.  So once per book, before learning, list every mark the OCR
wrote with pictures of it in the scan, and say how each should be written:

    overlay-proof marks SCANS... --out marks       writes marks/marks.html and marks/marks.tsv

Fill in the `write as` column of marks.tsv (leave it as it is to keep the mark), then give
`--marks marks/marks.tsv` to learn, check and measure.  A space in `write as` is kept, so «
written as "« " puts a space after it; doubled spaces are then made single.  A row you add may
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


def _crop(scan: Path, l: dict, i: int, j: int, cache: dict) -> str:
    """The mark with a little of the line either side, as a data URL."""
    from PIL import Image, ImageDraw
    im = cache.get(scan) or cache.setdefault(scan, Image.open(scan).convert('RGB'))
    x0, x1 = l['x'][i][0], l['x'][j - 1][1]
    top, foot = l['box'][1], l['box'][3]
    reach = (foot - top) * 2
    box = (int(max(0, x0 - reach)), int(max(0, top - 4)), int(min(im.width, x1 + reach)), int(min(im.height, foot + 4)))
    c = im.crop(box)
    ImageDraw.Draw(c).rectangle((x0 - box[0] - 2, 0, x1 - box[0] + 2, c.height - 1), outline=(220, 40, 40))
    buf = io.BytesIO()
    c.save(buf, 'JPEG', quality=80)
    return 'data:image/jpeg;base64,' + base64.b64encode(buf.getvalue()).decode()


def write(seen: dict[str, list[tuple]], out: Path) -> tuple[Path, Path]:
    out.mkdir(parents=True, exist_ok=True)
    tsv, page = out / 'marks.tsv', out / 'marks.html'
    with open(tsv, 'w', encoding='utf-8') as fh:       # plain tabs, no quoting: the marks are the data
        fh.write('ocr writes\ttimes\twrite as\n')
        for k, at in seen.items():
            fh.write(f'{k}\t{len(at)}\t{k}\n')
    cache, rows = {}, []
    for k, at in seen.items():
        step = max(1, len(at) // SHOW)
        pics = ''.join(f'<img src="{_crop(s, l, i, j, cache)}" title="{html.escape(l["read"])}">'
                       for s, l, i, j in at[::step][:SHOW])
        rows.append(f'<tr><td class="k">{html.escape(k)}</td><td>{len(at)}</td><td>{pics}</td></tr>')
    page.write_text(f'''<!doctype html><meta charset="utf-8"><title>Marks</title>
<style>body{{font:15px/1.4 system-ui,sans-serif;margin:1.5em;max-width:70em}}
td{{border-top:1px solid #ddd;padding:.4em .6em;vertical-align:middle}}
.k{{font:1.6em ui-monospace,monospace;white-space:pre}} img{{margin:0 .4em .3em 0;max-height:5em}}</style>
<h1>How the OCR wrote the marks</h1>
<p>Each mark as the OCR typed it, with pictures from the scan (the mark is boxed in red).
Where the print's mark is not what the OCR typed, put the print's form in the <b>write as</b>
column of <code>{html.escape(tsv.name)}</code>, beside this page. A space you type there is kept.
The overlay does not check spaces.</p>
<table><tr><th>OCR writes</th><th>times</th><th>in the scan</th></tr>{"".join(rows)}</table>''',
                    encoding='utf-8')
    return page, tsv


def load(path: Path) -> dict[str, str]:
    """{ocr writes: write as}, only the marks that change."""
    out = {}
    for row in open(path, encoding='utf-8').read().split('\n')[1:]:
        if row.strip():
            k, _, *rest = row.split('\t')
            w = rest[0] if rest else k
            if k and w != k:
                out[k] = w
    return out


def apply(text: str, table: dict[str, str]) -> str:
    """Rewrite each mark in the table wherever it stands (the longest first, so ,, is taken
    before ,), then make doubled spaces single."""
    if not table:
        return text
    pick = re.compile('|'.join(map(re.escape, sorted(table, key=len, reverse=True))))
    text = pick.sub(lambda m: table[m.group()], text)
    return re.sub(r' {2,}', ' ', text).strip()


def rewrite(lines: list[dict], table: dict[str, str]) -> int:
    """Apply the table to every line whose text is still the OCR's reading.  Returns lines changed."""
    n = 0
    for l in lines:
        if l['text'] == l['read']:
            new = apply(l['text'], table)
            n += new != l['text']
            l['text'] = new
    return n
