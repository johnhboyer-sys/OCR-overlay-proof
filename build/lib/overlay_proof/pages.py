"""Read a page: its scan, and its lines from an ALTO or PAGE XML export (Kraken, eScriptorium,
Transkribus) or from a JSON lines file.

Every line becomes a record
    {"id", "block", "box": [x0, y0, x1, y1], "read", "x": [[x0, x1] for each character of read],
     "text", "use"}
in the scan's own pixels.  `read` is what the OCR read and `x` where it put each character; they
give a first guess at where each letter stands.  `text` is the transcription to check, which is
`read` unless a text file says otherwise.  `use` says the line's text is checked and the type may
be learned from it.

A block (an ALTO TextBlock, a PAGE TextRegion) is set as one column.
"""
from __future__ import annotations

import json
import unicodedata
from pathlib import Path
from xml.etree import ElementTree

import numpy as np

from . import typefit as tf


def nfc(s: str) -> str:
    return unicodedata.normalize('NFC', s)


def _local(tag: str) -> str:
    return tag.rsplit('}', 1)[-1]


def _kids(el, name):
    return [c for c in el if _local(c.tag) == name]


def _all(el, name):
    return [c for c in el.iter() if _local(c.tag) == name]


def _spread(text: str, x0: float, x1: float) -> list[list[float]]:
    """Each character an equal share of the span."""
    n = max(len(text), 1)
    w = (x1 - x0) / n
    return [[x0 + i * w, x0 + (i + 1) * w] for i in range(len(text))]


def _join(words: list[tuple[str, list[list[float]]]]) -> tuple[str, list[list[float]]]:
    """Words with their characters' spans, joined with a space between them."""
    read, xs = [], []
    for n, (w, x) in enumerate(words):
        if n:
            a, b = xs[-1][1] if xs else x[0][0], x[0][0] if x else (xs[-1][1] if xs else 0)
            read.append(' ')
            xs.append([a, b])
        read.append(w)
        xs.extend(x)
    return ''.join(read), xs


def from_alto(path: Path) -> list[dict]:
    root, out = ElementTree.parse(path).getroot(), []
    num = lambda el, k: float(el.get(k, 0))
    for b, block in enumerate(_all(root, 'TextBlock')):
        for n, tl in enumerate(_kids(block, 'TextLine')):
            words = []
            for s in _kids(tl, 'String'):
                w = nfc(s.get('CONTENT', ''))
                glyphs = _all(s, 'Glyph')
                if glyphs and len(glyphs) == len(w):
                    x = [[num(g, 'HPOS'), num(g, 'HPOS') + num(g, 'WIDTH')] for g in glyphs]
                else:
                    x = _spread(w, num(s, 'HPOS'), num(s, 'HPOS') + num(s, 'WIDTH'))
                if w:
                    words.append((w, x))
            read, xs = _join(words)
            box = [num(tl, 'HPOS'), num(tl, 'VPOS'), num(tl, 'HPOS') + num(tl, 'WIDTH'), num(tl, 'VPOS') + num(tl, 'HEIGHT')]
            out.append({'id': tl.get('ID') or f'b{b}-l{n}', 'block': block.get('ID') or f'b{b}',
                        'box': box, 'read': read, 'x': xs, 'text': read, 'use': False})
    return out


def _points(el) -> np.ndarray:
    c = _kids(el, 'Coords')
    if not c:
        return np.zeros((0, 2))
    return np.array([[float(v) for v in p.split(',')] for p in c[0].get('points', '').split()]).reshape(-1, 2)


def _equiv(el) -> str:
    for t in _kids(el, 'TextEquiv'):
        for u in _kids(t, 'Unicode'):
            return nfc(u.text or '')
    return ''


def from_page(path: Path) -> list[dict]:
    root, out = ElementTree.parse(path).getroot(), []
    for b, region in enumerate(_all(root, 'TextRegion')):
        for n, tl in enumerate(_kids(region, 'TextLine')):
            p = _points(tl)
            if not len(p):
                continue
            words = []
            for wd in _kids(tl, 'Word'):
                w, q = _equiv(wd), _points(wd)
                glyphs = _kids(wd, 'Glyph')
                if glyphs and len(glyphs) == len(w):
                    x = [[float(_points(g)[:, 0].min()), float(_points(g)[:, 0].max())] for g in glyphs]
                elif len(q):
                    x = _spread(w, q[:, 0].min(), q[:, 0].max())
                else:
                    continue
                if w:
                    words.append((w, x))
            if words:
                read, xs = _join(words)
            else:
                read = _equiv(tl)
                xs = _spread(read, p[:, 0].min(), p[:, 0].max())
            out.append({'id': tl.get('id') or f'r{b}-l{n}', 'block': region.get('id') or f'r{b}',
                        'box': [float(p[:, 0].min()), float(p[:, 1].min()), float(p[:, 0].max()), float(p[:, 1].max())],
                        'read': read, 'x': xs, 'text': read, 'use': False})
    return out


def from_jsonl(path: Path) -> list[dict]:
    out = []
    for n, line in enumerate(open(path, encoding='utf-8')):
        if line.strip():
            r = json.loads(line)
            r['read'] = nfc(r['read'])
            r.setdefault('text', r['read'])
            r['text'] = nfc(r['text'])
            r.setdefault('block', 'b0')
            r.setdefault('use', False)
            r.setdefault('id', f'l{n}')
            if 'x' not in r:
                r['x'] = _spread(r['read'], r['box'][0], r['box'][2])
            out.append(r)
    return out


def read_lines(path: Path) -> list[dict]:
    path = Path(path)
    if path.suffix == '.jsonl':
        return from_jsonl(path)
    root = ElementTree.parse(path).getroot()
    return from_alto(path) if 'alto' in _local(root.tag).lower() else from_page(path)


def pitch(lines: list[dict]) -> float:
    """The usual distance between one line and the next, in the scan's pixels."""
    gaps = []
    by = {}
    for l in lines:
        by.setdefault(l['block'], []).append((l['box'][1] + l['box'][3]) / 2)
    for ys in by.values():
        ys = np.sort(ys)
        gaps += list(np.diff(ys))
    gaps = [g for g in gaps if g > 0]
    if not gaps:
        return float(np.median([l['box'][3] - l['box'][1] for l in lines]))
    g = float(np.median(gaps))
    return float(np.median([x for x in gaps if x < 1.6 * g]))       # a blank line between paragraphs is not the pitch


def _cut(l: dict, keep) -> dict | None:
    """The line with only the characters `keep(i)` allows, spaces at the ends trimmed."""
    idx = [i for i in range(len(l['read'])) if keep(i)]
    while idx and l['read'][idx[0]].isspace():
        idx.pop(0)
    while idx and l['read'][idx[-1]].isspace():
        idx.pop()
    if not idx:
        return None
    read = ''.join(l['read'][i] for i in idx)
    xs = [l['x'][i] for i in idx]
    return {**l, 'read': read, 'text': read, 'x': xs,
            'box': [min(a for a, _ in xs), l['box'][1], max(b for _, b in xs), l['box'][3]]}


def split_columns(image: Path, lines: list[dict], n: int = 2, least: int = 3) -> list[dict]:
    """Where the OCR's layout ran two columns together, part them at the gutter: the narrowest
    run of paper between the columns, found from the ink.  Lines that cross it are cut there.
    Words standing outside a column's usual edges (line numbers in the gutter or margin) are
    taken off the line and the column's edges kept in `edge`.  Only for n == 2, and only for
    lines whose text is the OCR's own reading (a separate transcription cannot be cut by place)."""
    from PIL import Image
    if n != 2:
        raise ValueError('only two columns are handled')
    by = {}
    for l in lines:
        by.setdefault(l['block'], []).append(l)
    body = [l for ls in by.values() if len(ls) >= least for l in ls]
    if not body:
        return lines
    ink = 255 - np.asarray(Image.open(image).convert('L'), np.float32)
    x0, x1 = int(min(l['box'][0] for l in body)), int(max(l['box'][2] for l in body))
    y0, y1 = int(min(l['box'][1] for l in body)), int(max(l['box'][3] for l in body))
    prof = ink[y0:y1, x0:x1].sum(0)
    k = max(3, int(pitch(body) / 3))
    prof = np.convolve(prof, np.ones(k) / k, 'same')
    a, b = int(.35 * (x1 - x0)), int(.65 * (x1 - x0))
    gutter = x0 + a + int(np.argmin(prof[a:b]))
    out, sides = [], {'L': [], 'R': []}
    for l in lines:
        if l not in body:
            out.append(l)
            continue
        if l['text'] != l['read']:
            raise ValueError(f"{l['id']}: its text is not the OCR's reading, so it cannot be cut at the gutter")
        mid = [(p + q) / 2 for p, q in l['x']]
        for side, keep in (('L', lambda i: mid[i] < gutter), ('R', lambda i: mid[i] >= gutter)):
            got = _cut(l, keep)
            if got and any(c.isalnum() for c in got['read']):
                got = {**got, 'id': f"{l['id']}{side}", 'block': f"{l['block']}-{side}"}
                sides[side].append(got)
    for side, ls in sides.items():
        if not ls:
            continue
        starts = []
        for l in ls:
            w = l['read'].split()[0]
            if not any(c.isdigit() for c in w):
                starts.append(l['box'][0])
        lo = float(np.median(starts)) if starts else min(l['box'][0] for l in ls)
        hi = float(np.median([l['box'][2] for l in ls]))      # justified lines end together; numbers stand past
        for l in ls:
            words, i = [], 0
            for w in l['read'].split(' '):
                words.append((i, i + len(w)))
                i += len(w) + 1
            off = set()
            for p, q in words:
                if q > p and all((l['x'][j][0] + l['x'][j][1]) / 2 < lo - 4 or (l['x'][j][0] + l['x'][j][1]) / 2 > hi + 4
                                 for j in range(p, q)):
                    off |= set(range(p, q))
            got = _cut(l, lambda i: i not in off) if off else l
            if got and len(got['read']) <= 3 and all(c.isdigit() or c.isspace() for c in got['read']):
                continue                               # a line number the OCR took for a line of its own
            if got and any(c.isalnum() for c in got['read']):
                got['edge'] = (lo - 6, hi + 6)
                out.append(got)
    return out


def columns(image: Path, lines: list[dict], scale: float | None = None, name: str = '',
            least: int = 3) -> list[list[dict]]:
    """Each block of the page as a column ready for `typefit`: its ink enlarged or shrunk so the line
    pitch is `typefit.PITCH`, and its lines cut along their baselines."""
    from PIL import Image
    im = Image.open(image).convert('L')
    if scale is None:
        scale = tf.PITCH / pitch(lines)
    out = []
    blocks = {}
    for l in lines:
        blocks.setdefault(l['block'], []).append(l)
    for b, ls in blocks.items():
        if len(ls) < least:                            # running heads, page numbers: too few lines to set
            continue
        ls = sorted(ls, key=lambda l: l['box'][1])
        m = 1.3 * tf.PITCH / scale                     # room above the first line and below the last
        x0 = max(0, int(min(l['box'][0] for l in ls) - m / 2))
        x1 = min(im.width, int(max(l['box'][2] for l in ls) + m / 2))
        y0 = max(0, int(min(l['box'][1] for l in ls) - m))
        y1 = min(im.height, int(max(l['box'][3] for l in ls) + m))
        crop = im.crop((x0, y0, x1, y1))
        crop = crop.resize((max(1, round(crop.width * scale)), max(1, round(crop.height * scale))), Image.LANCZOS)
        gray = np.asarray(crop, np.float32)
        rows = []
        for l in ls:
            if not l['read'].strip() or not l['text'].strip():
                continue
            rows.append({'id': l['id'], 'use': l['use'], 'text': l['text'], 'read': l['read'], 'edge': l.get('edge'),
                         'box': ((l['box'][1] - y0) * scale, (l['box'][3] - y0) * scale),
                         'gx': [((a + c) / 2 - x0) * scale for a, c in l['x']]})
        if rows:
            col = tf.cut_lines(gray, rows, f'{name}{b}')
            for l, r in zip(col, rows):
                e = r['edge']
                l['edge'] = (tf.PAD, tf.PAD + gray.shape[1]) if e is None else \
                    (tf.PAD + int((e[0] - x0) * scale), tf.PAD + int((e[1] - x0) * scale))
                l['page'] = name
            out.append(col)
    return out
