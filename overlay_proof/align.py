"""Match a plain-text transcription to the lines the OCR found on a scan, and write rulings.

The transcription is one line of text for each printed line, in reading order (the left column
first, then the right).  The OCR's lines are sorted the same way: each column top to bottom.
Where one side has lines the other lacks, they are dropped one at a time, each time the one whose
loss leaves the rest fitting best by text similarity.  An OCR line dropped gets a ruling with
empty text (a running head, a page number, a stray mark: `check` skips it).  A transcription line
dropped matches nothing and is reported.
"""
from __future__ import annotations

import difflib
import unicodedata
from pathlib import Path

LOW = 0.5            # a matched pair less alike than this is probably a wrong match


def read_text(path: Path) -> list[tuple[int, str]]:
    """The transcription's lines as (line number in the file, text), blank lines left out.
    The text is as written but for NFC."""
    out = []
    for n, s in enumerate(Path(path).read_text(encoding='utf-8-sig').splitlines(), 1):
        if s.strip():
            out.append((n, unicodedata.normalize('NFC', s)))
    return out


def order(lines: list[dict], two: bool) -> list[tuple[str, dict]]:
    """The OCR's lines as (column, line) in reading order, each column sorted top to bottom.  A
    column is 'L' or 'R' when the page was parted in two, else 'all'.  A line `split_columns` did
    not part goes to the side it stands on; one across both columns goes left (a head, read
    first) if it is in the top half of the page, else right (a foot, read last)."""
    if not lines:
        return []
    if not two:
        side = {id(l): 'all' for l in lines}
    else:
        side = {id(l): l['block'][-1] for l in lines if l['block'][-2:] in ('-L', '-R')}
        L = [l for l in lines if side.get(id(l)) == 'L']
        R = [l for l in lines if side.get(id(l)) == 'R']
        mid = (max(l['box'][2] for l in L) + min(l['box'][0] for l in R)) / 2 if L and R else float('inf')
        yc = lambda l: (l['box'][1] + l['box'][3]) / 2
        ymid = sum(map(yc, lines)) / len(lines)
        for l in lines:
            if id(l) in side:
                continue
            if l['box'][0] < mid < l['box'][2]:        # across both columns: a head is read first, a foot last
                side[id(l)] = 'L' if yc(l) < ymid else 'R'
            else:
                side[id(l)] = 'L' if (l['box'][0] + l['box'][2]) / 2 < mid else 'R'
    key = lambda l: ((l['box'][1] + l['box'][3]) / 2, l['box'][0])
    return [(c, l) for c in dict.fromkeys(sorted(side.values())) for l in sorted((l for l in lines if side[id(l)] == c), key=key)]


def match(ocr: list[str], text: list[str]) -> tuple[list[tuple[int, int]], list[int], list[int]]:
    """Pair the OCR's lines with the transcription's, in order.  Returns (pairs of indexes,
    OCR lines dropped, transcription lines dropped)."""
    cache = {}

    def sim(i, j):
        if (i, j) not in cache:
            cache[i, j] = difflib.SequenceMatcher(None, ocr[i], text[j], autojunk=False).ratio()
        return cache[i, j]

    o, t = list(range(len(ocr))), list(range(len(text)))
    dropped_o, dropped_t = [], []
    while len(o) != len(t):
        # `long` is the side with lines to spare; each candidate drop shifts the later pairs by one
        long, short = (o, t) if len(o) > len(t) else (t, o)
        pair = (lambda a, b: sim(a, b)) if long is o else (lambda a, b: sim(b, a))
        m = len(short)
        same = [pair(long[i], short[i]) if i < m else 0. for i in range(len(long))]          # long[i] with short[i]
        shifted = [pair(long[i], short[i - 1]) if 1 <= i <= m else 0. for i in range(len(long))]   # with short[i-1]
        total = [sum(same[:k]) + sum(shifted[k + 1:]) for k in range(len(long))]
        k = max(range(len(long)), key=total.__getitem__)
        (dropped_o if long is o else dropped_t).append(long.pop(k))
    return list(zip(o, t)), sorted(dropped_o), sorted(dropped_t)


def align(lines: list[dict], text: list[tuple[int, str]], two: bool = False) -> dict:
    """Rulings for one page and what was found.  `lines` are the OCR's, as `check` reads them;
    `text` from `read_text`."""
    seq = order(lines, two)
    pairs, drop_o, drop_t = match([l['text'] for _, l in seq], [s for _, s in text])
    rows, matched, low = [], {}, []
    for i, j in pairs:
        c, l = seq[i]
        n, s = text[j]
        matched[c] = matched.get(c, 0) + 1
        sim = difflib.SequenceMatcher(None, l['text'], s, autojunk=False).ratio()
        if sim < LOW:
            low.append({'id': l['id'], 'line': n, 'sim': round(sim, 3), 'ocr': l['text'], 'text': s})
        rows.append((i, {'id': l['id'], 'text': s, 'was': l['text']}))
    for i in drop_o:
        c, l = seq[i]
        rows.append((i, {'id': l['id'], 'text': '', 'was': l['text']}))
    rows.sort(key=lambda r: r[0])
    return {'rows': [r for _, r in rows], 'ocr_lines': len(seq), 'text_lines': len(text),
            'matched': matched,
            'dropped': [{'id': seq[i][1]['id'], 'column': seq[i][0], 'text': seq[i][1]['text']} for i in drop_o],
            'low': low,
            'unmatched': [{'line': text[j][0], 'text': text[j][1]} for j in drop_t]}
