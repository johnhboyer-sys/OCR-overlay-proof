"""A made-up scan for tests and the demo: lines of Latin set in an ordinary font, blurred and
speckled a little, with each letter's place known.  Writes PAGE.png and PAGE.jsonl."""
from __future__ import annotations

import json
import random
from pathlib import Path

import numpy as np

WORDS = ('quod autem est in rebus naturalibus causa et principium motus quietis eius in quo est primo '
         'per se non secundum accidens dicitur natura unde omnia quae habent tale principium habere '
         'naturam dicuntur sunt autem substantiae haec omnia subiectum enim quoddam et in subiecto '
         'semper natura est secundum naturam vero et haec et quae his insunt per se ut igni ferri sursum '
         'hoc enim natura quidem non est neque habet naturam a natura vero et secundum naturam est').split()


def text_lines(n: int, rng: random.Random, width: int = 52) -> list[str]:
    out = []
    for _ in range(n):
        words, size = [], 0
        while size < width:
            w = rng.choice(WORDS)
            r = rng.random()
            if r < .08:
                w += ','
            elif r < .12:
                w += '.'
            elif r < .15:
                w = str(rng.randint(1, 999)) + ('.' if rng.random() < .5 else '')
            if not words and w[0].isalpha() and rng.random() < .4:
                w = w.capitalize()
            words.append(w)
            size += len(w) + 1
        out.append(' '.join(words))
    return out


RARE = ('bcdfghjklmnpqrstvwxyzſæœ' 'áàâäãåéèêëíìîïóòôöõúùûüçñýÿ' 'ABCDEFGHIJKLMNOPQRSTUVWXYZÆŒ'
        'ÁÀÂÄÃÅÉÈÊËÍÌÎÏÓÒÔÖÕÚÙÛÜÇÑÝ' '0123456789' '.,:;-–—\'‘’"“”[]|!()?&')
JOINED = ('cornu clara dicli vvlt vincit triin filia finit flumen affert offert efficit afflat '
          'effluit ritu VVlt nihil efficiens poena coepit OEta AEneas').split()       # ligatures, and pairs that look like one letter


def full_lines(n: int, rng: random.Random, without: str = '', width: int = 52) -> list[str]:
    """Lines of the same words with every letter, figure and mark of RARE dealt among them about
    equally often, but none of those in `without`."""
    deck, out = [], []

    def deal(ok):
        """The next character of the deck that will do."""
        for turn in range(2):
            for i, c in enumerate(deck):
                if ok(c):
                    return deck.pop(i)
            new = [c for c in RARE if c not in without]
            rng.shuffle(new)
            deck.extend(new)
        return ''
    any_ = lambda c: True
    while len(out) < n:
        words, size = [], 0
        while size < width:
            w = rng.choice(JOINED if rng.random() < .12 else WORDS)
            for ok in (any_, lambda c: not c.isalnum()) if rng.random() < .3 else (any_,):
                c = deal(ok)
                if c.isdigit():
                    w = c + ''.join(deal(str.isdigit) for _ in range(rng.randint(0, 2)))
                elif c.isupper():
                    w = c + w[1:] if rng.random() < .85 else c + ''.join(deal(str.isupper) for _ in range(rng.randint(1, 2)))
                elif c.isalpha():
                    i = rng.randrange(len(w))
                    w = w[:i] + c + w[i + 1:]
                elif c in '[(‘“|':
                    w = c + w
                elif c in '-–—\'"':
                    w = w + c + rng.choice(WORDS)
                else:
                    w += c
            w = ''.join(c for c in w if c not in without)
            if w:
                words.append(w)
                size += len(w) + 1
        out.append(' '.join(words))
    return out


def _worn(im, wear: float, rng):
    """The page, drawn at twice the size, with patches of its strokes a pixel or so thicker all round
    and gaps broken in the rest: at `wear` 1 about one gap to every four letters, at 2 one to every two."""
    from PIL import Image, ImageDraw, ImageFilter
    on = Image.new('L', (im.width // 60 + 1, im.height // 60 + 1))
    on.putdata([255 if v < .15 * wear else 0 for v in rng.random(on.width * on.height)])
    im = Image.composite(im.filter(ImageFilter.MinFilter(3)), im, on.resize(im.size, Image.BICUBIC))
    d = ImageDraw.Draw(im)
    ys, xs = np.nonzero(np.asarray(im) < 128)
    for i in rng.integers(0, len(xs), int(len(xs) * wear / 1000)):
        a, b = rng.uniform(1.5, 4, 2)
        d.ellipse((xs[i] - a, ys[i] - b, xs[i] + a, ys[i] + b), fill=255)
    return im


def font(size: int, path: str | None = None):
    from PIL import ImageFont
    if path:
        return ImageFont.truetype(path, size)
    return ImageFont.load_default(size)


def page(out: Path, lines: list[str], size: int = 28, pitch: int = 40, seed: int = 0,
         font_path: str | None = None, margin: int = 60, own_blocks: bool = False, wear: float = 0) -> Path:
    """Draw the lines at twice the size and shrink, for soft edges; then a little noise.  With
    `own_blocks` each line is a block of its own, as an OCR lays out verse or headings.
    `wear`, 1 or 2, prints and scans the page worse: thickened and broken strokes, more blur, more noise."""
    from PIL import Image, ImageDraw, ImageFilter
    big, f = 2, font(2 * size, font_path)
    w = margin * 2 + max(int(f.getlength(t)) for t in lines) // big + 20
    h = margin * 2 + pitch * len(lines)
    im = Image.new('L', (w * big, h * big), 255)
    d = ImageDraw.Draw(im)
    rows = []
    rng = np.random.default_rng(seed)
    for n, t in enumerate(lines):
        y = (margin + n * pitch) * big
        x0 = margin * big
        d.text((x0, y), t, font=f, fill=0, anchor='ls')          # y is the baseline
        xs = []
        for i, c in enumerate(t):
            a = x0 + f.getlength(t[:i])
            b = x0 + f.getlength(t[:i + 1])
            jit = rng.normal(0, 1.2)                               # the OCR's places are rough
            xs.append([(a / big) + jit, (b / big) + jit])
        top = y / big - size * .8
        rows.append({'id': f'l{n:03d}', 'block': f'b{n}' if own_blocks else 'b0',
                     'box': [margin, round(top, 1), margin + f.getlength(t) / big, round(y / big + size * .3, 1)],
                     'read': t, 'x': [[round(a, 1), round(b, 1)] for a, b in xs], 'text': t, 'use': True})
    if wear:
        im = _worn(im, wear, rng)
    im = im.filter(ImageFilter.GaussianBlur(1.2 + .5 * wear)).resize((w, h), Image.LANCZOS)
    a = np.asarray(im, np.float32)
    a = a * rng.uniform(.97, 1.0, a.shape) + rng.normal(0, 6 + 6 * wear, a.shape)
    a = 235 - (235 - np.clip(a, 0, 255)) * .9                     # grey paper, ink not quite black
    Image.fromarray(np.uint8(np.clip(a, 0, 255))).save(out.with_suffix('.png'))
    with open(out.with_suffix('.jsonl'), 'w', encoding='utf-8') as fh:
        for r in rows:
            fh.write(json.dumps(r) + '\n')
    return out.with_suffix('.png')


def book(folder: Path, pages: int = 3, lines: int = 24, seed: int = 1, **kw) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    return [page(folder / f'page-{p:03d}', text_lines(lines, rng), seed=seed + p, **kw) for p in range(1, pages + 1)]
