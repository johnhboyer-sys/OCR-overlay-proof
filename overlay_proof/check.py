"""Learn the type, check lines against it, and measure the check with planted errors.

Taken from the John of St. Thomas measure (aristotle-reader, `docs/jst/overlay/measure.py`).
"""
from __future__ import annotations

import collections
import random
import re
import unicodedata

from . import typefit as tf

NEAR = 45            # a flag this close to a planted error (about two letters) catches it
PAIRS = {'c': 'e', 'e': 'c', 'u': 'n', 'n': 'u', 'b': 'h', 'h': 'b', 'i': 'l', 'l': 'i', 't': 'r', 'r': 't',
         'a': 'o', 'o': 'a', 's': 'a', 'd': 'a', 'm': 'n', 'q': 'g', 'æ': 'œ', 'f': 't', 'v': 'y', 'p': 'q'}
KINDS = ('letter', 'stop', 'digit', 'drop', 'add', 'one for two', 'two for one')

# Forms that can be taken for one another, for `remake`.  Every form on a row looks like every other
# form on that row, both ways; a form on several rows looks like all of theirs.  PAIRS is added to
# it.  A letter or mark that stands nowhere here has no known look-alikes, and its line is not remade.
LOOKALIKES = (
    'I l 1 [ ] | ! i j', 'I J', 'j J', 'I T', '( [', ') ]', '? !',
    'O 0 o Q', 'O C G D', '5 S s', '8 B 3 6', '8 &', 'P R B', 'E F', 'U V', 'V Y', 'M N H', 'H K', 'A 4', 'T 7', 'L I',
    '0 1 2 3 4 5 6 7 8 9',                      # no word tells a wrong digit
    'c e', 'h b', 'h k', 'u n', 'v y', 'f t ſ', 'g 9', 'b 6', 'æ œ', 'Æ Œ', 'x z',
    'c C', 'k K', 'p P', 'u U', 'v V', 'w W', 'x X', 'y Y', 'z Z', 'z 2',         # one shape, two sizes
    'rn m', 'cl d', 'vv w', 'VV W', 'in m', 'ni m', 'ri n', 'ii n', 'ii u', 'li h', 'ae æ', 'oe œ', 'AE Æ', 'OE Œ',
    '. ,', ': ;', '- – —', "' ‘ ’", '" “ ”',
    'a á à â ä ã å', 'e é è ê ë', 'i í ì î ï', 'o ó ò ô ö õ', 'u ú ù û ü', 'c ç', 'n ñ', 'y ý ÿ',
    'A Á À Â Ä Ã Å', 'E É È Ê Ë', 'I Í Ì Î Ï', 'O Ó Ò Ô Ö Õ', 'U Ú Ù Û Ü', 'C Ç', 'N Ñ', 'Y Ý',
)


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


def _looks() -> dict[str, list[str]]:
    out = collections.defaultdict(set)
    for row in [r.split() for r in LOOKALIKES] + [list(p) for p in PAIRS.items()]:
        for f in row:
            out[f].update(g for g in row if g != f)
    return {f: sorted(g) for f, g in out.items()}


LOOKS = _looks()


def rivals(l: dict, sorts=()) -> list[tuple[int, int, str, list[str]]]:
    """Each way the line's text could be a look-alike's: (i, j, the look-alike as text, the sorts
    that would stand in place of letters i..j-1).  Put in as text and parted into sorts again, so
    that ti for fi, or m for the in of fin, is judged with its ligature.  Accented forms the table
    lacks (ā, ŏ) count too where they are among `sorts`, the sorts learned."""
    bare = lambda c: unicodedata.normalize('NFD', c)[0]
    marked = collections.defaultdict(set)
    for c in sorts:
        if len(c) == 1 and c not in LOOKS and c.isalpha():
            marked[bare(c)].add(c)
    out, at = [], 0
    for n, w in enumerate(tf.nfc(l['text']).split()):
        lig = n not in l.get('loose', ())
        old = [s for _, s in tf.word_sorts(w, lig)]
        names = l['ch'][at:at + len(old)]
        for a in range(len(w)):
            for f in {w[a:a + 1], w[a:a + 2]} & set(LOOKS):
                if a + len(f) < len(w) and tf._mark(w[a + len(f)]):
                    continue                                   # its mark goes with it: another letter
                for g in LOOKS[f] + sorted(marked.get(bare(f), ()) if len(f) == 1 else ()):
                    new = [s for _, s in tf.word_sorts(w[:a] + g + w[a + len(f):], lig)]
                    i = 0
                    while i < min(len(old), len(new)) - 1 and old[i] == new[i]:
                        i += 1
                    e = 0
                    while e < min(len(old), len(new)) - i - 1 and old[-1 - e] == new[-1 - e]:
                        e += 1
                    j = len(old) - e
                    style = names[i][len(old[i]):]             # a look-alike of an italic letter is italic
                    put = [s + style if style and (s[0].isalpha() or style == tf.RAISED) else s for s in new[i:len(new) - e]]
                    out.append((at + i, at + j, g, put))
        at += len(old)
    return out


# Set on books kept apart from those that measure the rule, ODD, STANDS and STRAY on real ones: docs/remake-rule.md
ENOUGH = 10             # a look-alike seen fewer times is too poorly drawn to be ruled out by
BEATS, SHARE = 2., .4   # a letter beats a look-alike by this much ink, and by this share of a clean print's lead
# (text, print) that no margin tells apart: the joins of an m are thin, and wear breaks them; a smeared l fills an I
UNSETTLED = {('rn', 'm'), ('I', 'l')}
ODD = .32               # a letter this far from its own picture is too worn to be sure of, or may be one never learned
STANDS = .25            # and so may one with this much ink above or below it, where an accent stands
STRAY = .1              # so much ink beside a word, in letters, is a letter or mark the text lost from its edge
GAP = 4                 # pixels: with less space than this beside a word, the next word may stand on a letter it lost
BETWEEN = ('missing', 'tight', 'extra')       # flags about a place between two letters, not about one letter
BLANK = .5              # so much of a mark's ink, with no letter to account for it, is a mark the text leaves out


def _listed(c: str) -> bool:
    c = c.rstrip(tf.STYLES + tf.RAISED)
    return all(x in LOOKS for x in (c if c in tf.LIGATURES else [c]))


def _spoilt(c: str, ty: tf.Type) -> str:
    kept = ty.__dict__.setdefault('kept', {}).setdefault('spoilt', {})
    if c not in kept:
        kept[c] = tf.spoilt(ty.T[ty.idx[c]], c) if c in ty.idx else ''
    return kept[c]


def learned(c: str, ty: tf.Type) -> int:
    """How many copies of the character the type was learned from, in any style."""
    return sum(int(n) for s, n in zip(ty.sorts, ty.seen) if s.rstrip(tf.STYLES + tf.RAISED) == c)


def unsettled(has: list[str], g: str) -> bool:
    return (''.join(c.rstrip(tf.STYLES + tf.RAISED) for c in has), g) in UNSETTLED


def _stands_out(has: str, g: str) -> bool:
    """Whether the look-alike `g` always has ink above or below where `has` has any: an accent, or a
    form taller or deeper.  A worn accent can be too faint for ODD, and stands clear of the letter."""
    return (len(g) == 1 and g != has and unicodedata.normalize('NFD', g)[0] == has
            or has == 'i' and g in ('j', '[', ']', '|') or has == 't' and g == 'ſ')


def unlike(l: dict, ty: tf.Type) -> list[tuple[float, float]]:
    """`typefit.unlike`, worked out once for the line as it is set."""
    key = tuple(l['ch']), tuple(l['xi']), id(ty)
    if l.get('unlike', (None,))[0] != key:
        l['unlike'] = key, tf.unlike(l, ty)
    return l['unlike'][1]


def contests(l: dict, ty: tf.Type) -> list[tuple]:
    """Every letter of the line against each of its look-alikes: (i, j, the look-alike, seen, by, share).
    `seen` is how often the least seen sort of the two was learned from, 0 if one never was, or came
    out jumbled (a thin styled sort counts as never, for the check sets it as its roman sort); `by` and `share` are as
    `typefit.contest` gives them, None where `seen` is 0."""
    def seen(s):
        n = int(ty.seen[ty.sorts.index(s)]) if s in ty.sorts else 0
        return 0 if n < tf.STYLED_MIN and s[-1] in tf.STYLES + tf.RAISED or n and _spoilt(s, ty) == 'jumbled' else n
    known, res, out, cut = {}, tf._own(l) - tf.render(l, ty.T), [], {}
    kept = ty.__dict__.setdefault('kept', {})
    for i, j, g, put in rivals(l, ty.sorts):
        for s in put + l['ch'][i:j]:
            if s not in known:
                known[s] = seen(s)
        n = min(known[s] for s in put + l['ch'][i:j])
        out.append((i, j, g, n, *(tf.contest(l, ty, i, j, put, res, kept, cut) if n else (None, None))))
    return out


def left_out(l: dict, ty: tf.Type) -> tuple[float, str]:
    """Blank paper is a look-alike too: how much of a mark's ink stands where the text has none, and the mark."""
    marks = [s for s, n in zip(ty.sorts, ty.seen) if n and s in LOOKS and not s.isalnum()]
    return tf.left_over(l, ty, marks, tf._own(l) - tf.render(l, ty.T))


def remake(l: dict, ty: tf.Type, second: str | None = None, need_second: bool = True,
           absent: str = '') -> tuple[bool, list[str]]:
    """Whether the line may be printed again from the learned type in place of its scan, and why not.
    Only where nothing speaks against the text: a wrong letter in clean type shows no sign of it.
      flag            the check has a flag on the line, `worn` aside
      look-alike      one of a letter's look-alikes (LOOKALIKES) was never learned, or too seldom, so
                      nothing shows that the ink is not that one
      picture         the learned picture of a letter of the line has a piece of another letter in it,
                      or the letter is more than ODD off its picture
      margin          a letter does not beat a look-alike clearly enough on this line's ink, or ink
                      that no letter accounts for could be a mark the text leaves out
      second reading  another OCR's reading of the line (`second`) differs, or there is none;
                      need_second=False leaves this one out, for measuring
    `absent` holds the characters the book is taken never to print, or seldom (`characters`).  They
    need not be learned, but a letter that could be one of them must be close to its own picture: no more than
    ODD off it, and where the other would have ink above or below the letter, no more than STANDS there.
    Every reason starts with one of these names.  `ty` is the type as the column prints it (`check`)."""
    why = [w for _, _, w in _against(l, ty, absent)]
    ink, mark = left_out(l, ty)
    if ink > BLANK:
        why.append(f'margin: ink the text leaves out could be {mark!r}')
    if need_second:
        even = lambda s: ' '.join(tf.nfc(s).split())
        if second is None:
            why.append('second reading: none given')
        elif even(second) != even(l['text']):
            why.append(f'second reading: differs, {even(second)!r}')
    return not why, why


def _against(l: dict, ty: tf.Type, absent: str, words: list[tuple[int, int]] | None = None) -> list[tuple[int, int, str]]:
    """What speaks against the line's letters: (a, b, reason) for letters a..b-1.  The reasons are
    put together by letter for the whole line, or, given `words` (their first and last letters), for
    each word; one about a place between letters counts against the letters on both sides of it."""
    whole, out = [(0, len(l['ch']))], []
    fs = [f for f in flags(l, ty, all_kinds=True) if f['kind'] != 'worn']
    versus, absent = contests(l, ty), {c for c in absent if learned(c, ty) < ENOUGH}
    for a, b in whole if words is None else words:
        lack, close, odd, ch = {}, {}, {}, l['ch'][a:b]
        for i, j, g, seen, by, share in versus:
            if not (i < b and j > a):
                continue
            has = ''.join(l['ch'][i:j])
            if absent & set(g):
                high = _stands_out(has.rstrip(tf.STYLES + tf.RAISED), g)
                if any(far > ODD or high and beyond > STANDS for far, beyond in unlike(l, ty)[i:j]):
                    odd.setdefault(has, []).append(g)
            elif seen < ENOUGH:
                lack.setdefault(has, []).append(g)
            if seen and (by < BEATS or share < SHARE or unsettled(l['ch'][i:j], g)):
                close.setdefault(has, set()).add(g)
        near = lambda f: words is None or a - (f['kind'] in BETWEEN) <= f['i'] < b + (f['kind'] in BETWEEN)
        why = [f"flag: {f['kind']} at {f['has'] or f['fits']!r}" + (f", fits {f['fits']!r}" if f['has'] and f['fits'] else '')
               for f in fs if near(f)]
        why += [f'look-alike: {c!r} has none listed' for c in dict.fromkeys(c for c in ch if not _listed(c))]
        why += [f"look-alike: {has!r} could be {' '.join(dict.fromkeys(g))}, not learned well enough" for has, g in lack.items()]
        why += [f"look-alike: {has!r} is unlike its picture, and could be {' '.join(dict.fromkeys(g))}, not looked for" for has, g in odd.items()]
        why += [f'picture: {c!r} was learned with a piece of another letter' for c in dict.fromkeys(ch) if _spoilt(c, ty)]
        why += [f'picture: {c!r} is unlike its picture' for c in dict.fromkeys(c for c, (far, _) in zip(ch, unlike(l, ty)[a:b]) if far > ODD)]
        why += [f"margin: {has!r} does not clearly beat {' '.join(sorted(g))}" for has, g in close.items()]
        out += [(a, b, w) for w in why]
    return out


def remake_words(l: dict, ty: tf.Type, second: str | None = None, need_second: bool = True,
                 absent: str = '') -> list[tuple[str, bool, list[str]]]:
    """`remake` asked of each word by itself: (the word, whether it may be printed again, why not).
    The rest of the line keeps its scan, so nothing against another word counts here, but the paper
    on both sides of the word does: a letter the text lost from its edge leaves its ink there
    (`typefit.beside`)."""
    W, S, at = tf.nfc(l['text']).split(), [], 0
    for n, w in enumerate(W):
        k = len(tf.word_sorts(w, n not in l.get('loose', ())))
        S.append((at, at + k))
        at += k
    if at != len(l['ch']):
        return [(w, False, ['flag: the words and letters do not match']) for w in W]
    why = [[] for _ in W]
    for a, b, w in _against(l, ty, absent, S):
        why[S.index((a, b))].append(w)
    res = tf._own(l) - tf.render(l, ty.T)
    marks = [s for s, n in zip(ty.sorts, ty.seen) if n and s in LOOKS and not s.isalnum()]
    for n, ((a, b), (ink, gap)) in enumerate(zip(S, tf.beside(l, ty, S, res))):
        left, mark = tf.left_over({**l, 'xi': l['xi'][a:b]}, ty, marks, res)
        if left > BLANK:
            why[n].append(f'margin: ink the text leaves out could be {mark!r}')
        if ink > STRAY:
            why[n].append('stray: ink beside the word that no letter accounts for')
        if gap < GAP:
            why[n].append('stray: no space beside the word')
    if need_second:
        same = set()
        if second is not None:
            for op, i, j, _, _ in tf.difflib.SequenceMatcher(None, W, tf.nfc(second).split(), autojunk=False).get_opcodes():
                same |= set(range(i, j)) if op == 'equal' else set()
        for n in range(len(W)):
            if n not in same:
                why[n].append('second reading: none given' if second is None else 'second reading: differs')
    return [(w, not y, y) for w, y in zip(W, why)]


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
