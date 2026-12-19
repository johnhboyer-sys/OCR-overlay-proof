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


def _join(words: list[tuple[str, list[list[float]]]], spaced: list[bool] | None = None) -> tuple[str, list[list[float]]]:
    """Words with their characters' spans, joined with a space between them (only where
    `spaced[n]` says one stands before word n, when given)."""
    read, xs = [], []
    for n, (w, x) in enumerate(words):
        if n and (spaced is None or spaced[n]):
            a, b = xs[-1][1] if xs else x[0][0], x[0][0] if x else (xs[-1][1] if xs else 0)
            read.append(' ')
            xs.append([a, b])
        read.append(w)
        xs.extend(x)
    return ''.join(read), xs


def _alto_box(el, num) -> list[float] | None:
    """The element's box from HPOS/VPOS/WIDTH/HEIGHT, or from its Shape's polygon."""
    if all(el.get(k) is not None for k in ('HPOS', 'VPOS', 'WIDTH', 'HEIGHT')):
        return [num(el, 'HPOS'), num(el, 'VPOS'), num(el, 'HPOS') + num(el, 'WIDTH'), num(el, 'VPOS') + num(el, 'HEIGHT')]
    for poly in _all(el, 'Polygon'):
        v = [float(t) for t in poly.get('POINTS', '').replace(',', ' ').split()]
        if len(v) >= 4:
            xs, ys = v[0::2], v[1::2]
            return [min(xs), min(ys), max(xs), max(ys)]
    return None


def from_alto(path: Path) -> list[dict]:
    root, out = ElementTree.parse(path).getroot(), []
    unit = next((u.text.strip() for u in _all(root, 'MeasurementUnit') if u.text), 'pixel')
    if unit != 'pixel':
        raise ValueError(f'{path}: positions are in {unit}, not pixels; export the ALTO with pixel units')
    num = lambda el, k: float(el.get(k, 0))
    for b, block in enumerate(_all(root, 'TextBlock')):
        for n, tl in enumerate(_kids(block, 'TextLine')):
            words, spaced, gap = [], [], False
            has_sp = bool(_kids(tl, 'SP'))
            for s in tl:
                tag = _local(s.tag)
                if tag == 'SP':
                    gap = True
                elif tag == 'HYP' and words:               # the line-end hyphen is part of the last word
                    h = nfc(s.get('CONTENT', '-'))
                    w, x = words[-1]
                    hx = _alto_box(s, num)
                    words[-1] = (w + h, x + ([[hx[0], hx[2]]] * len(h) if hx else [[x[-1][1], x[-1][1]]] * len(h)))
                elif tag == 'String':
                    w = nfc(s.get('CONTENT', ''))
                    if not w:
                        continue
                    glyphs = _all(s, 'Glyph')
                    sb = _alto_box(s, num)
                    if glyphs and len(glyphs) == len(w):
                        x = [[num(g, 'HPOS'), num(g, 'HPOS') + num(g, 'WIDTH')] for g in glyphs]
                    elif sb:
                        x = _spread(w, sb[0], sb[2])
                    else:
                        raise ValueError(f"{path}: line {tl.get('ID')}: a String with no position")
                    if w:
                        words.append((w, x))
                        spaced.append(gap or not has_sp)
                    gap = False
            if not words:
                continue
            read, xs = _join(words, spaced)
            box = _alto_box(tl, num) or [min(a for a, _ in xs), None, max(c for _, c in xs), None]
            if box[1] is None:
                kids = [_alto_box(s, num) for s in _kids(tl, 'String')]
                kids = [k for k in kids if k]
                if not kids:
                    raise ValueError(f"{path}: line {tl.get('ID')} has no position")
                box = [min(k[0] for k in kids), min(k[1] for k in kids), max(k[2] for k in kids), max(k[3] for k in kids)]
            out.append({'id': tl.get('ID') or f'b{b}-l{n}', 'block': block.get('ID') or f'b{b}',
                        'box': box, 'read': read, 'x': xs, 'text': read, 'use': False})
    return out


def _points(el) -> np.ndarray:
    c = _kids(el, 'Coords')
    if not c:
        return np.zeros((0, 2))
    return np.array([[float(v) for v in p.split(',')] for p in c[0].get('points', '').split()]).reshape(-1, 2)


def _equiv(el) -> str:
    """The main reading: of several TextEquiv, the one with the lowest index (PAGE's rule)."""
    eq = sorted(_kids(el, 'TextEquiv'), key=lambda t: int(t.get('index', 0) or 0))
    for t in eq:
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
            words, whole = [], True
            for wd in _kids(tl, 'Word'):
                w, q = _equiv(wd), _points(wd)
                glyphs = _kids(wd, 'Glyph')
                if not w or not len(q):
                    whole = False                       # a word without text or place: the words do not give the line
                    break
                if glyphs and len(glyphs) == len(w) and all(len(_points(g)) for g in glyphs):
                    x = [[float(_points(g)[:, 0].min()), float(_points(g)[:, 0].max())] for g in glyphs]
                else:
                    x = _spread(w, q[:, 0].min(), q[:, 0].max())
                words.append((w, x))
            line = _equiv(tl)
            if words and whole:
                read, xs = _join(words)
            if not (words and whole) or (line and ' '.join(line.split()) != read):
                read = line                             # the line's own reading wins over partial words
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
            r['use_given'] = 'use' in r            # a file that says which lines are checked is believed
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
    """The usual distance between one line and the next, in the scan's pixels: within blocks, or,
    where every block is a single line, between lines that stand one over another on the page."""
    gaps = []
    by = {}
    for l in lines:
        by.setdefault(l['block'], []).append((l['box'][1] + l['box'][3]) / 2)
    for ys in by.values():
        ys = np.sort(ys)
        gaps += list(np.diff(ys))
    gaps = [g for g in gaps if g > 0]
    if not gaps:
        L = sorted(lines, key=lambda l: l['box'][1] + l['box'][3])
        gaps = [(b['box'][1] + b['box'][3] - a['box'][1] - a['box'][3]) / 2 for a, b in zip(L, L[1:])
                if min(a['box'][2], b['box'][2]) > max(a['box'][0], b['box'][0])]
        gaps = [g for g in gaps if g > 0]
    if not gaps:
        return float('nan')
    g = float(np.median(gaps))
    return float(np.median([x for x in gaps if x < 1.6 * g]))       # a blank line between paragraphs is not the pitch


def letter_height(image: Path, lines: list[dict]) -> float:
    """The height of the small letters (x, n, o), measured in the ink: on each line, the unbroken
    band of dark rows around the darkest.  Median over the lines, in the scan's pixels."""
    from PIL import Image
    g = 255 - np.asarray(Image.open(image).convert('L'), np.float32)
    hs = []
    for l in lines:
        x0, y0, x1, y1 = (int(v) for v in l['box'])
        if x1 - x0 < 20 or y1 <= y0:
            continue
        top = max(0, y0 - 8)
        prof = g[top:y1 + 8, max(0, x0):x1].mean(1)
        prof = prof - np.percentile(prof, 10)
        lo, hi = max(0, y0) - top, y1 - top             # the line's own rows within `prof`
        own = prof[lo:hi]                               # the rows around may hold a neighbour's darker foot
        if not len(own) or own.max() <= 0:
            continue
        half, floor = .5 * own.max(), .25 * own.max()
        a = b = lo + int(own.argmax())
        # out to the last row darker than half; inside the box, across rows that keep above a
        # quarter (in a black-and-white scan the stems between the serif rows can fall under
        # half), outside it only across rows darker than half, so as not to run into a neighbour
        j = a
        while j > 0 and prof[j - 1] > (floor if j - 1 >= lo else half):
            j -= 1
            a = j if prof[j] > half else a
        j = b
        while j < len(prof) - 1 and prof[j + 1] > (floor if j + 1 < hi else half):
            j += 1
            b = j if prof[j] > half else b
        # the crossings to a fraction of a row, so that pages of one book agree closely
        fa = (prof[a] - half) / max(prof[a] - prof[a - 1], 1e-6) if a > 0 else 0
        fb = (prof[b] - half) / max(prof[b] - prof[b + 1], 1e-6) if b < len(prof) - 1 else 0
        hs.append(b - a + 1 + min(fa, 1) + min(fb, 1) - 1)
    return float(np.median(hs)) if hs else float('nan')


def sizes(lines: list[dict], least: int = 4, step: float = .12) -> list[list[dict]]:
    """The lines of one block, parted where the type changes size: a run set at one pitch over a
    run at another, as a page of text over its notes.  Each part has `least` lines or more, and
    their pitches differ by more than `step`; a block in one size comes back whole."""
    ls = sorted(lines, key=lambda l: l['box'][1] + l['box'][3])
    g = np.diff([(l['box'][1] + l['box'][3]) / 2 for l in ls])
    best = None
    for k in range(least, len(ls) - least + 1):          # part before line k; g[k - 1] spans the two
        a, b = float(np.median(g[:k - 1])), float(np.median(g[k:]))
        if min(a, b) > 0 and max(a, b) / min(a, b) > 1 + step:
            cost = np.abs(g[:k - 1] - a).sum() + np.abs(g[k:] - b).sum()
            if best is None or cost < best[0]:
                best = (cost, k)
    if best is None:
        return [ls]
    return sizes(ls[:best[1]], least, step) + sizes(ls[best[1]:], least, step)


def part_scales(image: Path, parts: list[list[dict]], ratio: float | None = None) -> list[float]:
    """The scale of each part of a block: the largest part set at its line pitch, as a page is;
    the others by their letters against its letters, so that lines set wider apart keep the
    text's size and notes in smaller type come out at it."""
    main = max(parts, key=len)
    s, x = tf.PITCH / body(image, main, ratio), letter_height(image, main)
    out = []
    for p in parts:
        h = letter_height(image, p)
        out.append(s * x / h if np.isfinite(x) and np.isfinite(h) and h > 0 else s)
    return out


def own_size(image: Path, parts: list[tuple], whole: list[bool], least: int = 4, step: float = .12) -> list[tuple]:
    """Each (block, lines, scale) of a page, with a block in one size that stands apart from the
    text (notes the OCR gave a block of their own) set at its letters against those of the page's
    largest part, as `part_scales` sets the parts of one block.  Only blocks `whole` (not parted
    by `sizes`) of `least` lines or more whose letters are smaller by more than `step` are changed:
    a heading, a page number or a block in larger type keeps the page's scale, and so does the text
    where the notes are the largest part."""
    if len(parts) < 2:
        return parts
    _, main, s = max(parts, key=lambda p: len(p[1]))
    x = letter_height(image, main)
    out = []
    for (b, ls, sc), w in zip(parts, whole):
        h = letter_height(image, ls) if w and ls is not main and len(ls) >= least else float('nan')
        if np.isfinite(x) and np.isfinite(h) and h > 0 and x / h - 1 > step:
            sc = s * x / h
        out.append((b, ls, sc))
    return out


BODY = 2.2      # line pitch over letter height when the book gives none (Reiser: 29 over 13.5)
CLOSE = (1.5, 3.0)      # pitch over letter height on a page of lines set close


def book_ratio(pages_lines: list[tuple[Path, list[dict]]]) -> float:
    """The book's line pitch over its letter height, from its pages of close-set lines."""
    r = [p / x for img, L in pages_lines if L for p, x in [(pitch(L), letter_height(img, L))]
         if np.isfinite(p) and np.isfinite(x) and CLOSE[0] <= p / x <= CLOSE[1]]
    return float(np.median(r)) if r else float('nan')


def body(image: Path, lines: list[dict], ratio: float | None = None) -> float:
    """What the scale is set from: the line pitch where the lines are set close, as most book
    pages are; where they stand far apart (verse, double spacing, headings) or alone, the
    height of the letters times the book's own ratio (`ratio`, else BODY), so that the letters
    come out the same size either way."""
    p, x = pitch(lines), letter_height(image, lines)
    if np.isnan(x):
        if np.isnan(p):
            raise ValueError(f'{image}: no line to measure the type by')
        return p
    if np.isnan(p) or not CLOSE[0] * x <= p <= CLOSE[1] * x:
        return (ratio if ratio and np.isfinite(ratio) else BODY) * x
    return p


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


def _words(l: dict) -> list[tuple[int, int]]:
    """(start, end) of each word of the line's reading."""
    out, i = [], 0
    for w in l['read'].split(' '):
        if w:
            out.append((i, i + len(w)))
        i += len(w) + 1
    return out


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
    a, b = int(.15 * (x1 - x0)), int(.85 * (x1 - x0))
    gutter = x0 + a + int(np.argmin(prof[a:b]))     # the clearest paper between 15% and 85% of the width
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
            first = next((w for w in _words(l) if not any(l['read'][j].isdigit() for j in range(*w))), None)
            if first:                                  # a line number before the text: the text's start
                starts.append(l['x'][first[0]][0])
        lo = float(np.median(starts)) if starts else min(l['box'][0] for l in ls)
        hi = float(np.median([l['box'][2] for l in ls]))      # justified lines end together; numbers stand past
        # short words standing outside the column; line numbers stand one under another, every few
        # lines, so only those with two others at the same place are taken off (a word hanging into
        # the margin stands alone)
        cand = []
        for l in ls:
            for p, q in _words(l):
                mid = [(l['x'][j][0] + l['x'][j][1]) / 2 for j in range(p, q)]
                if q - p <= 3 and (all(m < lo - 4 for m in mid) or all(m > hi + 4 for m in mid)):
                    cand.append((l['id'], p, q, (l['x'][p][0] + l['x'][q - 1][1]) / 2))
        offs = {}
        for i, p, q, x in cand:
            if sum(abs(x - y) <= 20 for *_, y in cand) >= 3:
                offs.setdefault(i, set()).update(range(p, q))
        for l in ls:
            off = offs.get(l['id'], set())
            got = _cut(l, lambda i: i not in off) if off else l
            if got and len(got['read']) <= 3 and all(c.isdigit() or c.isspace() for c in got['read']) \
                    and not lo + (hi - lo) / 6 < (got['box'][0] + got['box'][2]) / 2 < hi - (hi - lo) / 6:
                continue                               # a line number the OCR took for a line of its own
            if got and any(c.isalnum() for c in got['read']):
                got['edge'] = (lo - 6, hi + 6)
                out.append(got)
    return out


def beside(l: dict, lines: list[dict], scale: float = 1.) -> list[dict]:
    """The lines of the page that stand on the same line of it as `l`, clear of it to its left or
    right (a page number beside a running head, which the OCR may put in a block of its own):
    their ink is not `l`'s."""
    h, gap = l['box'][3] - l['box'][1], max(10, 6 / scale)       # clear in scan pixels by more than the mask's 4 enlarged ones
    return [m for m in lines if m is not l
            and min(l['box'][3], m['box'][3]) - max(l['box'][1], m['box'][1]) > .5 * min(h, m['box'][3] - m['box'][1])
            and (m['box'][0] >= l['box'][2] + gap or m['box'][2] <= l['box'][0] - gap)]


def columns(image: Path, lines: list[dict], scale: float | None = None, name: str = '',
            least: int = 1, skipped: list | None = None, ratio: float | None = None) -> list[list[dict]]:
    """Each block of the page as a column ready for `typefit`: its ink enlarged or shrunk so the line
    pitch is `typefit.PITCH`, and its lines cut along their baselines.  Lines that cannot be set
    are listed in `skipped` as {page, id, why, read, text}: a line with no reading or text, or
    one in a block of fewer than `least` lines."""
    skip = (lambda l, why: skipped.append({'page': name, 'id': l['id'], 'why': why, 'read': l['read'],
                                            'text': l['text']})) if skipped is not None else (lambda l, why: None)
    if not lines:                                      # the OCR found none (a plate, a blank page)
        return []
    from PIL import Image
    im = Image.open(image).convert('L')
    page = scale if scale is not None else tf.PITCH / body(image, lines, ratio)
    out = []
    blocks = {}
    for l in lines:
        blocks.setdefault(l['block'], []).append(l)
    parts, whole = [], []
    for b, ls in blocks.items():
        if len(ls) < least:
            for l in ls:
                skip(l, f'block of {len(ls)} line{"s" * (len(ls) > 1)}')
            continue
        sz = sizes(ls) if scale is None else [ls]
        # a block in two sizes (text over notes): each part set at its own size
        parts += [(b, ls, page)] if len(sz) == 1 else \
            [(f'{b}~{n}', p, s) for n, (p, s) in enumerate(zip(sz, part_scales(image, sz, ratio)))]
        whole += [len(sz) == 1] * len(sz)
    if scale is None:                                  # notes in a block of their own: at their own size
        parts = own_size(image, parts, whole)
    read = [l for l in lines if l['read'].strip()]      # a line with no reading is often a speck: it hides no neighbour's ink
    for b, ls, scale in parts:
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
                skip(l, 'no OCR reading' if not l['read'].strip() else 'no text')
                continue
            rows.append({'id': l['id'], 'use': l['use'], 'text': l['text'], 'read': l['read'], 'edge': l.get('edge'),
                         'box': ((l['box'][1] - y0) * scale, (l['box'][3] - y0) * scale),
                         'gx': [((a + c) / 2 - x0) * scale for a, c in l['x']],
                         'mask': [((m['box'][0] - x0) * scale, (m['box'][2] - x0) * scale) for m in beside(l, read, scale)]})
        if rows:
            col = tf.cut_lines(gray, rows, f'{name}{b}')
            for l, r in zip(col, rows):
                e = r['edge']
                l['edge'] = (tf.PAD, tf.PAD + gray.shape[1]) if e is None else \
                    (tf.PAD + int((e[0] - x0) * scale), tf.PAD + int((e[1] - x0) * scale))
                l['page'] = name
            out.append(col)
    return out
