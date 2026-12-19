"""Corrections: what a person ruled each line to say.

One JSON line per ruling, appended, never rewritten:
    {"page": "p082", "id": "l12L", "text": "the line as the print has it", "was": "...", "time": ...}
The last ruling for a line stands.  A ruled line counts as checked text: the type may be learned
from it, and `export` writes it out for training an OCR model.
"""
from __future__ import annotations

import json
import re
import time
import unicodedata
from pathlib import Path


def load(path: Path | None) -> dict[tuple[str, str], dict]:
    """The last ruling for each line.  A line ruled unchanged (a page ticked as read through) does
    not undo an earlier change to it: when two people's files are joined, the one who left a line
    as it was has not ruled the other's fix wrong."""
    out = {}
    if path is None:
        return out
    if not Path(path).exists():
        raise SystemExit(f'no rulings file at {path}')
    for line in open(path, encoding='utf-8'):
        if line.strip():
            r = json.loads(line)
            r['text'] = unicodedata.normalize('NFC', r['text'])
            k, old = (r['page'], r['id']), out.get((r['page'], r['id']))
            if old and _n(old['text']) != _was(old) and _n(r['text']) == _was(r) == _was(old):
                continue
            out[k] = r
    return out


def _n(s: str) -> str:
    return unicodedata.normalize('NFC', s.strip())


def _was(r: dict) -> str | None:
    return _n(r['was']) if isinstance(r.get('was'), str) else None


def add(path: Path, page: str, id: str, text: str, was: str) -> dict:
    r = {'page': page, 'id': id, 'text': unicodedata.normalize('NFC', text.strip()), 'was': was, 'time': round(time.time())}
    with open(path, 'a', encoding='utf-8') as fh:
        fh.write(json.dumps(r, ensure_ascii=False) + '\n')
    return r


def apply(lines: list[dict], page: str, ruled: dict, only_ruled: bool) -> list[dict]:
    """Put each ruled line's text in place and mark it checked.  With `only_ruled`, every other
    line is marked unchecked; otherwise each keeps the mark it had."""
    for l in lines:
        r = ruled.get((page, l['id']))
        if r:
            l['text'], l['use'] = r['text'], True
        elif only_ruled:
            l['use'] = False
    return lines


def export(scan: Path, lines: list[dict], page: str, ruled: dict, out: Path, side: int = 4, pad: int = 2,
           every: bool = False) -> int:
    """Each ruled line of the page as an image cut from the scan, with its text beside it in
    NAME.gt.txt: the form Kraken's trainer reads with `ketos train -f path`.  The cut reaches
    `side` pixels past the line's ends and `pad` above and below: more takes in the lines either
    side, which teaches the model to read them too.  With `every`, every line is written, with
    its ruled text where there is one and its text as it stands where not: for pages a person has
    read through, whose unruled lines were found right."""
    from PIL import Image
    im = Image.open(scan).convert('L')
    out.mkdir(parents=True, exist_ok=True)
    n = 0
    for l in lines:
        r = ruled.get((page, l['id']))
        text = r['text'] if r else (l['text'] if every else '')
        if not text.strip():
            continue
        x0, y0, x1, y1 = l['box']
        box = (max(0, int(x0) - side), max(0, int(y0) - pad), min(im.width, int(x1) + side), min(im.height, int(y1) + pad))
        stem = re.sub(r'[^\w.-]', '_', f'{page}-{l["id"]}')       # Windows refuses : ? * and the like
        im.crop(box).save(out / f'{stem}.png')
        (out / f'{stem}.gt.txt').write_text(text, encoding='utf-8')
        n += 1
    return n
