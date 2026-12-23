"""Set a transcription in the book's own type and compare it with the ink.

The type is learned from the scan itself: every copy of a letter is cut out and averaged into
one picture, a "sort".  Each line of the transcription is then set in those sorts, letter by
letter, on the line's baseline, and laid over the ink.  Where the text is right, the two agree.

Taken from two working versions: Bonitz's Index Aristotelicus (bonitz-text,
`bonitz_pipeline/type_fit.py`) and John of St. Thomas, Reiser's edition (aristotle-reader,
`docs/jst/overlay/type_fit.py`).  Every measure here is set for a line pitch of PITCH pixels;
`pages.load` enlarges or shrinks a scan to that pitch first.

A line is learned from only if it has `use` (its text checked).  Other lines are still set, so
that their ink is not laid to their neighbours.  fi, fl, ff, ffi and ffl are one sort each where
the print joins them; `loosen` tries them apart.

A flag says only that the ink does not look like the letter the text has there:
  swap     another sort fits the ink better than the text's
  extra    the text has a letter where there is no ink for it
  missing  ink that no letter of the text accounts for
  unseen   the type has too few samples of this sort to judge it
  dot      a dot over a letter that has none, or an i without its dot: in/m and ri/n differ in nothing else
  tight    two letters fit the ink only when set closer than metal type stands: o and e over an œ
  worn     another sort fits the ink better, but not the room its neighbours leave, and there is no
           ink the text's letter lacks: a worn letter, not a doubt about the text
"""
from __future__ import annotations

import collections
import difflib
import unicodedata
from pathlib import Path

import numpy as np

UP, DOWN, HALF = 46, 34, 30          # rows over and under the baseline; half a sort's width
H, W = UP + DOWN, 2 * HALF + 1
PAD = 60                             # blank columns either side of the strip
EDGE = 3                             # blank rows over and under it
MIN_SAMPLES = 20                     # a sort seen less often is learned by `extend`, the others held
PITCH = 55                           # line pitch, in pixels, that every measure here is set for
ITAL = 'ⁱ'                           # ends the name of an italic sort: aⁱ is the italic a
SMALL = 'ˢ'                          # and of a small capital: Aˢ
BOLD = 'ᴮ'                           # and of a bold letter: Aᴮ (not ᵇ, which Bonitz prints as a column letter)
STYLES = ITAL + SMALL + BOLD
STYLED_MIN = 20                      # a styled sort seen fewer times than this is "thin": too blurry to judge by
RAISED = '↑'                         # and of a raised numeral or mark: 2↑ (a note number); no letter has it
LIGATURES = ('ffi', 'ffl', 'ff', 'fi', 'fl')


def nfc(s: str) -> str:
    return unicodedata.normalize('NFC', s)


def _mark(c: str) -> bool:
    return unicodedata.category(c).startswith('M')


def word_sorts(word: str, ligatures: bool = True) -> list[tuple[int, str]]:
    """The sorts of one word, each with where it starts.  A mark Unicode cannot compose goes with
    its letter (ȣ͂, ϗ̀): the printer had one sort for them.  A ligature takes no mark, for the mark
    belongs to its last letter."""
    out, i = [], 0
    while i < len(word):
        s = next((g for g in LIGATURES if ligatures and word.startswith(g, i)
                  and not _mark(word[i + len(g):i + len(g) + 1] or ' ')), word[i])
        while i + len(s) < len(word) and _mark(word[i + len(s)]):
            s += word[i + len(s)]
        out.append((i, s))
        i += len(s)
    return out


def split(text: str, loose=()) -> tuple[list[str], list[bool]]:
    """The line's sorts without its spaces, and whether a space stands before each.  In the words
    numbered in `loose` the letters of fi, ff ... stand apart (a word set with wide spaces)."""
    out, gap = [], []
    for n, word in enumerate(nfc(text).split()):
        for i, s in word_sorts(word, n not in loose):
            out.append(s)
            gap.append(i == 0 and len(out) > 1)
    return out, gap


def letters(text: str) -> list[str]:
    return split(text)[0]


def ink_of(gray: np.ndarray) -> np.ndarray:
    """0 paper, 1 ink, the paper's tone taken from each row's neighbourhood."""
    bg = np.percentile(gray, 90, axis=1)
    k = 41
    bg = np.convolve(np.pad(bg, k // 2, 'edge'), np.ones(k) / k, 'valid')[:, None]
    return np.clip((bg - gray) / np.maximum(bg - 40, 1) * 1.15 - .1, 0, 1).astype(np.float32)


def baselines(ink: np.ndarray, boxes: list[tuple[float, float]]) -> list[np.ndarray]:
    """Each line's baseline across the column (a y for every x): the row where the ink falls off
    most sharply, on the slope the whole column shares.  `boxes`: each line's top and foot."""
    h, w = ink.shape
    X = np.arange(w)
    cols = np.array_split(X, 16)                  # the column in upright slices, each moved by the slope
    prof = [ink[:, c].sum(1) for c in cols]
    mid = [c.mean() - w / 2 for c in cols]
    def profile(s):
        return sum(np.interp(np.arange(h) + s * m, np.arange(h), p) for m, p in zip(mid, prof)) / w
    slope = max(np.arange(-.03, .0301, .001), key=lambda s: float((np.diff(profile(s)) ** 2).sum()))
    near = [(s, profile(s)) for s in slope + np.arange(-.004, .0041, .001)]
    out = []
    for top, foot in boxes:
        a, b = max(1, int(top + .45 * (foot - top))), min(h - 3, int(foot + 4))
        best = None
        for s, p in near:
            drop = p[a - 1:b] + p[a:b + 1] - p[a + 1:b + 2] - p[a + 2:b + 3]      # two rows over y, two under
            k = int(drop.argmax())
            v = float(drop[k]) - 2 * abs(s - slope)
            if best is None or v > best[0]:
                best = v, a + k + 1, s            # the first row under the letters' feet
        out.append(best[1] + best[2] * (X - w / 2))
    return out


def cut_lines(gray: np.ndarray, lines: list[dict], name: str = '') -> list[dict]:
    """Each line's strip of ink, straightened on its baseline, with a first guess at every letter's
    place.  `gray` is the column enlarged; a line is {id, box: (top, foot), read, gx, text, use}:
    the box, and gx (the middle of each letter the OCR read), in the pixels of `gray`."""
    ink, out = ink_of(gray), []
    X = np.arange(-PAD, gray.shape[1] + PAD)
    for n, (r, at) in enumerate(zip(lines, baselines(ink, [r['box'] for r in lines]))):
        base = np.interp(X, np.arange(gray.shape[1]), at)
        yy = base[None] + np.arange(-UP, DOWN)[:, None]
        y0 = np.floor(yy).astype(int)
        f = (yy - y0).astype(np.float32)
        xi = np.clip(X, 0, gray.shape[1] - 1)[None]
        def row(y):
            return np.where((y >= 0) & (y < gray.shape[0]), ink[np.clip(y, 0, gray.shape[0] - 1), xi], 0)
        strip = (1 - f) * row(y0) + f * row(y0 + 1)
        strip[:, (X < 0) | (X >= gray.shape[1])] = 0
        for a, b in r.get('mask', ()):           # ink of another line standing on this line's baseline
            strip[:, (X >= int(a) - 4) & (X <= int(b) + 4)] = 0
        got = [(c, x) for c, x in zip(nfc(r['read']), r['gx']) if not c.isspace()]
        words, k = [], 0                         # the OCR's words, as runs of `got`
        for w in nfc(r['read']).split():
            words.append((k, k + len(w)))
            k += len(w)
        out.append({'id': r['id'], 'col': name, 'n': n + 1, 'read': ''.join(c for c, _ in got), 'use': r.get('use', False),
                    'gx': np.array([x for _, x in got], float) + PAD, 'base': base, 'words': words,
                    'P': np.pad(strip, ((EDGE, EDGE), (0, 0))).astype(np.float32)})
    margins(out)
    styled(out)
    for l, r in zip(out, lines):
        set_text(l, r['text'])
    return out


MARGIN_W = 70        # a margin number is a blob of ink no wider than this (two digits)
MARGIN_AT = 15       # lines whose blobs stand this near one another's place are numbers in a column
MARGIN_LINES = 3     # and there must be this many of them: a lone blob may be a word the OCR left out


def margins(column: list[dict]) -> None:
    """Take out of the strips the line numbers that stand in the margin inside the crop: a blob of
    ink no wider than two digits, a letter's width or more past a line's first or last letter the
    OCR read, standing at the same place on at least MARGIN_LINES lines of the column.  The OCR
    model leaves them out of its reading, so the ink would be flagged as missing letters."""
    found = {'L': [], 'R': []}
    for l in column:
        if not len(l['gx']):
            continue
        ink = l['P'][EDGE + 8:EDGE + UP + 12].sum(0) > .8
        runs, i, w = [], 0, len(ink)
        while i < w:
            if ink[i]:
                j = i
                while j < w and (ink[j] or ink[j:j + 10].any()):       # a gap of 9 columns or fewer is inside a blob
                    j += 1
                runs.append((i, j))
                i = j
            else:
                i += 1
        first, last = float(l['gx'][0]), float(l['gx'][-1])
        for side, out in (('L', [r for r in runs if r[1] < first - 20]), ('R', [r for r in runs if r[0] > last + 20])):
            if out and len(out) <= 2 and all(b - a <= MARGIN_W for a, b in out):       # a line with ink strewn past its reading is cut short, not numbered
                found[side] += [(l, a, b) for a, b in out]
    for blobs in found.values():
        for l, a, b in blobs:
            if len({id(m) for m, c, d in blobs if abs((a + b) / 2 - (c + d) / 2) <= MARGIN_AT}) >= MARGIN_LINES:
                l['P'][:, max(0, a - 3):b + 3] = 0


def _shears(P: np.ndarray) -> np.ndarray:
    """For each slant in LEANS, how sharp the strip's upright edges stand once it is sheared by
    that slant: (len(LEANS), width - 1), squared steps of the column sums."""
    h, w = P.shape
    y, x = np.arange(h)[:, None], np.arange(w)[None]
    return np.stack([np.diff(P[y, np.clip(np.round(x + s * (h / 2 - y)).astype(int), 0, w - 1)].sum(0)) ** 2
                     for s in LEANS])


LEAN_OVER = .2           # a word is italic if its strokes lean this much more than the column's usual
LEAN_SHARP = 1.3         # and stand this much sharper at that slant than upright
LEAN_BODY = .1           # but not in a column whose usual word already leans this much: a slanted body has no italic
DIAGONAL = set('vwxyzkVWXYZKAMN7')       # strokes that lean in roman type too
RAISED_BY = 12           # a numeral whose ink ends this many rows over the baseline is raised


def styled(column: list[dict]) -> None:
    """Mark in each line (`ital`, `raised`: one flag for each character of its reading) the italic
    words, found by the slant of their strokes, and the raised numerals (note numbers), by how far
    over the baseline their ink ends.  A roman word of diagonal strokes (we, Way, 27) leans too, so
    a word mostly of them is left alone: it is judged as roman, as before.  A word is italic when its
    strokes lean LEAN_OVER more than those of the column's usual word (a column set wholly in italic,
    or in any slanted type such as Bonitz's Greek, has none).  A word that leans half as much is
    italic too when an italic word stands next to it on its line (a heading whose words do not all
    measure as italic alone); a word mostly of diagonal strokes, only between two italic words."""
    seen = []
    for l in column:
        P = l['P'][EDGE:-EDGE]
        n, wide = len(l['read']), P.shape[1]
        l['ital'], l['raised'] = np.zeros(n, bool), np.zeros(n, bool)
        words = [(a, b) for a, b in l.get('words', ()) if len(l['gx'][a:b]) and sum(c.isalpha() for c in l['read'][a:b]) >= 2]
        v = _shears(P) if words else None
        for a, b in words:
            x, w = l['gx'][a:b], l['read'][a:b]
            lo = min(max(0, int(x.min()) - 12), wide - 1)
            hi = min(max(lo + 1, int(x.max()) + 12), wide - 1)
            at = v[:, lo:hi].sum(1)
            diagonal = sum(c in DIAGONAL for c in w if c.isalnum()) >= .4 * sum(c.isalnum() for c in w)
            seen.append((l, a, b, float(LEANS[int(at.argmax())]), float(at.max() / max(at[int(np.abs(LEANS).argmin())], 1e-6)),
                         diagonal))
        for i, (c, x) in enumerate(zip(l['read'], l['gx'])):
            if c.isdigit() or c in '°*':                 # a core of the numeral, so a neighbour's stem is not in it
                lo = min(max(0, int(x) - 5), wide - 1)
                ink = P[:UP + 11, lo:max(lo + 1, int(x) + 6)].sum(1)
                rows = np.flatnonzero(ink > 1.0)
                l['raised'][i] = len(rows) > 0 and rows.max() <= UP - RAISED_BY
    usual = [s[3] for s in seen if not s[5] and sum(c.isalpha() for c in s[0]['read'][s[1]:s[2]]) >= 4]
    ref = float(np.median(usual)) if usual else 0.
    if ref > LEAN_BODY:
        return
    lines = {}
    for s in seen:
        lines.setdefault(id(s[0]), []).append(s)
    for ws in lines.values():
        it = [not d and best - ref >= LEAN_OVER and sharp >= LEAN_SHARP for _, _, _, best, sharp, d in ws]
        grew = True
        while grew:
            grew = False
            for i, (_, _, _, best, _, d) in enumerate(ws):
                if it[i] or best - ref < LEAN_OVER / 2:
                    continue
                left, right = i > 0 and it[i - 1], i + 1 < len(ws) and it[i + 1]
                if (left and right) if d else (left or right):
                    it[i] = grew = True
        for (l, a, b, *_), t in zip(ws, it):
            if t:
                l['ital'][a:b] = True


def set_text(l: dict, text: str) -> None:
    """Give the strip a text: its letters, where words break, first places."""
    ch, gap = split(text, l.get('loose', ()))
    s = ''.join(ch)
    xs = np.full(len(s), np.nan)
    src = np.full(len(s), -1)            # the character of the reading each of text's stands for
    sm = difflib.SequenceMatcher(None, l['read'], s, autojunk=False)
    for a, b, n in sm.get_matching_blocks():
        xs[b:b + n] = l['gx'][a:a + n]
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag in ('equal', 'replace'):       # a letter put for another has the other's style
            src[j1:j2] = np.minimum(i1 + np.arange(j2 - j1), i2 - 1)
    first_of = np.cumsum([0] + [len(c) for c in ch[:-1]])
    xs = xs[first_of]                         # a sort stands where its letter does
    ok = ~np.isnan(xs)
    if ok.any():
        at, known = np.where(ok)[0], xs[ok]
        j = np.arange(len(ch))
        xs = np.interp(j, at, known)         # past the ends, a letter's width apart
        xs += 20 * np.minimum(j - at[0], 0) + 20 * np.maximum(j - at[-1], 0)
    else:
        xs = np.linspace(l['gx'][0], l['gx'][-1], len(ch))
    word = np.cumsum(gap) if len(gap) else []
    sc, bd, it = l.get('sc', {}), l.get('bd', ()), set(l.get('it', ()))
    seen = [src[a] for a in first_of]
    slant = [None if q < 0 or 'ital' not in l or q >= len(l['ital']) else bool(l['ital'][q]) for q in seen]
    for w in set(word):                       # a letter put in takes its neighbour's style, within its word
        at = [i for i, x in enumerate(word) if x == w]
        have = [i for i in at if slant[i] is not None]
        for i in at:
            if slant[i] is None:
                slant[i] = bool(have) and slant[min(have, key=lambda h: abs(h - i))]
    up = [q >= 0 and 'raised' in l and q < len(l['raised']) and bool(l['raised'][q]) and (c[0].isdigit() or c[0] in '°*')
          for q, c in zip(seen, ch)]
    first = np.r_[True, np.diff(word) > 0] if len(gap) else []
    ch = [c + RAISED if r else c if not c[0].isalpha() else c + ITAL if w in it or i else c + SMALL if w in sc and c[0].isupper() and not (f and sc[w]) else c + BOLD if w in bd and w not in sc else c
          for c, w, f, r, i in zip(ch, word, first, up, slant)]
    l.update(text=text, ch=ch, x0=xs, gap=np.array(gap, bool))


LEANS = np.arange(-.1, .45, .025)


def lean(a: np.ndarray) -> tuple[float, float]:
    """(the slant at which a strip's upright strokes stand sharpest, how much sharper than upright)."""
    h, w = a.shape
    X, v = np.arange(w + 60) - 30., []
    for s in LEANS:
        p = sum(np.interp(X + s * (h / 2 - y), np.arange(w), a[y], 0, 0) for y in range(h))
        v.append(float((np.diff(p) ** 2).sum()))
    return float(LEANS[int(np.argmax(v))]), max(v) / max(v[int(np.abs(LEANS).argmin())], 1e-6)


def _sorts(l: dict, idx: dict) -> np.ndarray:
    return np.array([idx.get(l['ch'][i], -1) for i in range(len(l['ch']))], int)


def place(l: dict, idx: dict, off: np.ndarray | None = None) -> None:
    l['k'] = _sorts(l, idx)
    x = l['x0'] + (np.where(l['k'] >= 0, off[l['k']], 0) if off is not None else 0)
    l['x'] = x
    l['xi'] = np.clip(np.round(x).astype(int), HALF, l['P'].shape[1] - HALF - 1)
    l['dy'] = np.zeros(len(l['ch']), int)


def _draw(canvas: np.ndarray, t: np.ndarray, x: int, top: int) -> None:
    a, b = max(0, top), min(canvas.shape[0], top + H)
    if a < b:
        canvas[a:b, x - HALF:x + HALF + 1] += t[a - top:b - top]


def render(l: dict, T: np.ndarray) -> np.ndarray:
    r = np.zeros_like(l['P'])
    for x, d, k in zip(l['xi'], l['dy'], l['k']):
        if k >= 0:
            _draw(r, T[k], x, EDGE + d)
    return r


def neighbours(column: list[dict], T: np.ndarray) -> None:
    """The ink each strip shows of the lines over and under it (descenders,
    accents), so that it is not laid to the line's own letters."""
    for i, l in enumerate(column):
        r = np.zeros_like(l['P'])
        for m in column[max(0, i - 1):i] + column[i + 1:i + 2]:
            if m['P'].shape != l['P'].shape:
                continue
            for x, d, k in zip(m['xi'], m['dy'], m['k']):
                if k >= 0:
                    _draw(r, T[k], x, EDGE + d + int(round(m['base'][x] - l['base'][x])))
        l['nb'] = r


def _own(l: dict) -> np.ndarray:
    nb = l.get('nb')
    return l['P'] if nb is None else np.clip(l['P'] - nb, 0, 1)


def settle(l: dict, T: np.ndarray, rx: int = 2, rd: int = 1, reach: int = 26) -> None:
    """Move each letter to where it fits best with the others held."""
    res = _own(l) - render(l, T)
    for i, k in enumerate(l['k']):
        if k < 0:
            continue
        x, d = l['xi'][i], l['dy'][i]
        _draw(res, T[k], x, EDGE + d)
        best = None
        for dd in range(max(-2, d - rd), min(2, d + rd) + 1):
            for X in range(x - rx, x + rx + 1):
                if X < HALF or X + HALF + 1 > res.shape[1] or abs(X - l['x'][i]) > reach:
                    continue
                v = float((res[EDGE + dd:EDGE + dd + H, X - HALF:X + HALF + 1] * T[k]).sum()) - .02 * abs(X - x)
                if best is None or v > best[0]:
                    best = (v, X, dd)
        if best:
            l['xi'][i], l['dy'][i] = best[1:]
        _draw(res, -T[k], l['xi'][i], EDGE + l['dy'][i])


def widths(lines: list[dict], n: int) -> tuple[np.ndarray, np.ndarray]:
    """(right, left) half-widths: next letter's place = right + left inside a word."""
    A, B, D = [], [], []
    for l in lines:
        for i in range(len(l['k']) - 1):
            if l['k'][i] >= 0 and l['k'][i + 1] >= 0 and not l['gap'][i + 1]:
                A.append(l['k'][i]); B.append(l['k'][i + 1]); D.append(l['xi'][i + 1] - l['xi'][i])
    A, B, D = np.array(A, int), np.array(B, int), np.array(D, float)
    r, q = np.full(n, 12.), np.full(n, 12.)
    if not len(D):                   # no two letters side by side in a word: keep the default
        return r, q
    keep = np.ones(len(D), bool)
    for turn in range(3):            # drop letterspaced and badly set pairs
        for _ in range(60):
            for v, i, o, j in ((r, A, q, B), (q, B, r, A)):
                s = np.bincount(i[keep], (D - o[j])[keep], n)
                m = np.bincount(i[keep], minlength=n)
                v[:] = (s + 24) / (m + 2)
        keep = np.abs(D - r[A] - q[B]) < 7
    return r, q


def chain(l: dict, T: np.ndarray, r: np.ndarray, q: np.ndarray, reach: int = 26) -> None:
    """Place the whole line at once: each letter's fit to the ink, and the
    distance the type itself sets between letters of one word."""
    P, E = _own(l), (T ** 2).sum((1, 2))
    K, R = l['k'], np.arange(-reach, reach + 1)
    n = len(K)
    if not n:
        return
    c = np.clip(np.round(l['x']).astype(int), HALF + reach, P.shape[1] - HALF - reach - 1)
    U = np.zeros((n, len(R)))
    for i, k in enumerate(K):
        if k < 0:
            continue
        a = P[EDGE:EDGE + H, c[i] - HALF - reach:c[i] + HALF + reach + 1]
        win = np.lib.stride_tricks.sliding_window_view(a, W, axis=1)      # H, pos, W
        U[i] = E[k] - 2 * np.einsum('hpw,hw->p', win, T[k], optimize=True)
        U[i] += .02 * R ** 2
    best, back = U[0].copy(), []
    for i in range(1, n):
        d = (c[i] + R)[None] - (c[i - 1] + R)[:, None]
        want = (r[K[i - 1]] if K[i - 1] >= 0 else 12) + (q[K[i]] if K[i] >= 0 else 12)
        over = d - want
        if l['gap'][i]:
            cost = np.where(over < 5, .3 * (over - 5) ** 2, 0)
        else:
            cost = np.where(over < 0, .5 * over ** 2, np.minimum(.15 * over ** 2, 30))
        tot = best[:, None] + np.minimum(cost, 400)
        j = tot.argmin(0)
        back.append(j)
        best = tot[j, np.arange(len(R))] + U[i]
    p = int(best.argmin())
    path = [p]
    for j in reversed(back):
        p = int(j[p])
        path.append(p)
    l['xi'] = c + R[np.array(path[::-1])]
    l['dy'][:] = 0


def misfit(l: dict, T: np.ndarray) -> float:
    return float(((_own(l) - render(l, T)) ** 2).sum())


def fit(l: dict, ty_T, r, q, idx, starts=(('now', 2), ('chain', 2))) -> None:
    """Set the line from each start and keep the setting that leaves least ink
    unexplained: the chain mends a letter that slid onto its neighbour, but
    on letterspaced words the free setting is the better one."""
    best = None
    keep = l['xi'].copy(), l['dy'].copy(), l['k'].copy()
    for how, rx in starts:
        l['xi'], l['dy'], l['k'] = (a.copy() for a in keep)
        if how != 'now':
            l['k'] = _sorts(l, idx)
        if how == 'chain':
            chain(l, ty_T, r, q)
        elif how == 'guess':
            l['xi'] = np.clip(np.round(l['x']).astype(int), HALF, l['P'].shape[1] - HALF - 1)
            l['dy'][:] = 0
            settle(l, ty_T, 6)
        settle(l, ty_T, 3)
        settle(l, ty_T, rx)
        e = misfit(l, ty_T)
        if best is None or e < best[0]:
            best = e, l['xi'], l['dy'], l['k']
    l['xi'], l['dy'], l['k'] = best[1:]


class _Fallback(dict):
    """The index of a type being checked: a styled letter the type lacks is set as its roman sort,
    not left blind (a blind letter hides the missing-ink flags near it)."""

    def get(self, c, default=None):
        if c in self:
            return self[c]
        return self[c[:-1]] if c and c[-1] in STYLES + RAISED and c[:-1] in self else default


class Type:
    """The learned sorts: pictures, places and widths."""

    def __init__(self, sorts, T, off, r, q, count, ratio=float('nan'), checking=False):
        self.sorts, self.T, self.off, self.r, self.q, self.count = list(sorts), T, off, r, q, count
        self.ratio = float(ratio)       # the book's line pitch over its letter height, when learned
        self.checking = checking
        self.idx = (_Fallback if checking else dict)((c, i) for i, c in enumerate(self.sorts))
        self.seen = np.asarray(count)
        if checking:                            # a thin styled sort is set as the roman sort it came from
            thin = np.array([c[-1] in STYLES + RAISED for c in self.sorts], bool) & (self.seen < STYLED_MIN)
            for i in np.flatnonzero(thin):
                if self.sorts[i][:-1] in self.idx:
                    self.idx[self.sorts[i]] = self.idx[self.sorts[i][:-1]]

    def save(self, path: Path) -> None:
        with open(path, 'wb') as fh:                # at the name given: numpy would add .npz to a bare name
            np.savez_compressed(fh, sorts=np.array(self.sorts), T=self.T.astype(np.float32),
                                off=self.off, r=self.r, q=self.q, count=self.count, ratio=np.float64(self.ratio))

    @classmethod
    def load(cls, path: Path) -> 'Type':
        z = np.load(path, allow_pickle=False)
        return cls([str(s) for s in z['sorts']], z['T'], z['off'], z['r'], z['q'], z['count'],
                   float(z['ratio']) if 'ratio' in z.files else float('nan'))


def learn(columns: list[list[dict]], rounds: int = 6, log=lambda *a: None) -> Type:
    lines = [l for c in columns for l in c]
    used = [l for l in lines if l['use']]
    cnt = collections.Counter()
    for l in used:
        cnt.update(l['ch'][i] for i in range(len(l['ch'])))
    sorts = [c for c, n in cnt.most_common() if n >= MIN_SAMPLES]
    if not sorts:
        raise ValueError(f'too little text to learn from: no letter is seen {MIN_SAMPLES} times '
                         f'({sum(cnt.values())} letters in {len(used)} lines); give more pages')
    idx = {c: i for i, c in enumerate(sorts)}
    n, xx = len(sorts), np.arange(-HALF, HALF + 1)
    window = np.exp(-(np.abs(xx) / 16.) ** 4).astype(np.float32)
    for l in lines:
        place(l, idx)

    def mean():
        A, m = np.zeros((n, H, W), np.float32), np.zeros(n)
        for l in used:
            for x, k in zip(l['xi'], l['k']):
                if k >= 0:
                    A[k] += l['P'][EDGE:EDGE + H, x - HALF:x + HALF + 1]
                    m[k] += 1
        return A / np.maximum(m, 1)[:, None, None]

    T = mean()
    for _ in range(4):                       # each letter onto its sort's average
        Z = T * window
        Z = Z - Z.mean((1, 2), keepdims=True)
        for l in lines:
            for i, k in enumerate(l['k']):
                if k >= 0:
                    l['xi'][i] = max(
                        (float((l['P'][EDGE:EDGE + H, X - HALF:X + HALF + 1] * Z[k]).sum()), X)
                        for X in range(l['xi'][i] - 5, l['xi'][i] + 6)
                        if HALF <= X < l['P'].shape[1] - HALF and abs(X - l['x0'][i]) <= 22 or X == l['xi'][i])[1]
        T = mean()
    T = T * window * .5

    def improve(T, steps):
        m = np.bincount(np.concatenate([l['k'][l['k'] >= 0] for l in used]), minlength=n)[:, None, None]
        V = np.zeros_like(T)
        for _ in range(steps):
            G = np.zeros_like(T)
            for l in used:
                r = _own(l) - render(l, T)
                for x, d, k in zip(l['xi'], l['dy'], l['k']):
                    if k >= 0:
                        G[k] += r[EDGE + d:EDGE + d + H, x - HALF:x + HALF + 1]
            V = .7 * V + .5 * G / (m + 2)
            T = np.clip(T + V - .002, 0, 1).astype(np.float32)
        return T

    for it in range(rounds):
        T = tidy(improve(T, 6))
        for k in range(n):                   # keep each picture centred
            m = T[k].sum(0)
            c = int(round(float((m * xx).sum() / max(m.sum(), 1e-6))))
            if c:
                T[k] = np.roll(T[k], -c, 1)
                for l in lines:
                    l['xi'][l['k'] == k] += c
        for l in lines:
            l['xi'] = np.clip(l['xi'], HALF, l['P'].shape[1] - HALF - 1)
        for c in columns:
            neighbours(c, T)
        off = _offsets(used, n)
        if it >= 2:
            r, q = widths(used, n)
            for l in lines:
                l['x'] = l['x0'] + np.where(l['k'] >= 0, off[l['k']], 0)
                fit(l, T, r, q, idx)
                if it == 2:
                    level(l, T)
        else:
            for l in lines:
                settle(l, T, 3)
        e = sum(misfit(l, T) for l in used)
        log(f'round {it}: ink not explained {e / sum(float((_own(l) ** 2).sum()) for l in used):.3f}')
    T = improve(T, 8)
    T = np.where(T > .06, T, 0).astype(np.float32)
    return Type(sorts, T, _offsets(used, n), *widths(used, n),
                np.bincount(np.concatenate([l['k'][l['k'] >= 0] for l in used]), minlength=n))


def _set(job: tuple) -> tuple:
    return job[0], set_column(*job)


def _middle(g: np.ndarray) -> int:
    """How far the letter in a wide patch stands from the patch's middle, by its edges."""
    on = np.where((g > .3).sum(0) > 1)[0]
    parts = [p for p in np.split(on, np.where(np.diff(on) > 6)[0] + 1) if len(p)]
    if not parts:
        return 0
    mid = min(parts, key=lambda p: np.abs(p - HALF - 12).min())
    return int(np.clip(round((mid[0] + mid[-1]) / 2) - HALF - 12, -12, 12))


def _bounds(l: dict, i: int, old: int) -> tuple:
    """How far from letter i, in its patch, halfway to each letter beside it in its word stands,
    where that letter is new too, so that its ink is still there (no known sort took it away);
    None on a side with nothing to cut.  A letter seen a few times only keeps such a neighbour's
    ink, which no average takes out: 37 for 7 where a rare 3 stood beside it."""
    k, xi = l['k'], l['xi']
    rare = lambda j: not 0 <= k[j] < old
    lo = (xi[i - 1] - xi[i]) / 2 if i and not l['gap'][i] and rare(i - 1) else None
    hi = (xi[i + 1] - xi[i]) / 2 if i + 1 < len(xi) and not l['gap'][i + 1] and rare(i + 1) else None
    return lo, hi


def _keep(b: tuple, x: int, slack: int) -> np.ndarray:
    """The columns of a cut slid `x` from its letter's place: 0 past the halfway points `b`
    (`_bounds`) and `slack` more.  They move half as far as the letter does."""
    o = x + np.arange(W) - HALF
    m = np.ones(W, np.float32)
    lo, hi = b
    if lo is not None:
        m[o < lo + x / 2 - slack] = 0
    if hi is not None:
        m[o > hi + x / 2 + slack] = 0
    return m


def extend(ty: Type, columns: list[list[dict]], log=lambda *a: None, run=map) -> Type:
    """The type with every sort of these columns that it lacked, however few
    the samples. The sorts it has are held as they are; what they leave of the
    ink where a new one stands is that sort. `count` says how many were seen,
    and `flags` does not trust a sort seen fewer than MIN_CHECK times."""
    at = np.abs(np.arange(-HALF, HALF + 1))
    narrow = np.exp(-(at / 16.) ** 4).astype(np.float32)
    broad = np.exp(-(at / 29.) ** 16).astype(np.float32)    # a capital, its breathing standing before it
    new = sorted({s for c in columns for l in c if l['use'] for s in l['ch']} - set(ty.sorts))
    old = len(ty.sorts)
    big = ty
    for turn in range(2):
        got = {s: [] for s in new}                 # (wide patch, line, letter)
        sets = list(run(_set, [(c, big) for c in columns]))
        for c, here in sets:
            for l in c:
                names = l['ch'] if l['use'] else []
                at = [i for i, s in enumerate(names) if s in got]
                if not at:
                    continue
                bare = here.T.copy()
                bare[old:] = 0                     # leave the new sorts' own ink in
                res = np.pad(_own(l) - render(l, bare), ((4, 4), (12, 12)))
                for i in at:
                    y, x = 4 + EDGE + int(l['dy'][i]), int(l['xi'][i]) + 12
                    g = np.clip(res[y - 2:y + H + 2, x - HALF - 12:x + HALF + 13], 0, 1)
                    got[names[i]].append((g, l, i, _bounds(l, i, old)))
        new = [s for s in new if got[s]]           # a ligature whose letters all stood apart is no sort here
        T, off, rt, lf = [], [], [], []
        for s in new:
            G, B, sh = [g for g, *_ in got[s]], [b for *_, b in got[s]], [(0, 0)] * len(got[s])
            # the median of a few still keeps a rare neighbour: cut at halfway, but never a ligature,
            # and leave an italic letter room to lean over its neighbours
            few = len(G) < 10 and s.rstrip(STYLES + RAISED) not in LIGATURES
            slack = 9 if ITAL in s else 3
            cut = lambda g, b, d, x: g[2 + d:2 + d + H, 12 + x:12 + x + W] * (_keep(b, x, slack) if few else 1)
            window = broad if s[0].isupper() else narrow
            if window is broad:              # centre each on its own edges, breathing and all: H has two like stems
                sh = [(0, _middle(g)) for g in G]
            for _ in range(6):
                t = np.stack([cut(g, b, *v) for g, b, v in zip(G, B, sh)])
                t = (np.median(t, 0) if len(t) >= 5 else t.mean(0)) * window
                m = t.sum(0)
                c0 = int(round(float((m * np.arange(-HALF, HALF + 1)).sum() / max(m.sum(), 1e-6))))
                t = t if window is broad else np.roll(t, -c0, 1)
                sh = [max((float((cut(g, b, d, x) * t).sum()) - .02 * (abs(x) + abs(d)), d, x)
                          for d in (-2, -1, 0, 1, 2) for x in range(-12, 13))[1:] for g, b in zip(G, B)]
            t = np.stack([cut(g, b, *v) for g, b, v in zip(G, B, sh)])
            t = (np.median(t, 0) if len(t) >= 5 else t.mean(0)) * window
            t = np.where(t > .1, t, 0).astype(np.float32)
            T.append(t)
            wide = np.where(t.max(0) > .3)[0]
            half = (wide[-1] - wide[0]) / 2 + 2 if len(wide) else 10.
            right, left, o = [], [], []
            for (g, l, i, _), (d, x) in zip(got[s], sh):
                X = l['xi'][i] + x
                o.append(X - l['x0'][i])
                if i + 1 < len(l['k']) and 0 <= l['k'][i + 1] < old and not l['gap'][i + 1]:
                    right.append(l['xi'][i + 1] - X - ty.q[l['k'][i + 1]])
                if i and 0 <= l['k'][i - 1] < old and not l['gap'][i]:
                    left.append(X - l['xi'][i - 1] - ty.r[l['k'][i - 1]])
            off.append(np.median(o))
            rt.append(np.median(right) if len(right) >= 2 else half)
            lf.append(np.median(left) if len(left) >= 2 else half)
        big = Type(ty.sorts + new, np.concatenate([ty.T, np.stack(T)]) if new else ty.T, np.r_[ty.off, off],
                   np.r_[ty.r, rt], np.r_[ty.q, lf], np.r_[ty.count, [len(got[s]) for s in new]].astype(int))
        log(f'pass {turn}: {len(new)} new sorts, ' + ' '.join(f'{s}{len(got[s])}' for s in new))
    return big


def tidy(T: np.ndarray) -> np.ndarray:
    """The letters without the ghosts beside and under them: the average of what usually stands next to
    a letter, and the heads of the line below.  Kept is what lies within 3 pixels of firm ink."""
    firm = T > .5 * T.max((1, 2), keepdims=True)
    firm[:, UP + 26:] = False
    near = np.zeros_like(firm)
    P = np.pad(firm, ((0, 0), (3, 3), (3, 3)))
    for a in range(7):
        for b in range(7):
            near |= P[:, a:a + H, b:b + W]
    return np.where(near, T, 0).astype(np.float32)


def _offsets(lines, n):
    got = collections.defaultdict(list)
    for l in lines:
        for a, b, k in zip(l['xi'], l['x0'], l['k']):
            got[k].append(a - b)
    return np.array([np.median(got[k]) if got[k] else 0. for k in range(n)])


def level(l: dict, T: np.ndarray) -> None:
    """Put the strip on the line's true baseline: the reader's can be off by a few
    pixels or tilted, and then every letter of the line looks wrong. Each
    letter says how far up or down it fits best; a straight line through
    those moves the strip."""
    P, n = l['P'], len(l['k'])
    at, by, w = [], [], []
    for i, k in enumerate(l['k']):
        if k < 0 or T[k].sum() < 25:
            continue
        x = l['xi'][i]
        big = np.pad(P[EDGE:-EDGE, x - HALF:x + HALF + 1], ((8, 8), (0, 0)))
        got = [float((big[8 + d:8 + d + H] * T[k]).sum()) for d in range(-7, 8)]
        at.append(x); by.append(int(np.argmax(got)) - 7); w.append(float((T[k] ** 2).sum()))
    if len(at) < 6:
        return
    at, by = np.array(at, float), np.array(by, float)
    keep = np.ones(len(at), bool)
    for _ in range(4):
        a, b = np.polyfit(at[keep], by[keep], 1)
        e = np.abs(by - a * at - b)
        new = e <= max(1.5, 1.5 * float(np.median(e)))
        if new.sum() < 6:
            break
        keep = new
    X = np.arange(P.shape[1])
    # near the gutter the page curls and the line dips: follow it with the middle
    # value of every seven letters, so that no one letter can bend the line
    e = by - a * at - b
    m = np.array([np.median(e[max(0, min(i - 3, len(e) - 7)):max(0, min(i - 3, len(e) - 7)) + 7]) for i in range(len(e))])
    m = np.convolve(np.pad(m, 2, 'edge'), np.ones(5) / 5, 'valid')
    move = np.clip(a * np.clip(X, at.min(), at.max()) + b + np.interp(X, at, m), -7, 7)
    if np.abs(move).max() < .4:
        return
    yy = np.arange(P.shape[0])[:, None] + move[None]
    y0 = np.floor(yy).astype(int)
    f = (yy - y0).astype(np.float32)
    def row(y):
        return np.where((y >= 0) & (y < P.shape[0]), P[np.clip(y, 0, P.shape[0] - 1), X[None]], 0)
    l['P'] = ((1 - f) * row(y0) + f * row(y0 + 1)).astype(np.float32)
    l['base'] = l['base'] + move


def inked(column: list[dict], ty: Type) -> np.ndarray:
    """The type as this column prints it: one small blur or sharpening for all
    sorts alike (5 x 5), so a heavy or grey page is not read as wrong letters.
    The same for every sort, it can bend no letter toward a mistake in the text."""
    k = [(a, b) for a in range(-2, 3) for b in range(-2, 3)]
    A, B = np.zeros((25, 25)), np.zeros(25)
    for l in column:
        R = render(l, ty.T)
        rows = [np.roll(R, s, (0, 1))[EDGE:-EDGE, 4:-4].ravel() for s in k]
        m = np.stack(rows)[:, rows[12] > .02]
        y = _own(l)[EDGE:-EDGE, 4:-4].ravel()[rows[12] > .02]
        A += m @ m.T
        B += m @ y
    if A.trace() <= 0:               # nothing of the type set on this column: nothing to measure
        return ty.T
    c = np.linalg.solve(A + np.eye(25) * A.trace() / 25 * .01, B + np.eye(25)[12] * A.trace() / 25 * .01)
    return np.clip(sum(v * np.roll(ty.T, s, (1, 2)) for v, s in zip(c, k)), 0, 1).astype(np.float32)


def loosen(l: dict, ty: Type, T: np.ndarray) -> None:
    """Try each word that has a ligature with its letters apart, and keep what leaves less ink."""
    words = l['text'].split()
    for n, w in enumerate(words):
        if not {g for g in split(w)[0] if g in LIGATURES} & set(ty.idx):     # none, or not learned yet
            continue
        was = {k: l[k] for k in ('ch', 'gap', 'x0', 'x', 'xi', 'dy', 'k')}
        loose, before = l.get('loose', frozenset()), misfit(l, T)
        l['loose'] = loose | {n}
        set_text(l, l['text'])
        place(l, ty.idx, ty.off)
        fit(l, T, ty.r, ty.q, ty.idx, (('guess', 2), ('chain', 2)))
        if misfit(l, T) > before - 8:
            l.update(was, loose=loose)


def set_column(column: list[dict], ty: Type) -> Type:
    """Set a whole column; returns the type as this column prints it, which
    `score` and the pictures must use."""
    for l in column:
        l.pop('nb', None)
        place(l, ty.idx, ty.off)
    here = Type(ty.sorts, ty.T, ty.off, ty.r, ty.q, ty.count, ty.ratio, ty.checking)
    for turn in range(4):
        for l in column:
            fit(l, here.T, ty.r, ty.q, ty.idx,
                (('guess', 2), ('chain', 2)) if not turn else (('now', 2), ('chain', 2)))
            if turn < 2:
                level(l, here.T)
        neighbours(column, here.T)
        if turn == 0:       # another reader marks its letters elsewhere: this column's own offsets
            own = _offsets(column, len(ty.sorts))
            seen = np.bincount(np.concatenate([l['k'][l['k'] >= 0] for l in column]), minlength=len(ty.sorts))
            own = np.where(seen >= 5, own, ty.off + float(np.median((own - ty.off)[seen >= 5])) if (seen >= 5).any() else ty.off)
            for l in column:
                l['x'] = l['x0'] + np.where(l['k'] >= 0, own[l['k']], 0)
        if turn == 1:
            for l in column:
                loosen(l, ty, here.T)
        if turn == 1 and len(column) >= 10:      # too few lines say little of the inking
            here.T = inked(column, ty)
    return here


TIGHT = 7               # pixels two letters may stand closer than their own widths: real pairs 6 at most, oe over œ 9 and more


def tight(l: dict, ty: Type) -> list[tuple[int, int]]:
    """(i, pixels) for each letter i set too close to the next letter of its word."""
    k, out = l['k'], []
    for i in range(len(k) - 1):
        if min(k[i], k[i + 1]) >= 0 and not l['gap'][i + 1] and l['ch'][i][0].isalpha() and l['ch'][i + 1][0].isalpha():
            short = ty.r[k[i]] + ty.q[k[i + 1]] - (l['xi'][i + 1] - l['xi'][i])
            if short > TIGHT:
                out.append((i, int(round(short))))
    return out


def apart(l: dict, ty: Type) -> np.ndarray:
    """The letters' places for drawing: those set too close are moved apart to their true distance, so
    that a wrong oe does not pass for an œ."""
    x = l['xi'].copy()
    for i, short in tight(l, ty):
        x[i] -= short // 2
        x[i + 1] += short - short // 2
    return np.clip(x, HALF, l['P'].shape[1] - HALF - 1)


def tracking(l: dict, ty: Type) -> np.ndarray:
    """For each letter, what its word adds between letters (spaced-out words), by the word's median."""
    n, out, i = len(l['k']), np.zeros(len(l['k'])), 0
    while i < n:
        j = i + 1
        while j < n and not l['gap'][j]:
            j += 1
        over = [l['xi'][m + 1] - l['xi'][m] - ty.r[l['k'][m]] - ty.q[l['k'][m + 1]]
                for m in range(i, j - 1) if l['k'][m] >= 0 and l['k'][m + 1] >= 0]
        out[i:j] = np.median(over) if len(over) > 2 else 0
        i = j
    return out


def room(l: dict, ty: Type, i: int, x: int, tr: float) -> np.ndarray:
    """Which sorts, set at x in place of letter i, would stand as the type sets them by its neighbours."""
    ok, k = np.ones(len(ty.sorts), bool), l['k']
    if i and not l['gap'][i] and k[i - 1] >= 0:
        ok &= np.abs(x - l['xi'][i - 1] - ty.r[k[i - 1]] - ty.q - tr) <= ROOM
    if i + 1 < len(k) and not l['gap'][i + 1] and k[i + 1] >= 0:
        ok &= np.abs(l['xi'][i + 1] - x - ty.r - ty.q[k[i + 1]] - tr) <= ROOM
    return ok


BELOW = (202, 218, 220, 222, 233)         # combining classes of marks set under a letter


def dotted(s: str) -> bool:
    """An i, in any style, with no mark over it (a mark under it leaves the dot)."""
    return s[:1] == 'i' and all(c in STYLES or unicodedata.combining(c) in BELOW for c in s[1:])


def dots(l: dict, ty: Type) -> np.ndarray:
    """For each i, how much of its dot is there; for each letter that reaches no higher than an n, how much
    of an i's dot stands over it that nothing on the line accounts for.  1 a whole dot, 0 none."""
    if 'n' not in ty.idx or 'i' not in ty.idx:
        return np.full(len(l['k']), np.nan)
    top = int(np.flatnonzero(ty.T[ty.idx['n']].sum(1) > 1)[0]) - 2          # over the small letters
    roman = np.clip(ty.T[ty.idx['i']][:top], 0, None)
    own, out = _own(l), np.full(len(l['k']), np.nan)
    res = own - render(l, ty.T)
    for i, k in enumerate(l['k']):
        has = k >= 0 and dotted(ty.sorts[k])
        D = np.clip(ty.T[k][:top], 0, None) if has else roman
        if k < 0 or not has and np.clip(ty.T[k][:top], 0, None).sum() > .1 * D.sum():
            continue
        x, D2 = l['xi'][i], (D ** 2).sum()
        a = own if has else res
        reach = range(x - 3, x + 4) if has else range(x - int(ty.q[k]), x + int(ty.r[k]) + 1)
        out[i] = max((float((a[EDGE + d:EDGE + d + top, X - HALF:X + HALF + 1] * D).sum() / D2)
                      for d in range(-2, 3) for X in reach if HALF <= X < a.shape[1] - HALF), default=0)
    return out


def score(l: dict, ty: Type) -> dict:
    """For each letter: how much better another sort fits (`margin`, `other`)
    and how much of the letter the ink bears out (`held`, 1 all, 0 none); and
    the ink no letter accounts for (`loose`: gain, sort, place)."""
    T, F = ty.T, ty.T.reshape(len(ty.sorts), -1)
    E = (F ** 2).sum(1)
    res = _own(l) - render(l, T)
    n = len(l['k'])
    margin, held, other = np.full(n, np.nan), np.full(n, np.nan), [''] * n
    slanted = np.array([x[-1] if x[-1] in STYLES else '' for x in ty.sorts])
    raised = np.array([x[-1] == RAISED for x in ty.sorts])
    letter = np.array([x[0].isalpha() for x in ty.sorts])
    free, alien, tr = np.full(n, np.nan), np.full(n, np.nan), tracking(l, ty)
    rare = (ty.seen < MIN_CHECK) if getattr(ty, 'seen', None) is not None else np.zeros(len(ty.sorts), bool)
    for i, k in enumerate(l['k']):
        if k < 0:
            continue
        x, d = l['xi'][i], l['dy'][i]
        _draw(res, T[k], x, EDGE + d)
        best, fits = np.full(len(E), np.inf), np.full(len(E), np.inf)      # anywhere near; in the room there is
        for dd in range(max(-2, d - 1), min(2, d + 1) + 1):
            for X in range(x - 4, x + 5):
                if HALF <= X < res.shape[1] - HALF:
                    p = res[EDGE + dd:EDGE + dd + H, X - HALF:X + HALF + 1].ravel()
                    u = E - 2 * (F @ p)
                    best = np.minimum(best, u)
                    fits = np.minimum(fits, np.where(room(l, ty, i, X, tr[i]), u, np.inf))
        _draw(res, -T[k], x, EDGE + d)
        mine = best[k]
        held[i] = -mine / E[k]
        best[k] = fits[k] = np.inf
        best[rare] = fits[rare] = np.inf           # a sort seen too seldom does not judge another
        if letter[k]:
            best[letter & (slanted != slanted[k])] = fits[letter & (slanted != slanted[k])] = np.inf
        best[raised != raised[k]] = fits[raised != raised[k]] = np.inf      # a note number is judged against note numbers
        w = int(best.argmin())
        free[i], other[i] = (mine - best[w], ty.sorts[w]) if np.isfinite(best[w]) else (-np.inf, '')
        margin[i] = mine - fits.min() if np.isfinite(fits.min()) else -np.inf
        if margin[i] > SWAP:
            other[i] = ty.sorts[int(fits.argmin())]
        lo, hi = x - int(ty.q[k]), x + int(ty.r[k]) + 1
        alien[i] = np.clip(res[EDGE + 6:EDGE + UP + 12, lo:hi] - .25, 0, None).sum() / E[k]
    loose = []
    r = res.copy()
    for _ in range(6):
        mass = np.convolve(np.clip(r[EDGE + 6:-EDGE - 4], 0, 1).sum(0), np.ones(15), 'same')
        mass[:HALF] = mass[-HALF:] = 0
        top = None
        for X in {int(v) for v in np.argsort(-mass)[:40]}:
            if not HALF <= X < r.shape[1] - HALF:
                continue
            for dd in (-1, 0, 1):
                g = 2 * (F @ r[EDGE + dd:EDGE + dd + H, X - HALF:X + HALF + 1].ravel()) - E
                g[rare] = -np.inf
                w = int(g.argmax())
                if top is None or g[w] > top[0]:
                    top = (float(g[w]), w, X, dd)
        if top is None or top[0] < 6:
            break
        loose.append((top[0], ty.sorts[top[1]], top[2]))
        _draw(r, -T[top[1]], top[2], EDGE + top[3])
    return {'margin': margin, 'free': free, 'alien': alien, 'held': held, 'other': other, 'loose': loose, 'dot': dots(l, ty), 'tight': tight(l, ty)}


def parts(T: np.ndarray, faint: float = .2) -> list[list[np.ndarray]]:
    """Each sort's picture, and every run of the parts that columns with no more than `faint` ink hold
    apart.  A sort learned from few copies can keep a grey stroke of the letters that stood beside it:
    as a look-alike it is tried without that too, or a wrong letter would beat a spoilt picture of the right one."""
    out = []
    for t in T:
        on = np.flatnonzero(t.max(0) > faint)
        cut = np.split(on, np.flatnonzero(np.diff(on) > 1) + 1) if len(on) else []
        runs = [t]
        for a in range(len(cut)):
            for b in range(a, len(cut)):
                if b - a + 1 < len(cut):
                    p, x, y = np.zeros_like(t), max(0, cut[a][0] - 1), cut[b][-1] + 2
                    p[:, x:y] = t[:, x:y]
                    if (p ** 2).sum() > .2 * (t ** 2).sum():
                        runs.append(p)
        out.append(runs)
    return out


def _pieces(sort: str) -> int:
    """How many pieces the form is made of: an i has two, an ü three; in a plain type an fi is not joined."""
    c = sort.rstrip(STYLES + RAISED)
    if c in LIGATURES:
        return len(c) + c.count('i')
    d = unicodedata.normalize('NFD', c)
    n = 2 if d[0] in 'ij!?:;"“”' else 1
    return n + sum({'\u0308': 2, '\u0327': 0}.get(m, 1) for m in d[1:])


def spoilt(t: np.ndarray, sort: str, faint: float = .15, least: float = .02) -> str:
    """What is wrong with a sort's picture, for a count of copies does not show it: 'jumbled' where it
    falls into three pieces more than the form has, 'beside' where a piece of another letter stands
    beside it, '' where nothing is.  A hairline too thin to show makes a piece or two more, one over the other."""
    whole = least * float((t ** 2).sum())
    cols = np.flatnonzero(t.max(0) > faint)
    runs = [c for c in np.split(cols, np.flatnonzero(np.diff(cols) > 1) + 1) if (t[:, c] ** 2).sum() > whole] if len(cols) else []
    on = np.pad(t > faint, 1)
    lab = np.where(on, np.arange(on.size).reshape(on.shape), 0)
    while True:                                          # each piece takes the highest number in it
        m = np.maximum.reduce([np.roll(lab, (a, b), (0, 1)) for a in (-1, 0, 1) for b in (-1, 0, 1)]) * on
        if (m == lab).all():
            break
        lab = m
    n = int((np.bincount(lab[1:-1, 1:-1].ravel(), (t ** 2).ravel())[1:] > whole).sum())
    if n >= _pieces(sort) + 3:
        return 'jumbled'
    wide = len(sort.rstrip(STYLES + RAISED)) if sort.startswith(LIGATURES) else 2 if sort[0] in '"“”' else 1
    return 'beside' if len(runs) > wide else ''


def _bears(res: np.ndarray, sorts: list[np.ndarray], at: list[int], d: int, seen: dict, reach: int = 4,
           closer: int = W) -> float:
    """How much of the ink `res` these `sorts` account for, set side by side, each within `reach`
    pixels of its place in `at` and all within a row of `d`: the energy of the ink their picture takes
    up at the inking that suits it best, so a pale or heavy letter is not held against its shape.
    Every setting is tried but those that put two neighbours more than `closer` pixels nearer than
    they stand in `at`.  `seen` keeps the patches of ink cut so far."""
    best, n = 0., len(sorts)
    X = [np.arange(max(HALF, x - reach), min(res.shape[1] - HALF - 1, x + reach) + 1) for x in at]
    if not all(len(x) for x in X):
        return best
    full = sum(float((t ** 2).sum()) for t in sorts)
    for a in range(n - 1):                              # what two neighbours share where they overlap
        step = X[a + 1][None] - X[a][:, None]
        both = {int(s): 2 * float((sorts[a][:, max(0, s):W + min(0, s)] * sorts[a + 1][:, max(0, -s):W - max(0, s)]).sum())
                for s in np.unique(step) if abs(s) < W}
        near = at[a + 1] - at[a] - closer
        full = full + np.array([both.get(int(s), 0.) if s >= near else np.inf for s in step.ravel()]).reshape(
            [len(x) if m in (a, a + 1) else 1 for m, x in enumerate(X)])
    for dd in range(max(-2, d - 1), min(2, d + 1) + 1):
        got = 0.
        for m, t in enumerate(sorts):
            key = (dd, int(X[m][0]), int(X[m][-1]))
            if key not in seen:
                seen[key] = np.stack([res[EDGE + dd:EDGE + dd + H, x - HALF:x + HALF + 1].ravel() for x in X[m]])
            got = got + (seen[key] @ t.ravel()).reshape([-1 if m == q else 1 for q in range(n)])
        best = max(best, float((np.maximum(got, 0) ** 2 / np.maximum(full, 1e-6)).max()))
    return best


CLOSER = 3              # metal type does not overlap: r and n set over one another would pass for any m


def contest(l: dict, ty: Type, i: int, j: int, other: list[str], res: np.ndarray, kept: dict, seen: dict) -> tuple[float, float]:
    """The letters i..j-1 of the line against the sorts `other` set in their place, on the line's own
    ink (`res`: what the line's letters leave of it).  Returns (how much more of the ink the text's
    letters account for, that as a share of what it is where the print is the text's letters, whole
    and clean): 1 is a clean print of the text, 0 as like one as the other, below 0 more like the
    other.  `kept` holds what is the same for the whole column, `seen` for the line."""
    if 'parts' not in kept:
        kept['parts'] = parts(ty.T)
    mine, new = [int(k) for k in l['k'][i:j]], [ty.idx[c] for c in other]
    at, d = [int(x) for x in l['xi'][i:j]], int(l['dy'][i])
    # side by side as the type sets them, in the middle of the room; as far to either side as brings
    # their edges level, for L is as like I on its stem as in its middle
    lo, hi = at[0] - ty.q[mine[0]], at[-1] + ty.r[mine[-1]]
    put = np.cumsum([0.] + [ty.r[a] + ty.q[b] for a, b in zip(new, new[1:])])
    side = (hi - lo - ty.q[new[0]] - ty.r[new[-1]] - put[-1]) / 2
    put = [int(round(x)) for x in put + lo + ty.q[new[0]] + side]
    # and as far as the middle of the text's letters: a ] set for a [ stands where the stem is, not its room
    reach = 4 + min(14, max(int(abs(side) + 1), abs(put[0] + put[-1] - at[0] - at[-1]) // 2 + 1))
    if (i, j) not in seen:
        bare = res.copy()
        for n in range(i, j):
            _draw(bare, ty.T[l['k'][n]], l['xi'][n], EDGE + l['dy'][n])
        seen[i, j] = bare, {}

    def beats(ink, cut, off, d):
        ways = [[p] for p in kept['parts'][new[0]]] if len(new) == 1 else [[ty.T[k] for k in new]]
        return _bears(ink, [ty.T[k] for k in mine], [x + off for x in at], d, cut) - max(
            _bears(ink, w, [x + off for x in put], d, cut, reach, CLOSER) for w in ways)
    by = beats(*seen[i, j], 0, d)
    key = (tuple(mine), tuple(new), tuple(x - at[0] for x in at), tuple(x - at[0] for x in put), reach)
    if key not in kept:                     # the same contest where the ink is the text's own sorts
        clean, off = np.zeros((res.shape[0], 8 * W), np.float32), 3 * W - at[0]
        for k, x in zip(mine, at):
            _draw(clean, ty.T[k], x + off, EDGE)
        kept[key] = beats(clean, {}, off, 0)
    return by, by / max(kept[key], 1e-6)


def left_over(l: dict, ty: Type, marks: list[str], res: np.ndarray) -> tuple[float, str]:
    """The mark that the ink the line's letters leave (`res`) looks most like, and how much of that
    mark's ink is there: 1 is a whole mark that the text leaves out, 0 is clean paper."""
    S = [(p, c) for c in marks for p in parts(ty.T[[ty.idx[c]]])[0]]
    lo, hi = max(HALF, int(l['xi'].min()) - HALF), min(res.shape[1] - HALF - 1, int(l['xi'].max()) + HALF)
    if not S or hi < lo:
        return 0., ''
    marks, S = [c for _, c in S], np.stack([p for p, _ in S])
    wide = np.flatnonzero(S.max((0, 1)) > .02)
    a, b = int(wide[0]), int(wide[-1]) + 1
    S = S[:, :, a:b].reshape(len(marks), -1)
    whole, best = np.maximum((S ** 2).sum(1), 1e-6), (0., '')
    for d in range(-2, 3):
        ink = np.lib.stride_tricks.sliding_window_view(res[EDGE + d:EDGE + d + H], b - a, axis=1)[:, lo - HALF + a:hi - HALF + a + 1]
        got = ink.transpose(1, 0, 2).reshape(hi - lo + 1, -1) @ S.T / whole
        k = int(got.max(0).argmax())
        best = max(best, (float(got[:, k].max()), marks[k]))
    return best


PAPER = .12             # ink fainter than this is the paper's own tone


def beside(l: dict, ty: Type, words: list[tuple[int, int]], res: np.ndarray) -> list[tuple[float, int]]:
    """The ink on the paper beside each word (`words`: first and last letters) that no letter accounts
    for, on the side that has more, as a share of a usual letter's ink on this line; and the narrower
    space to the words on both sides, in pixels."""
    known = ty.T[ty.count >= MIN_CHECK] if (ty.count >= MIN_CHECK).any() else ty.T
    on = np.flatnonzero(np.quantile(known.max(2), .9, axis=0) > .2)       # the rows this line prints on, not the next one's
    band = res[EDGE + max(0, int(on[0]) - 1):EDGE + int(on[-1]) + 2] if len(on) else res[EDGE:EDGE + H]
    ink = np.where(band > PAPER, band, 0).sum(0)
    usual = max(float(np.median([ty.T[k].sum() for k in l['k'] if k >= 0] or [1.])), 1e-6)
    left = [int(l['xi'][a] - ty.q[l['k'][a]]) for a, _ in words]
    right = [int(l['xi'][b - 1] + ty.r[l['k'][b - 1]]) for _, b in words]
    out = []
    for n, (a, b) in enumerate(zip(left, right)):
        lo = right[n - 1] if n else a - HALF
        hi = left[n + 1] if n + 1 < len(words) else b + HALF
        out.append(max(float(ink[max(0, min(x, y) - 1):max(x, y) + 2].sum()) for x, y in ((lo, a), (b, hi))) / usual)
        out[-1] = out[-1], min(a - lo, hi - b)
    return out


def _body(S: np.ndarray) -> tuple[int, int]:
    """The first and last row of the letter's largest piece from top to foot: of an i, its stem."""
    on = np.flatnonzero(S.max(1) > .2)
    if not len(on):
        return 0, H - 1
    run = max(np.split(on, np.flatnonzero(np.diff(on) > 1) + 1), key=len)
    return int(run[0]), int(run[-1])


def unlike(l: dict, ty: Type) -> list[tuple[float, float]]:
    """How far each letter's ink is from its own learned picture at the worst spot, three pixels
    square: 0 the same, 1 a stroke there that the picture lacks, or none where it has one.  Twice:
    anywhere on the letter, and only above and below its body, where an accent stands."""
    res, out = _own(l) - render(l, ty.T), []
    for k, x, d in zip(l['k'], l['xi'], l['dy']):
        if k < 0 or not HALF < x < res.shape[1] - HALF - 1:
            out.append((1., 1.))
            continue
        S, a, b = ty.T[k], max(0, HALF - int(ty.q[k]) - 2), HALF + int(ty.r[k]) + 3
        _draw(res, S, x, EDGE + d)
        best = None
        for dd in (-1, 0, 1):
            for dx in (-1, 0, 1):
                p, s = res[EDGE + d + dd:EDGE + d + dd + H, x + dx - HALF:x + dx + HALF + 1][:, a:b], S[:, a:b]
                if p.shape == s.shape:
                    off = p * min(1.6, max(.6, float((p * s).sum() / ((p * p).sum() + 1e-6)))) - s     # at its own inking
                    if best is None or (off ** 2).sum() < best[0]:
                        best = float((off ** 2).sum()), off
        _draw(res, -S, x, EDGE + d)
        if best is None:
            out.append((1., 1.))
            continue
        off, (top, foot) = np.abs(np.lib.stride_tricks.sliding_window_view(best[1], (3, 3)).mean((2, 3))), _body(S)
        out.append((float(off.max()), float(max(off[:max(0, top - 3)].max(initial=0), off[foot + 2:].max(initial=0)))))
    return out


SWAP, HELD, LOOSE = 4., .45, 14.      # SWAP 4, not 6: Bonitz then catches 223 of 237 stops set for commas, not 200
ROOM = 7                # pixels a letter may stand off the place its neighbours give it
DOT = .5                # half a dot: less is none, more is one
ALIEN = .1              # foreign ink, as a share of the letter: more than a worn letter shows
MIN_CHECK = 5           # a sort seen fewer times is drawn, but not trusted to judge


def span(l: dict, whole: tuple[int, int]) -> tuple[int, int]:
    """The part of the line to show and judge: its column's edges where the page has two columns
    (`whole` where it has none), widened to take in the ink the OCR read on this line, so a
    headword set out into the margin is neither cut off its picture nor passed over, even where
    the text leaves it out.  The OCR's places, not the text's: a text with more letters than the
    ink has some placed at the strip's end, which would open it to the gutter."""
    lo, hi = l.get('edge', whole)
    gx = l.get('gx', ())
    if 'edge' in l and len(gx):
        lo, hi = min(lo, int(min(gx)) - HALF), max(hi, int(max(gx)) + HALF)
    return lo, hi


def flags(l: dict, s: dict, swap=SWAP, held=HELD, loose=LOOSE,
          count=None) -> list[dict]:
    out = []
    for i, c in enumerate(l['ch']):
        x = int(l['xi'][i])
        if l['k'][i] < 0 or count is not None and count[l['k'][i]] < MIN_CHECK:
            out.append({'kind': 'unseen', 'i': i, 'x': x, 'has': c, 'fits': '', 'by': 0.})
        elif s['margin'][i] > swap:
            out.append({'kind': 'swap', 'i': i, 'x': x, 'has': c, 'fits': s['other'][i], 'by': float(s['margin'][i])})
        elif s['free'][i] > swap:
            kind = 'worn' if s['alien'][i] < ALIEN and s['held'][i] >= held / 2 else 'swap'
            out.append({'kind': kind, 'i': i, 'x': x, 'has': c, 'fits': s['other'][i], 'by': float(s['free'][i])})
            if kind == 'worn' and ((s['dot'][i] < DOT) if dotted(c) else (s['dot'][i] > DOT)):
                out.append({'kind': 'dot', 'i': i, 'x': x, 'has': c, 'fits': '' if dotted(c) else 'i', 'by': float(s['dot'][i])})
        elif s['held'][i] < held:
            out.append({'kind': 'extra', 'i': i, 'x': x, 'has': c, 'fits': '', 'by': float(1 - s['held'][i])})
        elif (s['dot'][i] < DOT) if dotted(c) else (s['dot'][i] > DOT):
            out.append({'kind': 'dot', 'i': i, 'x': x, 'has': c, 'fits': '' if dotted(c) else 'i', 'by': float(s['dot'][i])})
    marked = {f['i'] for f in out if f['kind'] not in ('unseen', 'worn')}
    for i, short in s['tight']:
        if not marked & {i, i + 1}:
            out = [f for f in out if f['i'] not in (i, i + 1)]
            out.append({'kind': 'tight', 'i': i, 'x': int(l['xi'][i]), 'has': l['ch'][i] + l['ch'][i + 1], 'fits': '', 'by': float(short)})
    lo, hi = span(l, (0, l['P'].shape[1]))      # outside it: the gutter and line numbers past the line's ink
    blind = [int(x) for x, k in zip(l['xi'], l['k']) if k < 0]
    for g, c, x in s['loose']:
        if g > loose and lo <= x <= hi and all(abs(x - b) > 30 for b in blind):
            i = int(np.abs(l['xi'] - x).argmin())
            out.append({'kind': 'missing', 'i': i, 'x': int(x), 'has': '', 'fits': c, 'by': float(g)})
    return sorted(out, key=lambda f: f['x'])
