"""Learn the type, check lines against it, and measure the check with planted errors.

Taken from the John of St. Thomas measure (aristotle-reader, `docs/jst/overlay/measure.py`).
"""
from __future__ import annotations

import collections
import random
import re

from . import typefit as tf

NEAR = 45            # a flag this close to a planted error (about two letters) catches it
PAIRS = {'c': 'e', 'e': 'c', 'u': 'n', 'n': 'u', 'b': 'h', 'h': 'b', 'i': 'l', 'l': 'i', 't': 'r', 'r': 't',
         'a': 'o', 'o': 'a', 's': 'a', 'd': 'a', 'm': 'n', 'q': 'g', 'æ': 'œ', 'f': 't', 'v': 'y', 'p': 'q'}
KINDS = ('letter', 'stop', 'digit', 'drop', 'add', 'one for two', 'two for one')


def learn(columns: list[list[dict]], log=lambda *a: None) -> tf.Type:
    """The type from the lines marked `use`: the common sorts first, then the rare ones."""
    ty = tf.learn(columns, log=log)
    ty.T = tf.tidy(ty.T)
    lack = {s for c in columns for l in c if l['use'] for s in l['ch']} - set(ty.sorts)
    if lack:
        ty = tf.extend(ty, [c for c in columns if any(l['use'] and lack & set(l['ch']) for l in c)], log=log)
        ty.T = tf.tidy(ty.T)
    return ty


def flags(l: dict, ty: tf.Type, all_kinds: bool = False) -> list[dict]:
    """The line's flags.  'unseen' and 'worn' say nothing about the text and are left out unless asked for."""
    F = tf.flags(l, tf.score(l, ty), count=ty.seen)
    return F if all_kinds else [f for f in F if f['kind'] not in ('unseen', 'worn')]


def check(columns: list[list[dict]], ty: tf.Type) -> list[tuple[list[dict], tf.Type]]:
    """Set each column; returns (column, the type as that column prints it)."""
    ty = tf.Type(ty.sorts, ty.T, ty.off, ty.r, ty.q, ty.count, ty.ratio, checking=True)
    return [(c, tf.set_column(c, ty)) for c in columns]


def plant(text: str, kind: str, rng: random.Random):
    """(text with one error, where, what was done, (start, end) of the change in the new text) or
    None.  For a dropped letter the span takes in the letters on both sides of the hole.  The text is
    put in NFC first, the form `sorts_in` counts places in."""
    text = tf.nfc(text)
    ch = [i for i, c in enumerate(text) if not c.isspace()]
    if kind == 'drop':          # from a word of two letters or more, so the words keep their numbers
        bare = lambda i: text[i].isalpha() and not tf._mark(text[i])
        before = lambda i: next((j for j in range(i - 1, -1, -1) if not tf._mark(text[j])), None)
        after = lambda i: next((j for j in range(i + 1, len(text)) if not tf._mark(text[j])), None)
        ok = [i for i in ch if bare(i) and any(j is not None and bare(j) for j in (before(i), after(i)))]
        if not ok:
            return None
        i = rng.choice(ok)
        j = i + 1
        while j < len(text) and tf._mark(text[j]):           # its marks go with it
            j += 1
        return text[:i] + text[j:], i, f'{text[i:j]}->', (max(0, i - 1), i + 1)
    if kind == 'add':
        ok = [i for i in ch if text[i].isalpha()]
        if not ok:
            return None
        i, c = rng.choice(ok), rng.choice('aeiounst')
        return text[:i] + c + text[i:], i, f'->{c}', (i, i + 1)
    if kind in ('one for two', 'two for one'):        # the strokes agree, only a dot differs
        at = [(m.start(), m.group()) for m in re.finditer('in|ri' if kind == 'one for two' else 'm|n', text)]
        if not at:
            return None
        i, w = rng.choice(at)
        c = {'in': 'm', 'm': 'in', 'ri': 'n', 'n': 'ri'}[w]
        return text[:i] + c + text[i + len(w):], i, f'{w}->{c}', (i, i + len(c))
    ok = [i for i in ch if {'stop': text[i] in '.,', 'digit': text[i].isdigit(), 'letter': text[i] in PAIRS}[kind]]
    if not ok:
        return None
    i = rng.choice(ok)
    if kind == 'stop':
        c = {'.': ',', ',': '.'}[text[i]]
    elif kind == 'digit':
        c = rng.choice([d for d in '0123456789' if d != text[i]])
    else:
        c = PAIRS[text[i]]
    return text[:i] + c + text[i + 1:], i, f'{text[i]}->{c}', (i, i + 1)


def fresh(F: list[dict], base: list[dict]) -> list[dict]:
    """The flags that were not there before the error was planted."""
    return [f for f in F if not any(f['kind'] == b['kind'] and f['has'] == b['has'] and f['fits'] == b['fits']
                                    and abs(f['x'] - b['x']) <= 8 for b in base)]


def reset(l: dict, text: str, here: tf.Type) -> None:
    """The line set afresh with another text, the column's inking kept."""
    tf.set_text(l, text)
    tf.place(l, here.idx, here.off)
    tf.fit(l, here.T, here.r, here.q, here.idx, (('guess', 2), ('chain', 2)))


def sorts_in(text: str, span: tuple[int, int], loose=()) -> list[int]:
    """The sorts of `text` (numbered as `typefit.split` numbers them) that overlap characters
    span[0]..span[1] of it."""
    out, k = [], 0
    for n, m in enumerate(re.finditer(r'\S+', tf.nfc(text))):
        for i, g in tf.word_sorts(m.group(), n not in loose):
            a, b = m.start() + i, m.start() + i + len(g)
            if a < span[1] and b > span[0]:
                out.append(k)
            k += 1
    return out


def changed(a: str, b: str, loose=()) -> list[int]:
    """The sorts of `b` that differ from `a`'s; for letters left out, those on both sides of the hole."""
    A, B = tf.split(a, loose)[0], tf.split(b, loose)[0]
    if not B:
        return []
    return sorted({min(k, len(B) - 1)
                   for t, _, _, j0, j1 in tf.difflib.SequenceMatcher(None, A, B, autojunk=False).get_opcodes()
                   if t != 'equal' for k in (range(j0, j1) if j1 > j0 else (max(0, j0 - 1), j0))})


def measure(columns: list[list[dict]], ty: tf.Type, kinds=KINDS, seed: int = 1, log=lambda *a: None) -> dict:
    """On lines marked `use` (text known right): flags raised with nothing wrong, then one planted
    error at a time of each kind, counted as caught if a new flag falls within NEAR pixels."""
    rng = random.Random(seed)
    hit, tried, missed = collections.Counter(), collections.Counter(), collections.defaultdict(list)
    false, lines = [], 0
    for col, here in check(columns, ty):
        for l in col:
            if not l['use']:
                continue
            lines += 1
            text = l['text']
            false += [(l['id'], f['kind'], f['has'], f['fits']) for f in flags(l, here)]
            reset(l, text, here)
            own = flags(l, here)
            for kind in kinds:
                g = plant(text, kind, rng)
                if not g:
                    continue
                reset(l, g[0], here)
                x = [l['xi'][k] for k in sorts_in(g[0], g[3], l.get('loose', ())) if k < len(l['xi'])]
                tried[kind] += 1
                if any(min(abs(f['x'] - v) for v in x) <= NEAR for f in fresh(flags(l, here), own)):
                    hit[kind] += 1
                else:
                    missed[kind].append(g[2])
            reset(l, text, here)
        log(f'{col[0]["col"] if col else ""}: {lines} lines so far')
    return {'columns': len(columns), 'lines': lines, 'false': false,
            'caught': dict(hit), 'planted': dict(tried), 'missed': {k: v for k, v in missed.items()}}


def report(m: dict) -> str:
    if not m['lines']:
        return 'no lines with checked text: nothing was measured'
    out = [f"{m['columns']} columns, {m['lines']} lines with checked text",
           f"false flags: {len(m['false'])}, {len(m['false']) / max(1, m['columns']):.1f} a column"]
    for k in KINDS:
        n = m['planted'].get(k, 0)
        if not n:
            out.append(f"{k:12} not planted: no place for it in these lines")
            continue
        miss = collections.Counter(m['missed'].get(k, [])).most_common(6)
        out.append(f"{k:12} caught {m['caught'].get(k, 0)} of {n}" + (f"   missed: {miss}" if miss else ''))
    return '\n'.join(out)
