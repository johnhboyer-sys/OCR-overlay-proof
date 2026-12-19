"""One test for each finding of the outside reviews (Codex, 2026-12-18) that was fixed."""
import json
import random

import numpy as np
import pytest
from PIL import Image, ImageDraw

from overlay_proof import check, cli, marks, pages, rulings, synth, typefit as tf

ALTO = '''<?xml version="1.0"?>
<alto xmlns="http://www.loc.gov/standards/alto/ns-v4#"><Description>{unit}</Description><Layout><Page><PrintSpace>
<TextBlock ID="b1">{lines}</TextBlock></PrintSpace></Page></Layout></alto>'''


def alto(tmp_path, lines, unit=''):
    p = tmp_path / 'a.xml'
    p.write_text(ALTO.format(lines=lines, unit=unit))
    return pages.read_lines(p)


# 8: hyphen and spaces in ALTO
def test_alto_keeps_hyp_and_follows_sp(tmp_path):
    (l,) = alto(tmp_path, '<TextLine ID="l1" HPOS="0" VPOS="0" WIDTH="100" HEIGHT="10">'
                          '<String CONTENT="a" HPOS="0" VPOS="0" WIDTH="5" HEIGHT="10"/>'
                          '<String CONTENT="b" HPOS="5" VPOS="0" WIDTH="5" HEIGHT="10"/><SP/>'
                          '<String CONTENT="frag" HPOS="20" VPOS="0" WIDTH="40" HEIGHT="10"/>'
                          '<HYP CONTENT="-" HPOS="60" VPOS="0" WIDTH="5" HEIGHT="10"/></TextLine>')
    assert l['read'] == 'ab frag-' and len(l['x']) == len(l['read'])


def test_alto_without_sp_spaces_every_string(tmp_path):
    (l,) = alto(tmp_path, '<TextLine ID="l1" HPOS="0" VPOS="0" WIDTH="100" HEIGHT="10">'
                          '<String CONTENT="one" HPOS="0" VPOS="0" WIDTH="30" HEIGHT="10"/>'
                          '<String CONTENT="two" HPOS="40" VPOS="0" WIDTH="30" HEIGHT="10"/></TextLine>')
    assert l['read'] == 'one two'


# 9: polygon geometry and units
def test_alto_polygon_box(tmp_path):
    (l,) = alto(tmp_path, '<TextLine ID="l1"><Shape><Polygon POINTS="10,20 90,20 90,40 10,40"/></Shape>'
                          '<String CONTENT="ab" HPOS="10" VPOS="20" WIDTH="80" HEIGHT="20"/></TextLine>')
    assert l['box'] == [10, 20, 90, 40]


def test_alto_refuses_other_units(tmp_path):
    with pytest.raises(ValueError, match='inch1200'):
        alto(tmp_path, '<TextLine ID="l1" HPOS="0" VPOS="0" WIDTH="100" HEIGHT="10">'
                       '<String CONTENT="a" HPOS="0" VPOS="0" WIDTH="5" HEIGHT="10"/></TextLine>',
             unit='<MeasurementUnit>inch1200</MeasurementUnit>')


PAGE = '''<?xml version="1.0"?>
<PcGts xmlns="http://schema.primaresearch.org/PAGE/gts/pagecontent/2019-07-15"><Page>
<TextRegion id="r1"><TextLine id="t1"><Coords points="0,0 200,0 200,20 0,20"/>{words}
<TextEquiv index="2"><Unicode>old</Unicode></TextEquiv><TextEquiv index="1"><Unicode>{line}</Unicode></TextEquiv>
</TextLine></TextRegion></Page></PcGts>'''


# 7: lowest index wins
def test_page_takes_lowest_index(tmp_path):
    p = tmp_path / 'p.xml'
    p.write_text(PAGE.format(words='', line='new'))
    assert pages.read_lines(p)[0]['read'] == 'new'


# 6: partial words do not replace the line
def test_page_partial_words_keep_the_line(tmp_path):
    words = ('<Word id="w1"><Coords points="0,0 40,0 40,20 0,20"/><TextEquiv><Unicode>one</Unicode></TextEquiv></Word>'
             '<Word id="w2"><Coords points="50,0 90,0 90,20 50,20"/></Word>')
    p = tmp_path / 'p.xml'
    p.write_text(PAGE.format(words=words, line='one two'))
    assert pages.read_lines(p)[0]['read'] == 'one two'


# 11, 12: the gutter-number rule on a drawn two-column page
def two_columns(tmp_path, rows):
    """rows: [(left words, right words)], each word (text, x0, x1); one line of the OCR per row,
    running across both columns as Kraken's layout does."""
    im = Image.new('L', (600, 40 * len(rows) + 40), 255)
    d = ImageDraw.Draw(im)
    lines = []
    for n, row in enumerate(rows):
        y = 20 + 40 * n
        words, read, xs = [w for side in row for w in side], [], []
        for k, (w, a, b) in enumerate(words):
            d.rectangle((a, y, b, y + 20), fill=0)
            if k:
                read.append(' ')
                xs.append([xs[-1][1], a])
            read.append(w)
            step = (b - a) / len(w)
            xs += [[a + i * step, a + (i + 1) * step] for i in range(len(w))]
        r = ''.join(read)
        lines.append({'id': f'l{n}', 'block': 'b', 'box': [words[0][1], y, words[-1][2], y + 20],
                      'read': r, 'text': r, 'x': xs, 'use': False})
    p = tmp_path / 'two.png'
    im.save(p)
    return p, lines


def body(words_at, start, n):
    return [(w, start + 45 * i, start + 45 * i + 40) for i, w in enumerate(words_at[:n])]


def test_hanging_word_is_kept(tmp_path):
    rows = [(body(['aaaa', 'bbbb', 'cccc', 'dddd', 'eeee'], 60, 5), body(['ffff', 'gggg', 'hhhh'], 380, 3))
            for _ in range(6)]
    rows[2] = ([('Et', 20, 39)] + body(['aaaa', 'bbbb', 'cccc', 'dddd', 'eeee'], 45, 5), rows[2][1])
    p, L = two_columns(tmp_path, rows)
    got = pages.split_columns(p, L)
    assert any(l['read'].startswith('Et ') for l in got)


def test_gutter_numbers_on_every_line_are_taken_off(tmp_path):
    rows = [(body(['aaaa', 'bbbb', 'cccc'], 40, 3), [('10', 300, 318)] + body(['ffff', 'gggg', 'hhhh'], 360, 3))
            for _ in range(6)]
    p, L = two_columns(tmp_path, rows)
    got = [l for l in pages.split_columns(p, L) if l['id'].endswith('R')]
    assert got and all(not l['read'].startswith('10') for l in got)


# 1, 2: lines that cannot be set are listed, and check refuses to report on nothing
def test_skipped_lines_are_listed(tmp_path):
    ims = synth.book(tmp_path, pages=1, lines=6)
    L = pages.read_lines(ims[0].with_suffix('.jsonl'))
    L[3]['text'] = ''
    skipped = []
    pages.columns(ims[0], L, name='p', skipped=skipped)
    assert [(k['id'], k['why']) for k in skipped] == [(L[3]['id'], 'no text')]
    skipped = []
    assert pages.columns(ims[0], L[:2], name='p', skipped=skipped, least=3) == []
    assert len(skipped) == 2 and skipped[0]['why'].startswith('block of 2')


def test_check_refuses_when_nothing_is_set(tmp_path):
    ims = synth.book(tmp_path / 'b', pages=1, lines=6)
    L = [json.loads(x) for x in ims[0].with_suffix('.jsonl').read_text().splitlines()]
    for x in L:
        x['text'] = ''
    ims[0].with_suffix('.jsonl').write_text(''.join(json.dumps(x) + '\n' for x in L))
    with pytest.raises(SystemExit, match='no line could be set'):
        cli.main(['learn', str(ims[0]), '--type', str(tmp_path / 't.npz')])


def test_learn_says_when_there_is_too_little(tmp_path):
    ims = synth.book(tmp_path / 'b', pages=1, lines=6)
    L = [json.loads(x) for x in ims[0].with_suffix('.jsonl').read_text().splitlines()][:1]
    ims[0].with_suffix('.jsonl').write_text(''.join(json.dumps(x) + '\n' for x in L))
    with pytest.raises(SystemExit, match='too little text'):
        cli.main(['learn', str(ims[0]), '--type', str(tmp_path / 't.npz')])


# 3: a worn letter's missing dot is still flagged
def test_worn_does_not_hide_a_dot():
    l = {'ch': ['n', 'i', 'n'], 'k': np.array([0, 1, 0]), 'xi': np.array([10, 30, 50]), 'P': np.zeros((5, 80))}
    nan = np.full(3, np.nan)
    s = {'margin': np.array([0., 0., 0.]), 'free': np.array([0., 9., 0.]), 'alien': np.array([0., 0., 0.]),
         'held': np.array([1., .9, 1.]), 'other': ['', 'ı', ''], 'loose': [],
         'dot': np.array([np.nan, .1, np.nan]), 'tight': []}
    kinds = {f['kind'] for f in tf.flags(l, s, count=np.array([50, 50]))}
    assert kinds == {'worn', 'dot'}
    del nan


# 5: sparse inputs do not crash
def test_widths_with_no_pairs():
    r, q = tf.widths([{'k': np.array([0]), 'gap': [False], 'xi': np.array([5])}], 3)
    assert r.shape == (3,) and np.all(r == 12)


# 13, 15: the marks table
def test_kept_longer_mark_is_not_broken_up(tmp_path):
    t = tmp_path / 'm.tsv'
    t.write_text('ocr writes\ttimes\twrite as\n,,\t3\t,,\n,\t9\t‚\n', encoding='utf-8')
    assert marks.apply('a,, b, c', marks.load(t)) == 'a,, b‚ c'


def test_marks_leave_other_spacing_alone():
    assert marks.apply('  centred  title ', {'¬': '-'}) == '  centred  title '
    assert marks.apply('ab¬', {'¬': '-'}) == 'ab-'


# 18, 19, 20: the command line
def test_jsonl_use_false_is_believed(tmp_path):
    ims = synth.book(tmp_path, pages=1, lines=6)
    L = [json.loads(x) for x in ims[0].with_suffix('.jsonl').read_text().splitlines()]
    L[1]['use'] = False
    ims[0].with_suffix('.jsonl').write_text(''.join(json.dumps(x) + '\n' for x in L))
    cols = cli._columns([ims[0]], True, None, lambda *a: None)
    use = {l['id']: l['use'] for c in cols for l in c}
    assert use[L[1]['id']] is False and use[L[0]['id']] is True


def test_same_file_name_in_two_folders(tmp_path):
    a, b = tmp_path / 'vol1' / 'p001.png', tmp_path / 'vol2' / 'p001.png'
    n = cli._names([a, b, tmp_path / 'vol1' / 'p002.png'])
    assert n[a] != n[b] and n[tmp_path / 'vol1' / 'p002.png'] == 'p002'


def test_columns_must_be_one_or_two(tmp_path, capsys):
    ims = synth.book(tmp_path, pages=1, lines=6)
    with pytest.raises(SystemExit):
        cli.main(['marks', str(ims[0]), '--out', str(tmp_path / 'm'), '--columns', '0'])
    assert 'invalid choice' in capsys.readouterr().err


# 17: measure says when a kind was not planted
def test_report_names_kinds_not_planted():
    m = {'columns': 1, 'lines': 3, 'false': [], 'caught': {'letter': 2}, 'planted': {'letter': 2}, 'missed': {}}
    out = check.report(m)
    assert 'digit        not planted' in out
    assert check.report({**m, 'lines': 0}).startswith('no lines')


# 4: a sort seen too seldom does not judge another
def test_rare_sort_is_not_named_as_the_fit(tmp_path):
    ims = synth.book(tmp_path, pages=2, lines=24)
    cols = cli._columns([ims[0]], True, None, lambda *a: None)
    ty = check.learn(cols)
    L = pages.read_lines(ims[1].with_suffix('.jsonl'))
    n = next(i for i, l in enumerate(L) if 'c' in l['text'])
    L[n]['text'] = L[n]['text'].replace('c', 'e', 1)          # the ink shows c, the text says e
    col = [c for c in pages.columns(ims[1], L, name='p') for l in c if l['id'] == L[n]['id']][0]

    def fits_named(count):
        t = tf.Type(ty.sorts, ty.T, ty.off, ty.r, ty.q, count)
        (done, here), = check.check([col], t)
        line = next(l for l in done if l['id'] == L[n]['id'])
        return [f['fits'] for f in check.flags(line, here)]

    assert 'c' in fits_named(ty.count)                         # well seen, c is named
    rare = ty.count.copy()
    rare[ty.sorts.index('c')] = 1
    assert 'c' not in fits_named(rare)


def test_rulings_are_read_as_nfc(tmp_path):
    """A ruling written by hand in decomposed form reads the same as one the page saves."""
    R = tmp_path / 'r.jsonl'
    R.write_text(json.dumps({'page': 'p', 'id': 'l1', 'text': 'α\u0301ρ', 'was': 'ά', 'time': 0}) + '\n',
                 encoding='utf-8')
    assert rulings.load(R)[('p', 'l1')]['text'] == 'άρ'


def test_drop_reaches_letters_whose_every_neighbour_has_a_mark():
    """In a word whose letters all carry a mark Unicode cannot compose, a letter can still be dropped."""
    for seed in range(5):
        got = check.plant('ȣ͂ȣ͂', 'drop', random.Random(seed))
        assert got and got[0] == 'ȣ͂' and got[2] == 'ȣ͂->' and check.sorts_in(got[0], got[3]) == [0]


def test_a_planted_place_is_counted_as_sorts_in_counts_it():
    """Text with a decomposed letter (as the marks table can leave it): the span must still name the
    letters on both sides of the hole."""
    for seed in range(10):
        new, i, what, span = check.plant('a\u0301 ȣ͂b', 'drop', random.Random(seed))
        assert check.sorts_in(new, span), (new, what, span)


def test_changed_to_nothing_names_no_sort():
    assert check.changed('ȣ͂', '') == []
    assert check.changed('ab', '') == []


# Codex's review before v0.1 (2026-12-19)

def test_a_line_left_as_it_was_does_not_undo_a_fix(tmp_path):
    """Two proofreaders' files joined: the second ticked the page read through but left the line
    as the OCR had it.  The first one's fix stands; a later real change still wins."""
    R = tmp_path / 'r.jsonl'
    rows = [{'page': 'p', 'id': 'l1', 'text': 'æque', 'was': 'aque', 'time': 1},
            {'page': 'p', 'id': 'l1', 'text': 'aque', 'was': 'aque', 'time': 2}]
    R.write_text(''.join(json.dumps(r) + '\n' for r in rows), encoding='utf-8')
    assert rulings.load(R)[('p', 'l1')]['text'] == 'æque'
    with open(R, 'a', encoding='utf-8') as fh:
        fh.write(json.dumps({'page': 'p', 'id': 'l1', 'text': 'atque', 'was': 'aque', 'time': 3}) + '\n')
    assert rulings.load(R)[('p', 'l1')]['text'] == 'atque'


def test_a_rulings_file_that_is_not_there_is_an_error(tmp_path):
    """A misspelt --rulings must not quietly mean no corrections."""
    with pytest.raises(SystemExit, match='no rulings file'):
        rulings.load(tmp_path / 'correction.jsonl')


def test_two_column_order_of_a_page_with_no_lines():
    from overlay_proof import align
    assert align.order([], True) == []


def test_type_is_saved_at_the_name_given(tmp_path):
    """numpy adds .npz to a bare name; learn --type booktype and check --type booktype must agree."""
    ty = tf.Type(['a', 'b'], np.zeros((2, 4, 4), np.float32), np.zeros((2, 2)), np.zeros(2), np.zeros(2),
                 np.ones(2, int))
    ty.save(tmp_path / 'booktype')
    assert (tmp_path / 'booktype').exists() and not (tmp_path / 'booktype.npz').exists()
    assert tf.Type.load(tmp_path / 'booktype').sorts == ['a', 'b']


def test_spaces_round_a_ruling_do_not_change_what_it_rules(tmp_path):
    R = tmp_path / 'r.jsonl'
    rows = [{'page': 'p', 'id': 'l1', 'text': 'æque', 'was': ' aque ', 'time': 1},
            {'page': 'p', 'id': 'l1', 'text': ' aque ', 'was': ' aque ', 'time': 2}]
    R.write_text(''.join(json.dumps(r) + '\n' for r in rows), encoding='utf-8')
    assert rulings.load(R)[('p', 'l1')]['text'] == 'æque'


def test_learn_refuses_a_type_named_like_its_sheet(tmp_path):
    with pytest.raises(SystemExit, match='type file'):
        cli.main(['learn', str(tmp_path / 'a.png'), '--type', str(tmp_path / 'book.png')])
