"""The program's flags against a person's own corrections: real errors, not planted ones.

The person corrects lines on the overlay page with the flags hidden and saves a rulings file;
`score` sets each ruled line as the OCR read it, flags it, and counts each place the person
changed as caught if a flag falls within check.NEAR pixels of it.  Flags not near any change are
false.  Lines read through and left alone count only for false flags.
"""
from __future__ import annotations

import difflib

from . import check, typefit as tf


def _places(was: str, text: str, loose=()) -> list[list[int]]:
    """The sorts of `was` that the person changed, in runs of neighbours: one run, one error.
    Compared letter by letter with the spaces, so a space put in or taken out counts too: it
    falls on the letters either side of it."""
    a, b = tf.nfc(was), tf.nfc(text)
    ks = set()
    for t, i1, i2, _, _ in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if t == 'equal':
            continue
        span = (i1, i2) if i2 > i1 else (i1 - 1, i1 + 1)
        got = check.sorts_in(a, span, loose) or check.sorts_in(a, (span[0] - 1, span[1] + 1), loose)
        ks.update(got)
    runs: list[list[int]] = []
    for k in sorted(ks):
        if runs and k - runs[-1][-1] <= 1:
            runs[-1].append(k)
        else:
            runs.append([k])
    return runs


def score(done: list[tuple[list[dict], object]], ruled: dict) -> dict:
    """`done` from check.check on lines set as the OCR read them (rulings not put in place)."""
    lines = errors = caught = stale = 0
    missed, false = [], []
    for col, here in done:
        for l in col:
            r = ruled.get((l.get('page', ''), l['id']))
            if not r:
                continue
            if tf.nfc(r.get('was', '')) != tf.nfc(l['text']):     # ruled against another reading of the line
                stale += 1
                continue
            lines += 1
            F = check.flags(l, here)
            xs = [[l['xi'][k] for k in run if k < len(l['xi'])] for run in _places(r['was'], r['text'], l.get('loose', ()))]
            for run in xs:
                errors += 1
                if run and any(min(abs(f['x'] - x) for x in run) <= check.NEAR for f in F):
                    caught += 1
                else:
                    missed.append({'page': l.get('page', ''), 'id': l['id'], 'was': r['was'], 'text': r['text']})
            near = [x for run in xs for x in run]
            false += [{'page': l.get('page', ''), 'id': l['id'], 'kind': f['kind'], 'has': f['has'], 'fits': f['fits']}
                      for f in F if not near or min(abs(f['x'] - x) for x in near) > check.NEAR]
    return {'lines': lines, 'errors': errors, 'caught': caught, 'missed': missed, 'false': false, 'stale': stale}


def report(s: dict) -> str:
    if not s['lines']:
        return 'no ruled line matches the text as it stands: nothing was scored' + (
            f" ({s['stale']} rulings were made against another reading)" if s['stale'] else '')
    out = [f"{s['lines']} ruled lines: {s['errors']} places the person changed, {s['caught']} flagged",
           f"false flags: {len(s['false'])}, {len(s['false']) / s['lines']:.2f} a line"]
    out += [f"  missed {m['page']} {m['id']}: {m['was']!r} -> {m['text']!r}" for m in s['missed'][:20]]
    if s['stale']:
        out.append(f"{s['stale']} rulings were made against another reading of their line and were left out")
    return '\n'.join(out)
