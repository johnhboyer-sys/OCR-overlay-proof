"""Measure `check.remake` with planted errors on made-up books.  It takes about an hour on four cores.

    python tools/measure_remake.py --work DIR [--fonts DIR] [--jobs 4]

Each book is one typeface, clean or worn: a type learned from pages of its own, and test pages set
by that type.  The books of SET give the margin and those of TEST measure it; no page or type is
shared.  FreeSerif Bold is only in TEST.  On each test line one error at a time is planted: every
kind of `check.KINDS`, every pair of the look-alike table that the page prints, and three kinds
more (`EXTRA`).  Results are kept in DIR, one file a book, and a book already there is not made again.
"""
from __future__ import annotations

import argparse
import collections
import copy
import json
import math
import os
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')          # the books run side by side
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np

from overlay_proof import characters, check, pages, synth, typefit as tf

FONTS = Path('/usr/share/fonts/truetype')
FACES = {'Liberation Serif': 'liberation/LiberationSerif-Regular.ttf', 'DejaVu Serif': 'dejavu/DejaVuSerif.ttf',
         'FreeSerif': 'freefont/FreeSerif.ttf', 'FreeSerif Bold': 'freefont/FreeSerifBold.ttf'}
WEAR = {'clean': 0, 'worn': 1, 'badly worn': 2}             # see `synth.page`
SET = [('set', f, w, 100 + n) for n, (w, f) in enumerate((w, f) for w in WEAR for f in list(FACES)[:3])]
TEST = [('test', f, w, 400 + n) for n, (w, f) in enumerate((w, f) for w in WEAR for f in FACES)]
# Books with no foreign characters, by `characters`: for the lines remade when nobody says what the book prints
PLAIN = [('plain-' + role, f, w, seed + n) for role, seed, faces in (('set', 500, list(FACES)[:3]), ('test', 800, list(FACES)))
         for n, (w, f) in enumerate((w, f) for w in ('clean', 'worn') for f in faces)]
FOREIGN = ''.join(sorted(set(''.join(characters.SETS.values()))))
LEARN_PAGES, LEARN_LINES = 4, 38
LONG_PAGES, SHORT_PAGES, TEST_LINES = 2, 4, 24          # half of each test page is plain text, half full of rare letters
LONG, SHORT = 52, 26                    # letters a line: whole lines for the share remade, short ones for the errors,
                                        # where fewer other letters can stop the line
EXTRA = ('mark lost', 'mark put in', 'any letter')
CLOSE = 1.2, 25.                        # contests won by both a greater share and more ink than this are not kept


def columns(image: Path, ratio: float | None = None) -> list[list[dict]]:
    return pages.columns(image, pages.read_lines(image.with_suffix('.jsonl')), name=image.stem, ratio=ratio)


def learn(images: list[Path], to: Path) -> tf.Type:
    """The book's type, with one ratio for all its pages, as the command `learn` does it."""
    if to.exists():
        return tf.Type.load(to)
    ratio = pages.book_ratio([(p, pages.read_lines(p.with_suffix('.jsonl'))) for p in images])
    ty = check.learn([c for p in images for c in columns(p, ratio)])
    ty.ratio = ratio
    ty.save(to)
    return ty


def make(job, work: Path, fonts: Path):
    """The book's type, and its test pages set by it."""
    role, face, state, seed = job
    d = work / f'{role}-{face}-{state}'.replace(' ', '')
    d.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    draw = lambda name, lines, n: synth.page(d / name, lines, seed=seed * 100 + n, wear=WEAR[state], font_path=str(fonts / FACES[face]))
    text = [synth.full_lines(LEARN_LINES, rng) for _ in range(LEARN_PAGES)]
    ty = learn([draw(f'learn-{n}', t, n) for n, t in enumerate(text)], d / 'type.npz')
    test = []
    for n in range(LONG_PAGES + SHORT_PAGES):
        half, width = TEST_LINES // 2, LONG if n < LONG_PAGES else SHORT
        lines = [t for two in zip(synth.text_lines(half, rng, width), synth.full_lines(half, rng, width=width)) for t in two]
        (col, here), = check.check(columns(draw(f'test-{n}', lines, 50 + n), ty.ratio), ty)
        test.append((n < LONG_PAGES, col, here))
    return test


def judge(l: dict, here: tf.Type) -> dict:
    """What each condition says of the line as it is set.  The contests only where no flag stops it."""
    F = sorted({f['kind'] for f in check.flags(l, here, all_kinds=True)} - {'worn'})
    r = {'flags': F}
    if not F:
        C = check.contests(l, here)
        r['seen'] = min((c[3] for c in C), default=0) if all(check._listed(c) for c in l['ch']) else 0
        r['close'] = [[''.join(l['ch'][i:j]), g, n, round(by, 2), round(share, 3)]
                      for i, j, g, n, by, share in C if n and (share < CLOSE[0] or by < CLOSE[1] or check.unsettled(l['ch'][i:j], g))]
        r['spoilt'] = ''.join(dict.fromkeys(c for c in l['ch'] if check._spoilt(c, here)))
        r['blank'] = round(check.left_out(l, here)[0], 3)
    return r


def unlearned(here: tf.Type, form: str) -> tf.Type:
    """The type as if the sorts of `form` had never been learned."""
    ty = copy.copy(here)
    ty.seen = np.where([s in tf.split(form)[0] for s in here.sorts], 0, here.seen)
    return ty


def extra(text: str, kind: str, rng: random.Random) -> str | None:
    """A text with an error that `check.plant` does not make."""
    marks = [i for i, c in enumerate(text) if not c.isalnum() and not c.isspace()]
    letters = [i for i, c in enumerate(text) if c.isalpha()]
    if kind == 'mark lost':
        if not marks:
            return None
        i = rng.choice(marks)
        return text[:i] + text[i + 1:]
    if kind == 'mark put in':
        i = rng.choice(letters)
        return text[:i + 1] + rng.choice(".,-'’") + text[i + 1:]
    i = rng.choice(letters)
    return text[:i] + rng.choice([c for c in 'abcdefghilmnopqrstuvxyz' if c != text[i]]) + text[i + 1:]


def book(job, work: Path, fonts: Path) -> list[dict]:
    kept = work / ('-'.join(map(str, job)).replace(' ', '') + '.jsonl')
    if kept.exists():
        return [json.loads(r) for r in open(kept, encoding='utf-8')]
    role, face, state, seed = job
    rng, out, tried = random.Random(seed), [], collections.Counter()
    test = make(job, work, fonts)
    pairs = [(f, g) for f in check.LOOKS for g in check.LOOKS[f]]
    for long, col, here in test:
        for n, l in enumerate(col):
            text = l['text']
            about = {'role': role, 'face': face, 'wear': state, 'line': f"{l['page']}/{l['id']}", 'long': long, 'plain': n % 2 == 0}
            out.append({**about, 'kind': 'right', **judge(l, here)})
            if long:
                if n % 2 == 0:                           # what most books lack: | and the long s
                    out.append({**about, 'kind': 'ordinary book', **judge(l, unlearned(here, '| ſ'))})
                continue
            plan = [(k, (check.plant(text, k, rng) or [None])[0], None) for k in check.KINDS]
            plan = rng.sample(plan, 4) + [(k, extra(text, k, rng), None) for k in rng.sample(EXTRA, 1)]
            for f, g in pairs:                           # each pair once a book
                if not tried[f, g] and f in text:
                    i = rng.choice([i for i in range(len(text)) if text.startswith(f, i)])
                    plan.append((f'{f}>{g}', text[:i] + g + text[i + len(f):], f))
                    tried[f, g] += 1
            for kind, wrong, form in plan:
                if not wrong or wrong == text:
                    continue
                check.reset(l, wrong, here)
                out.append({**about, 'kind': kind, 'text': wrong, 'print': text, **judge(l, here)})
                if form and role == 'test':              # the same, had the printed letter never been learned
                    out.append({**about, 'kind': kind, 'text': wrong, 'print': text, 'never': True, **judge(l, unlearned(here, form))})
            check.reset(l, text, here)
    with open(kept, 'w', encoding='utf-8') as fh:
        for r in out:
            fh.write(json.dumps(r, ensure_ascii=False) + '\n')
    return out


def plain_book(job, work: Path, fonts: Path) -> list[dict]:
    """A book learned from pages with no character of FOREIGN.  Good lines, planted errors, and pages that
    print a foreign character on each line which the OCR read as a plain look-alike of it."""
    kept = work / ('-'.join(map(str, job)).replace(' ', '') + '.jsonl')
    if kept.exists():
        return [json.loads(r) for r in open(kept, encoding='utf-8')]
    role, face, state, seed = job
    d, rng, out = work / f'{role}-{face}-{state}'.replace(' ', ''), random.Random(seed), []
    d.mkdir(parents=True, exist_ok=True)
    draw = lambda name, lines, n: synth.page(d / name, lines, seed=seed * 100 + n, wear=WEAR[state], font_path=str(fonts / FACES[face]))
    text = [synth.full_lines(LEARN_LINES, rng, FOREIGN) for _ in range(LEARN_PAGES)]
    ty = learn([draw(f'learn-{n}', t, n) for n, t in enumerate(text)], d / 'type.npz')

    def judged(l, here, absent, **about):
        ok, why = check.remake(l, here, need_second=False, absent=absent)
        strict = check.remake(l, here, need_second=False)[0] if ok else False
        return {'role': role, 'face': face, 'wear': state, 'line': f"{l['page']}/{l['id']}", 'safe': ok, 'strict': strict, 'why': why, **about}
    half = TEST_LINES // 2
    for n in range(4):                                       # two pages of whole lines, two of short ones for the errors
        long = n < 2
        lines = [t for two in zip(synth.text_lines(half, rng, LONG if long else SHORT), synth.full_lines(half, rng, FOREIGN, LONG if long else SHORT)) for t in two]
        (col, here), = check.check(columns(draw(f'test-{n}', lines, 50 + n), ty.ratio), ty)
        absent = characters.absent(characters.choose(characters.found(lines, ty)))
        for i, l in enumerate(col):
            t = l['text']
            out.append(judged(l, here, absent, kind='right', long=long, plain=i % 2 == 0))
            if long:
                continue
            tries = [(k, (check.plant(t, k, rng) or [None])[0]) for k in check.KINDS] + [(k, extra(t, k, rng)) for k in EXTRA]
            pairs = [(f, g) for f in check.LOOKS if f in t for g in check.LOOKS[f] if not set(g) & set(FOREIGN)]
            tries += [(f'{f}>{g}', t.replace(f, g, 1)) for f, g in rng.sample(pairs, min(5, len(pairs)))]
            for kind, wrong in tries:
                if wrong and wrong != t:
                    check.reset(l, wrong, here)
                    out.append(judged(l, here, absent, kind=kind, text=wrong, print=t))
            check.reset(l, t, here)
    swaps = [(f, g) for f in FOREIGN for g in check.LOOKS.get(f, ()) if not set(g) & set(FOREIGN)]
    rng.shuffle(swaps)
    for n in range(0, len(swaps), 40):
        lines, read = [], []
        for f, g in swaps[n:n + 40]:
            t = rng.choice(synth.text_lines(1, rng, SHORT))
            i = rng.choice([i for i, c in enumerate(t) if c.isalpha()])
            i = t.find(g) if g in t else i
            lines.append(t[:i] + f + t[i + len(g) if g in t else i + 1:])
            read.append(t[:i] + g + t[i + len(g) if g in t else i + 1:])
        im = draw(f'foreign-{n}', lines, 70 + n)
        L = [json.loads(s) for s in open(im.with_suffix('.jsonl'), encoding='utf-8')]
        (col, here), = check.check(columns(im, ty.ratio), ty)
        absent = characters.absent(characters.choose(characters.found(read, ty)))
        for l, t in zip(col, read):
            check.reset(l, t, here)
        for (f, g), l, t, p in zip(swaps[n:n + 40], col, read, lines):
            if l['text'] == t:
                out.append(judged(l, here, absent, kind=f'{f}>{g}', foreign=True, text=t, print=p))
    with open(kept, 'w', encoding='utf-8') as fh:
        for r in out:
            fh.write(json.dumps(r, ensure_ascii=False) + '\n')
    return out


def report_plain(R: list[dict]) -> str:
    out = []
    for role in ('plain-set', 'plain-test'):
        A = [r for r in R if r['role'] == role]
        if not A:
            continue
        out += ['', f"== books with no foreign characters, {role}: {len({(r['face'], r['wear']) for r in A})} books; ODD {check.ODD}, STANDS {check.STANDS}",
                'lines with an error called safe, no second reading, nobody asked what the book prints:']
        W = [r for r in A if r['kind'] != 'right']
        good = {(r['face'], r['wear'], r['line']) for r in A if r['kind'] == 'right' and r['safe']}
        for name, L in (('KINDS and pairs', [r for r in W if not r.get('foreign') and r['kind'] not in EXTRA]),
                        ('  in lines safe before the error', [r for r in W if not r.get('foreign') and r['kind'] not in EXTRA and (r['face'], r['wear'], r['line']) in good]),
                        ('kinds added', [r for r in W if r['kind'] in EXTRA]), ('a foreign character read as a plain one', [r for r in W if r.get('foreign')]),
                        ('  of these, no flag', [r for r in W if r.get('foreign') and not any(w.startswith('flag') for w in r['why'])]),
                        ('  of these, clean', [r for r in W if r.get('foreign') and r['wear'] == 'clean'])):
            k = sum(r['safe'] for r in L)
            out.append(f'  {name:42} {k} of {len(L)}' + (f', upper bound {100 * bound(k, len(L)):.2f}%' if L else ''))
        F = [r for r in W if r.get('foreign')]
        out.append(f"  proof that the measure can fail, foreign characters let through with ODD left out: "
                   f"{sum(all('is unlike its picture' in w for w in r['why']) for r in F)} of {len(F)}")
        out.append('good lines called safe (whole lines):')
        for wear in ('clean', 'worn'):
            for plain in (True, False):
                L = [r for r in A if r['kind'] == 'right' and r['long'] and r['wear'] == wear and r['plain'] == plain]
                out.append(f"  {'plain text' if plain else 'full of rare letters'}, {wear}: {sum(r['safe'] for r in L)} of {len(L)}; if every look-alike must be learned: {sum(r['strict'] for r in L)}"
                           + ''.join(f"; {f} {sum(r['safe'] for r in L if r['face'] == f)}" for f in dict.fromkeys(r['face'] for r in L)))
        out += [f"  let through: {r['kind']!r} {r['face']}, {r['wear']}: print {r['print']!r}, text {r['text']!r}" for r in W if r['safe']][:40]
    return '\n'.join(out)


def safe(r: dict, off: int = 0) -> bool:
    """`check.remake` with need_second=False, from what `judge` kept; `off`, the number of a condition left out."""
    return not r['flags'] and (off == 2 or r['seen'] >= check.ENOUGH) and not r['spoilt'] and (
        off == 3 or r['blank'] <= check.BLANK and all(by >= check.BEATS and share >= check.SHARE and (f, g) not in check.UNSETTLED for f, g, _, by, share in r['close']))


def bound(k: int, n: int) -> float:
    """The 95% upper bound (one-sided, Clopper-Pearson) for a rate of which k in n were seen."""
    lo, hi = k / n, 1.
    for _ in range(60):
        p = (lo + hi) / 2
        tail = sum(math.exp(math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1)
                            + i * math.log(p) + (n - i) * math.log1p(-p)) for i in range(k + 1)) if 0 < p < 1 else 0.
        lo, hi = (p, hi) if tail > .05 else (lo, p)
    return hi


# Lines a second OCR reads wrongly, for the share remade with a real one: Kraken on 189 lines of John
# of St. Thomas, stock and trained on the book (README, "One round of the loop").
SECOND = {'one that reads every line right': 0., 'one wrong on 18 lines of 189': 18 / 189, 'one wrong on 39 lines of 189': 39 / 189}


def report(R: list[dict]) -> str:
    out = [f'ENOUGH {check.ENOUGH}, BEATS {check.BEATS}, SHARE {check.SHARE}']
    of = lambda n, k: f'{k} of {n}' + (f' ({100 * k / n:.1f}%)' if n else '')
    for role in ('set', 'test'):
        A = [r for r in R if r['role'] == role]
        if not A:
            continue
        right = [r for r in A if r['kind'] == 'right']
        wrong = [r for r in A if r['kind'] not in ('right', 'ordinary book') and not r.get('never')]
        never = [r for r in A if r.get('never')]
        out += ['', f"== books to {role.replace('set', 'set the margin').replace('test', 'test it')}: "
                    f"{len({(r['face'], r['wear']) for r in A})} books"]
        kinds = {'KINDS': [r for r in wrong if r['kind'] in check.KINDS], 'look-alike pairs': [r for r in wrong if '>' in r['kind']],
                 'other kinds': [r for r in wrong if r['kind'] in EXTRA]}
        kinds = {'asked for (KINDS and pairs)': kinds['KINDS'] + kinds['look-alike pairs'], **kinds}
        out.append('lines with a planted error still called safe, no second reading, or one that shares the error:')
        for name, L in kinds.items():
            k = sum(map(safe, L))
            out.append(f'  {name:28} {k} of {len(L)}, upper bound {100 * bound(k, len(L)):.2f}%')
        n = len(kinds['asked for (KINDS and pairs)'])
        W = kinds['asked for (KINDS and pairs)']
        book_ = lambda r: (r['face'], r['wear'], r['line'])
        good, open_ = {book_(r) for r in right if safe(r)}, [r for r in W if not r['flags']]
        for name, L in (('in lines safe before the error', [r for r in W if book_(r) in good]), ('that raise no flag', open_),
                        ('in clean books', [r for r in W if r['wear'] == 'clean'])):
            out.append(f'    of these, {name}: {sum(map(safe, L))} of {len(L)}, upper bound {100 * bound(sum(map(safe, L)), len(L)):.2f}%')
        # the one contest between the letter planted and the letter printed, whatever else stops the line;
        # a letter that stands more than once in the text has several, and the wrong one is taken to be the worst
        lead = []
        for r in open_:
            if '>' in r['kind']:
                f, g = r['kind'].split('>')
                lead.append((min([(c[4], c[3]) for c in r['close'] if c[1] == f and g in c[0]], default=(-9., 0)), r))
        over = [(v, r) for (v, by), r in lead if v >= check.SHARE and by >= check.BEATS]
        out.append(f'    look-alike pairs that raise no flag: {len(lead)}; the wrong letter itself beats the printed one in {len(over)}, '
                   'and something else stops the line' + ''.join(f"; {r['kind']} {r['face']}, {r['wear']}, share {v:.2f}" for v, r in over))
        out.append(f'  with a second reading that has the print right: 0 of {n} by the rule, for it differs from the text')
        for k in check.KINDS + EXTRA:
            L = [r for r in wrong if r['kind'] == k]
            out.append(f'    {k:14} {sum(map(safe, L))} of {len(L)}; not flagged {sum(not r["flags"] for r in L)}')
        out.append(f"    pairs planted at least once: {len({r['kind'] for r in wrong if '>' in r['kind']})} of "
                   f'{sum(map(len, check.LOOKS.values()))}')
        out.append('share of lines with no error called safe (whole lines):')
        for name, pick in (('plain text', lambda r: r['plain']), ('full of rare letters', lambda r: not r['plain'])):
            for state in WEAR:
                L = [r for r in right if r['long'] and pick(r) and r['wear'] == state]
                out.append(f'  {name}, {state:10} {of(len(L), sum(map(safe, L)))}; no flag but worn: {of(len(L), sum(not r["flags"] for r in L))}')
        L = [r for r in right if r['long'] and r['plain']]
        for name, p in SECOND.items():
            out.append(f'  plain text, all, with a second reading, {name}: {100 * (1 - p) * sum(map(safe, L)) / len(L):.1f}%')
        for face in dict.fromkeys(r['face'] for r in L):
            for wear in WEAR:
                F = [r for r in L if r['face'] == face and r['wear'] == wear]
                if F:
                    out.append(f'    {face}, {wear}: {of(len(F), sum(map(safe, F)))}')
        O = [r for r in A if r['kind'] == 'ordinary book']
        out.append(f"  plain text, where | and the long s were never learned: {of(len(O), sum(map(safe, O)))}")
        out.append('proof that the measure can fail, lines with a planted error called safe:')
        out.append(f'  condition 3 off: {sum(safe(r, 3) for r in W)} of {len(W)}')
        if never:
            out.append(f'  printed letter never learned: {sum(map(safe, never))} of {len(never)}; with condition 2 off: '
                       f'{sum(safe(r, 2) for r in never)} of {len(never)}')
        got = [r for r in wrong if safe(r)]
        out += [f"  let through: {r['kind']!r} {r['face']}, {r['wear']}: print {r['print']!r}, text {r['text']!r}" for r in got[:40]]
    return '\n'.join(out)


def any_book(job, *a) -> list[dict]:
    return (plain_book if job[0].startswith('plain') else book)(job, *a)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--work', type=Path, required=True)
    ap.add_argument('--fonts', type=Path, default=FONTS)
    ap.add_argument('--jobs', type=int, default=4)
    ap.add_argument('--only', help='only the books whose name holds this')
    a = ap.parse_args()
    a.work.mkdir(parents=True, exist_ok=True)
    jobs = [j for j in SET + TEST + PLAIN if not a.only or a.only in '-'.join(map(str, j))]
    out = []
    with ProcessPoolExecutor(a.jobs) as pool:
        for j, R in zip(jobs, pool.map(any_book, jobs, [a.work] * len(jobs), [a.fonts] * len(jobs))):
            print(j, len(R), 'lines judged', file=sys.stderr, flush=True)
            out += R
    print(report([r for r in out if not r['role'].startswith('plain')]) if any(not r['role'].startswith('plain') for r in out) else '')
    print(report_plain(out))


if __name__ == '__main__':
    main()
