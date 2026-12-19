"""The overlay page as a review page: one file to send, text boxes whose corrections go back in
as rulings, and `score`, which counts the program's flags against a person's corrections."""
import collections
import csv
import json
import re
import shutil
import subprocess
from html.parser import HTMLParser

from overlay_proof import cli, pages, picture, score, synth


class Cards(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cards, self.srcs = [], []

    def handle_starttag(self, tag, a):
        a = dict(a)
        if tag == 'div' and 'line' in (a.get('class') or '').split():
            self.cards.append({'page': a['data-page'], 'id': a['data-id'], 'was': a['data-was']})
        if tag == 'input' and a.get('class') == 'text':
            self.cards[-1]['value'] = a['value']
        if tag == 'img':
            self.srcs.append(a['src'])


def cards(path):
    p = Cards()
    p.feed(path.read_text(encoding='utf-8'))
    return p


def test_one_file_with_text_boxes(tmp_path):
    ims = synth.book(tmp_path / 'b', pages=2, lines=12)
    cli.main(['learn', str(ims[0]), '--type', str(tmp_path / 't.npz')])
    cli.main(['check', str(ims[1]), '--type', str(tmp_path / 't.npz'), '--out', str(tmp_path / 'o')])
    got = cards(tmp_path / 'o' / 'index.html')
    assert len(got.cards) == 12
    assert got.srcs and all(s.startswith('data:image/png;base64,') for s in got.srcs)   # nothing to send beside it
    L = pages.read_lines(ims[1].with_suffix('.jsonl'))
    assert [(c['page'], c['id'], c['was'], c['value']) for c in got.cards] == \
           [(ims[1].stem, l['id'], l['text'], l['text']) for l in L]
    if shutil.which('node'):                       # the page's script must at least parse
        js = re.search(r'<script>(.*)</script>', (tmp_path / 'o' / 'index.html').read_text(encoding='utf-8'), re.S).group(1)
        (tmp_path / 'page.js').write_text(js, encoding='utf-8')
        p = subprocess.run(['node', '--check', str(tmp_path / 'page.js')], capture_output=True, text=True)
        assert p.returncode == 0, p.stderr


def test_page_keys_are_rulings_keys(tmp_path):
    """A correction saved from the page, given back with --rulings, lands on its line."""
    ims = synth.book(tmp_path / 'b', pages=2, lines=12)
    cli.main(['learn', str(ims[0]), '--type', str(tmp_path / 't.npz')])
    cli.main(['check', str(ims[1]), '--type', str(tmp_path / 't.npz'), '--out', str(tmp_path / 'o')])
    before = cards(tmp_path / 'o' / 'index.html').cards
    c = before[3]
    R = tmp_path / 'corrections.jsonl'
    R.write_text(json.dumps({'page': c['page'], 'id': c['id'], 'text': 'a ruled line', 'was': c['was'], 'time': 1}) + '\n')
    cli.main(['check', str(ims[1]), '--type', str(tmp_path / 't.npz'), '--out', str(tmp_path / 'o2'), '--rulings', str(R)])
    after = cards(tmp_path / 'o2' / 'index.html').cards
    assert after[3]['value'] == 'a ruled line'
    assert [a['value'] for k, a in enumerate(after) if k != 3] == [b['value'] for k, b in enumerate(before) if k != 3]


def test_score_counts_real_errors(tmp_path, capsys):
    """The OCR's text has two wrong letters; the person ruled every line of the page."""
    ims = synth.book(tmp_path / 'b', pages=2, lines=12)
    cli.main(['learn', str(ims[0]), '--type', str(tmp_path / 't.npz')])
    J = ims[1].with_suffix('.jsonl')
    L = pages.read_lines(J)
    truth = [l['text'] for l in L]
    bad = {2: ('a', 'o'), 7: ('s', 'a')}
    for k, (x, y) in bad.items():
        assert x in L[k]['text']
        L[k]['text'] = L[k]['text'].replace(x, y, 1)
    J.write_text(''.join(json.dumps(l) + '\n' for l in L), encoding='utf-8')
    R = tmp_path / 'corrections.jsonl'
    R.write_text(''.join(json.dumps({'page': ims[1].stem, 'id': l['id'], 'text': t, 'was': l['text']}) + '\n'
                         for l, t in zip(L, truth)) + json.dumps({'page': 'nowhere', 'id': 'x', 'text': 'a', 'was': 'b'}) + '\n')
    capsys.readouterr()
    cli.main(['score', str(ims[1]), '--type', str(tmp_path / 't.npz'), '--rulings', str(R), '--json'])
    got = json.loads(capsys.readouterr().out)
    assert got['lines'] == 12 and got['errors'] == 2 and got['stale'] == 0 and got['unmatched_rulings'] == 1
    assert 1 <= got['caught'] <= 2 and len(got['missed']) == 2 - got['caught']
    assert {m['id'] for m in got['missed']} <= {L[k]['id'] for k in bad}
    # its flags are check's flags: on the lines left alone, every flag check lists is false
    cli.main(['check', str(ims[1]), '--type', str(tmp_path / 't.npz'), '--out', str(tmp_path / 'o')])
    with open(tmp_path / 'o' / 'flags.tsv', encoding='utf-8') as fh:
        rows = [r for r in csv.DictReader(fh, delimiter='\t') if r['kind'] not in ('unseen', 'worn', 'not set')]
    alone = {l['id'] for k, l in enumerate(L) if k not in bad}
    per = lambda ids: collections.Counter(i for i in ids if i in alone)
    assert per(r['line'] for r in rows) == per(f['id'] for f in got['false'])
    assert got['caught'] <= len({r['line'] for r in rows} & {L[k]['id'] for k in bad})


def test_places_one_error_a_run():
    assert len(score._places('the cot sat', 'the cat sat')) == 1
    assert len(score._places('the cxy sat', 'the cat sat')) == 1      # two letters side by side: one error
    assert len(score._places('tho cat sap', 'the cat sat')) == 2
    assert len(score._places('the ct sat', 'the cat sat')) == 1       # a letter left out
    assert len(score._places('take inthe air', 'take in the air')) == 1    # a space put in
    assert len(score._places('take in the air', 'take inthe air')) == 1    # a space taken out
    assert score._places('same', 'same') == []


def test_score_skips_lines_whose_text_moved_on(tmp_path, capsys):
    """A ruling made against another reading of the line is not counted."""
    ims = synth.book(tmp_path / 'b', pages=2, lines=6)
    cli.main(['learn', str(ims[0]), '--type', str(tmp_path / 't.npz')])
    L = pages.read_lines(ims[1].with_suffix('.jsonl'))
    R = tmp_path / 'corrections.jsonl'
    R.write_text(json.dumps({'page': ims[1].stem, 'id': L[0]['id'], 'text': L[0]['text'], 'was': 'an older reading'}) + '\n')
    capsys.readouterr()
    cli.main(['score', str(ims[1]), '--type', str(tmp_path / 't.npz'), '--rulings', str(R), '--json'])
    got = json.loads(capsys.readouterr().out)
    assert got['lines'] == 0 and got['stale'] == 1 and got['errors'] == 0


def test_unlearned_letters_are_named(tmp_path):
    """A letter the type has no picture of is drawn nowhere; the page says so on the line."""
    ims = synth.book(tmp_path / 'b', pages=2, lines=6)
    cli.main(['learn', str(ims[0]), '--type', str(tmp_path / 't.npz')])
    J = ims[1].with_suffix('.jsonl')
    L = pages.read_lines(J)
    L[2]['text'] = 'Ж' + L[2]['text'][1:]
    J.write_text(''.join(json.dumps(l, ensure_ascii=False) + '\n' for l in L), encoding='utf-8')
    cli.main(['check', str(ims[1]), '--type', str(tmp_path / 't.npz'), '--out', str(tmp_path / 'o')])
    page = (tmp_path / 'o' / 'index.html').read_text(encoding='utf-8')
    named = re.findall(r'line (\d+)(?:<[^>]*>)? · not learned yet: ([^<]*)<', page)
    assert any(n == '3' and 'Ж' in s.split() for n, s in named)
    assert 'class="unl"' in page                  # the page says what the yellow means


def test_rare_letters_with_a_picture_are_not_unlearned():
    """Only a letter with no picture (k < 0) gets the yellow band.  One seen even once or twice is
    drawn, so the reader can hold it against the scan."""
    assert picture.unlearned({'k': [0, 1, -1, 0]}) == [2]


def test_a_few_red_pixels_keep_their_red():
    """A line is mostly black, white and grey; the few red pixels of a wrong letter must come
    out red in the page's picture, not as the nearest of the common colours."""
    import base64
    import io

    import numpy as np
    from PIL import Image
    ink, type_ = np.zeros((80, 400)), np.zeros((80, 400))
    ink[20:60, :380] = type_[20:60, :380] = np.linspace(.05, 1, 380)   # agreed ink, every strength
    ink[60:75, :380] = np.linspace(0, 1, 380)            # scan ink alone, every strength: many blues
    type_[5:20, :380] = np.linspace(0, .5, 380)          # and some pale reds
    type_[20:60, 390:394] = 1                            # a stroke only the text has
    ink[20:60, 396:400] = 1                              # a stroke only the scan has
    both = picture.laid_over(ink, type_)
    src = picture.png_data(both)
    got = np.asarray(Image.open(io.BytesIO(base64.b64decode(src.split(',')[1]))).convert('RGB')) / 255
    assert np.abs(got - both).max() < .16
    r, g, b = got[40, 392]
    assert r > .9 and g < .15 and b < .15
    r, g, b = got[40, 398]
    assert r < .1 and b > .9
    pale = picture.laid_over(np.full((4, 4), .2), np.zeros((4, 4)))     # a faint stroke of scan ink
    got = np.asarray(Image.open(io.BytesIO(base64.b64decode(picture.png_data(pale).split(',')[1]))).convert('RGB')) / 255
    assert got[0, 0, 2] - got[0, 0, 0] > .05                             # still blue, not white
    pale = picture.laid_over(np.zeros((4, 4)), np.full((4, 4), .2))     # and of type ink
    got = np.asarray(Image.open(io.BytesIO(base64.b64decode(picture.png_data(pale).split(',')[1]))).convert('RGB')) / 255
    assert got[0, 0, 0] - got[0, 0, 2] > .05


def test_a_picture_keeps_only_the_colours_it_uses():
    import base64
    import io

    import numpy as np
    from PIL import Image
    im = picture.laid_over(np.eye(8), np.eye(8)[::-1])
    got = Image.open(io.BytesIO(base64.b64decode(picture.png_data(im).split(',')[1])))
    assert got.mode == 'P' and len(got.getpalette()) // 3 <= 4


def test_a_band_reaches_the_ink_of_its_neighbours():
    """The OCR can place an unlearned letter off its middle (on the breathing of a capital like Ἦ).
    Its band runs from the ink of the letter before to the ink of the letter after, so the whole
    letter lies on yellow."""
    import numpy as np
    from overlay_proof import typefit as tf
    T = np.zeros((1, tf.H, tf.W))
    T[0, 20:60, tf.HALF - 10:tf.HALF + 11] = 1          # a learned letter 21 columns wide
    xi, k = [100, 140, 220], [0, -1, 0]                  # the unlearned letter's ink is at 150..200
    band = picture.bands(xi, k, [False] * 3, T, 300)
    assert band[111:210].all()                           # from the first letter's ink to the last's
    assert not band[:111].any() and not band[210:].any()
    band = picture.bands(xi, k, [False, False, True], T, 300)    # a word space after it: half a letter
    assert band[111:140 + 24].all() and not band[140 + 24:].any()
    band = picture.bands([125, 140, 155], k, [False] * 3, T, 300)    # neighbours close: never on their ink
    assert band[136:145].all() and not band[:136].any() and not band[145:].any()
