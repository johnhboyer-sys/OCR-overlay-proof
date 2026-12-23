"""Which characters a book may print, so that `check.remake` does not wait for those it never does.

    overlay-proof characters SCANS... --type type.npz --out characters

ticks each set of characters (French accents, the long s, brackets ...) that these pages or the ones
the type was learned from print often, and leaves the rest unticked.  Nobody need know the book: `check`
takes the ticks as they are.  An OCR's silence is no proof, for it can read [ as I, so the page
also shows the letters that look least like themselves, which is where one would be, and `check.remake` keeps the scan of a line where a letter is unlike its picture.
"""
from __future__ import annotations

import html
import json
import unicodedata
from pathlib import Path

import numpy as np

from . import check, picture, typefit as tf

SETS = {'French': 'àâçéèêëîïôùûüÿœæ', 'German': 'äöü', 'Spanish': 'áéíóúüñ', 'Italian': 'àèéìòù',
        'Portuguese': 'áâãàçéêíóôõú', 'Scandinavian': 'åäöæ', 'æ and œ': 'æœ', 'j, k and w': 'jkw',
        'Long s': 'ſ', 'Square brackets': '[]', 'Upright bar': '|'}
SETS = {k: v + v.upper().replace('S', '') if v.isalpha() else v for k, v in SETS.items()}
SETS['Other accents'] = ''.join(sorted(c for c in check.LOOKS if len(c) == 1 and len(unicodedata.normalize('NFD', c)) > 1
                                       and not any(c in v for v in SETS.values())))
# printed in most books, but some so seldom that few pages teach them: not on the page of ticks.  The
# LEARNED ones must always be learned well: on worn print a c can be as close to an e as an e is, and an l
# to an I on any print
LEARNED = 'abcdefghilmnoprstuvI.,-'
ORDINARY = ''.join(sorted(c for c in check.LOOKS if len(c) == 1 and c not in LEARNED and not any(c in v for v in SETS.values())))
# one click each: the languages a book is in
LANGUAGES = {'English': ['j, k and w'], 'Latin': ['æ and œ'], 'French': ['French', 'j, k and w'], 'German': ['German', 'j, k and w'],
             'Spanish': ['Spanish', 'j, k and w'], 'Italian': ['Italian'], 'Portuguese': ['Portuguese'],
             'Scandinavian': ['Scandinavian', 'j, k and w']}
SHOW, EACH = 24, 4           # pictures, and at most so many read as the same letter


def found(texts: list[str], ty: tf.Type) -> dict[str, dict[str, int]]:
    """For each set, its characters that the OCR read or the type learned, and how often."""
    n = {}
    for t in texts:
        for c in tf.nfc(t):
            n[c] = n.get(c, 0) + 1
    return {k: {c: max(n.get(c, 0), check.learned(c, ty)) for c in v if n.get(c) or check.learned(c, ty)} for k, v in SETS.items()}


def choose(got: dict[str, dict[str, int]]) -> dict:
    """The ticks as the pages give them: a character is common in the book from check.ENOUGH copies up."""
    return {'printed': [k for k, v in got.items() if any(n >= check.ENOUGH for n in v.values())],
            'common': {k: ''.join(c for c, n in v.items() if n >= check.ENOUGH) for k, v in got.items()}}


def absent(c: dict) -> str:
    """The characters taken never to be printed, or seldom: of a set that is ticked because some of it
    is common, all the others; of one that only a person ticked, none; of one left unticked, all.
    The ORDINARY ones are always among them: `check.remake` leaves out those that were learned well."""
    keep = ''.join(c['common'][k] or SETS[k] for k in c['printed'])
    return ''.join(sorted({x for v in SETS.values() for x in v if x not in keep} | set(ORDINARY)))


def load(path: Path) -> str:
    try:
        return absent(json.loads(path.read_text(encoding='utf-8')))
    except (ValueError, KeyError, TypeError) as e:
        raise SystemExit(f'{path} is not a file saved by the characters page: {e!r}')


def _pictures(done: list, chars: str) -> list[tuple[str, str]]:
    """The letters that could be one of `chars` and look least like themselves: (read as, picture)."""
    near, at = {g for c in chars for g in check.LOOKS.get(c, ())}, []
    for col, here in done:
        at += [(check.unlike(l, here)[n][0], c, l, n) for l in col for n, c in enumerate(l['ch']) if c in near]
    out = []
    for _, c, l, n in sorted(at, key=lambda a: -a[0]):
        if len(out) == SHOW or sum(d == c for d, _ in out) == EACH:
            continue
        x, P = int(l['xi'][n]), tf._own(l)
        a, b = max(0, x - 110), min(P.shape[1], x + 110)
        im = np.repeat(1 - np.clip(P[:, a:b], 0, 1)[..., None], 3, -1)
        im[:3, max(0, x - a - 18):x - a + 18] = im[-3:, max(0, x - a - 18):x - a + 18] = (.82, .06, .06)
        out.append((c, picture.png_data(im)))
    return out


def write(done: list, texts: list[str], ty: tf.Type, out: Path) -> tuple[Path, Path, dict]:
    """characters.html to look at and characters.json, the ticks as the pages give them."""
    out.mkdir(parents=True, exist_ok=True)
    got = found(texts, ty)
    chosen, rows = choose(got), []
    for k, chars in SETS.items():
        seen = ' '.join(f'{html.escape(c)} ({n})' for c, n in got[k].items())
        rows.append(f'<label><input type="checkbox" value="{html.escape(k)}"{" checked" if k in chosen["printed"] else ""}> <b>{html.escape(k)}</b> '
                    f'<span>{html.escape(" ".join(c for c in chars if not c.isupper()))}</span><i>{"found: " + seen if seen else "not found"}</i></label>')
    pics = ''.join(f'<figure><img src="{src}" alt=""><figcaption>read as {html.escape(c)}</figcaption></figure>'
                   for c, src in _pictures(done, absent(chosen)))
    page, table = out / 'characters.html', out / 'characters.json'
    table.write_text(json.dumps(chosen, ensure_ascii=False), encoding='utf-8')
    buttons = ''.join(f'<button data-sets="{html.escape(json.dumps(v))}">{k}</button>' for k, v in LANGUAGES.items())
    text = PAGE
    for name, b in (('ROWS', ''.join(rows)), ('PICTURES', pics), ('LANGUAGES', buttons), ('CHOSEN', json.dumps(chosen))):
        text = text.replace(f'@{name}@', b)
    page.write_text(text, encoding='utf-8')
    return page, table, got


PAGE = '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Characters in this book</title>
<style>body{font:16px/1.5 Georgia,serif;margin:0 auto;max-width:60rem;padding:1rem;color:#111;background:#fafaf7}
label{display:block;border-top:1px solid #ddd;padding:.35rem 0;cursor:pointer} input{width:1.1rem;height:1.1rem;vertical-align:-.1rem}
label span{color:#666;margin:0 .6rem} label i{color:#555;font-size:14px} figure{display:inline-block;margin:.2rem .6rem .2rem 0} figure img{display:block;height:64px;border:1px solid #ddd}
figcaption{font-size:13px;color:#555} button{font:15px Georgia,serif;padding:.3rem .7rem;margin:.15rem .3rem .15rem 0}
nav{position:sticky;top:0;background:#fafaf7;padding:.5rem 0}</style></head><body>
<h1>Characters in this book</h1>
<p>You can skip this page: the boxes are already ticked from what is common on your pages. Tick a set only if you
know the book prints it, or see one of its characters below.</p>
<nav>The book is in: @LANGUAGES@<br><button id="auto">As found on the pages</button><button id="save"><b>Save</b></button></nav>
@ROWS@
<h2>The oddest letters on your pages</h2>
<p>If a character was read wrongly, it is most likely one of these. The letter is between the red marks.</p>
@PICTURES@
<script>
const boxes = [...document.querySelectorAll('input')], chosen = @CHOSEN@, auto = chosen.printed;
const set = on => boxes.forEach(b => { b.checked = on(b.value); });
document.querySelectorAll('[data-sets]').forEach(b => b.addEventListener('click', () => {
  const s = JSON.parse(b.dataset.sets);      // what was found stays ticked: a book quotes other languages
  set(v => s.includes(v) || auto.includes(v)); }));
document.getElementById('auto').addEventListener('click', () => set(v => auto.includes(v)));
document.getElementById('save').addEventListener('click', () => {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify({...chosen, printed: boxes.filter(b => b.checked).map(b => b.value)})], {type: 'application/json'}));
  a.download = 'characters.json'; a.click(); });
</script></body></html>
'''
