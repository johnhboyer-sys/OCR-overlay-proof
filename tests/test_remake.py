"""When a line may be printed again from the learned type.  The failing case comes first: a page
printed with [GG8: whose text says IGG8:.  In a type like Times, with no [ learned, the check has no
flag on it, so the first rule tried (no flag but `worn`, every letter learned) printed the wrong letter."""
import json
import random

import numpy as np
import pytest

from overlay_proof import characters, check, cli, pages, synth, typefit as tf

RIGHT, WRONG = 'natura est [GG8: secundum', 'natura est IGG8: secundum'


def columns(im):
    return pages.columns(im, pages.read_lines(im.with_suffix('.jsonl')), name=im.stem)


def retext(im, n, text):
    """Line n of the page as an OCR misread it."""
    f = im.with_suffix('.jsonl')
    L = [json.loads(s) for s in open(f, encoding='utf-8')]
    L[n]['read'] = L[n]['text'] = text
    f.write_text(''.join(json.dumps(l) + '\n' for l in L), encoding='utf-8')


def serif():
    """FreeSerif where the machine has it; else None, Pillow's own font, whose I and [ are less alike."""
    try:
        return synth.font(20, 'FreeSerif.ttf').path
    except OSError:
        return None


@pytest.fixture(scope='module')
def miss(tmp_path_factory):
    """(the type before it saw a bracket, and after; the page printed with [GG8: whose text says IGG8:)"""
    d, font = tmp_path_factory.mktemp('miss'), serif()
    say = [f'{a} {t} {b}' for t, a, b in zip(synth.text_lines(18, random.Random(4), 28), ['IGG8:', 'GI8:', 'I8 G:', 'G8I:'] * 6,
                                             ['8IG', 'GI8', 'IG:', 'II8G'] * 6)]
    never = check.learn(columns(synth.page(d / 'plain', say, seed=1, font_path=font)))
    both = tf.extend(never, columns(synth.page(d / 'marked', [s.replace('I', '[') for s in say[:10]], seed=2, font_path=font)))
    test = synth.page(d / 'test', [RIGHT] + say[:4], seed=3, font_path=font)
    retext(test, 0, WRONG)
    return never, both, test


def test_the_miss_with_no_bracket_learned(miss):
    never, _, test = miss
    assert '[' not in never.idx and never.count[never.idx['I']] >= check.ENOUGH
    (col, here), = check.check(columns(test), never)
    if serif():                                                           # the old rule's miss
        assert {f['kind'] for f in check.flags(col[0], here, all_kinds=True)} <= {'worn'}
    ok, why = check.remake(col[0], here, second=WRONG)                    # even where both readings share it
    assert not ok and any(w.startswith("look-alike: 'I'") and '[' in w for w in why), why


def test_the_miss_with_the_bracket_learned(miss):
    _, both, test = miss
    assert both.count[both.idx['[']] >= check.ENOUGH
    (col, here), = check.check(columns(test), both)
    ok, why = check.remake(col[0], here, second=WRONG)
    assert not ok and any("'I'" in w and '[' in w and w.startswith(('flag', 'margin')) for w in why), why


FORMS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,:;'-[]()|!?&"


@pytest.fixture(scope='module')
def drawn(tmp_path_factory):
    """Pillow's own font as a type: every letter it has, drawn and not learned, for the rule needs far
    more pages to learn them all than a test has time for.  (type, a page set by it)"""
    from PIL import Image, ImageDraw, ImageFilter
    big, s = 2 * 28, tf.PITCH / 40 / 2                   # as `synth.page` draws, and `pages.columns` enlarges
    f, T, r, q = synth.font(big), [], [], []
    sorts = list(FORMS) + ['fi', 'fl', 'ff', 'ffi', 'ffl']
    for c in sorts:
        im = Image.new('L', (400, 300), 255)
        ImageDraw.Draw(im).text((200, 150), c, font=f, fill=0, anchor='ls')
        im = im.filter(ImageFilter.GaussianBlur(1.2)).resize((round(400 * s), round(300 * s)), Image.LANCZOS)
        ink = np.pad(np.clip((255 - np.asarray(im, np.float32)) / 215 * 1.15 - .1, 0, 1), tf.HALF)
        on = np.flatnonzero(ink.sum(0) > .5)
        x, y = int(round((on[0] + on[-1]) / 2)), int(round(150 * s)) + tf.HALF
        T.append(ink[y - tf.UP:y + tf.DOWN, x - tf.HALF:x + tf.HALF + 1])
        a = 200 * s + tf.HALF                            # where its advance starts
        q.append(x - a)
        r.append(a + f.getlength(c) * s - x)
    n = np.zeros(len(sorts))
    ty = tf.Type(sorts, np.stack(T).astype(np.float32), n, np.array(r), np.array(q), n.astype(int) + 100)
    say = ['quod eum uterque nos', 'SECVNDVM NATVRAM', 'the raven, a cat: do'] * 2
    im = synth.page(tmp_path_factory.mktemp('drawn') / 'page', say, seed=5)
    return ty, im, say


@pytest.fixture
def known(monkeypatch):
    """The look-alike table cut to the letters Pillow's font has: it has no accented ones."""
    has = lambda f: all(c in FORMS for c in f)
    monkeypatch.setattr(check, 'LOOKS', {f: [g for g in G if has(g)] for f, G in check.LOOKS.items() if has(f)})


def test_a_right_line_is_remade_and_a_wrong_one_is_not(drawn, known):
    ty, im, say = drawn
    (col, here), = check.check(columns(im), ty)
    for l, text in zip(col[:3], say):
        assert check.remake(l, here, second='  ' + text.replace(' ', '  ')) == (True, [])
    l = col[0]
    for wrong in ('quod cum uterque nos', 'quod eum uterqne nos', 'quod eum utcrque nos', 'qnod eum uterque nos'):
        check.reset(l, wrong, here)
        ok, why = check.remake(l, here, second=wrong)
        assert not ok, wrong
    check.reset(l, say[0], here)


def test_the_second_reading(drawn, known):
    ty, im, say = drawn
    (col, here), = check.check(columns(im), ty)
    assert check.remake(col[0], here) == (False, ['second reading: none given'])
    ok, why = check.remake(col[0], here, second=say[0].replace('eum', 'cum'))
    assert not ok and len(why) == 1 and why[0].startswith('second reading: differs')
    assert not check.remake(col[0], here, second='quodeum uterque nos')[0]          # a space more or less is a difference
    assert check.remake(col[0], here, need_second=False) == (True, [])


def test_a_look_alike_seen_too_seldom_blocks_the_line(drawn, known):
    ty, im, _ = drawn
    ty = tf.Type(ty.sorts, ty.T, ty.off, ty.r, ty.q, ty.count.copy())
    ty.count[ty.idx['c']] = check.ENOUGH - 1
    (col, here), = check.check(columns(im), ty)
    ok, why = check.remake(col[0], here, need_second=False)
    assert not ok and "look-alike: 'e' could be c, not learned well enough" in why


def test_a_mark_the_text_leaves_out_blocks_the_line(drawn, known):
    ty, im, say = drawn
    (col, here), = check.check(columns(im), ty)
    for wrong in ('the raven a cat: do', 'the raven, a cat do'):
        check.reset(col[2], wrong, here)
        ok, why = check.remake(col[2], here, need_second=False)
        assert not ok and any('leaves out' in w for w in why), why


def test_a_bracket_set_for_the_other_does_not_beat_it(drawn, known):
    """In FreeSerif the stem of [ is at the left of its room and that of ] at the right, so that the
    right bracket, tried only where its room fits, stood pixels off the ink the wrong one was set on."""
    ty, _, _ = drawn
    q, r = ty.q.copy(), ty.r.copy()
    q[ty.idx['[']], r[ty.idx['[']], q[ty.idx[']']], r[ty.idx[']']] = 5, 14, 14, 5
    ty = tf.Type(ty.sorts, ty.T, ty.off, r, q, ty.count)
    say = ['quod [eum] nos', 'quod eum] nos', 'quod [eum nos']
    im = synth.page(drawn[1].parent / 'brackets', say, seed=6)
    (col, here), = check.check(columns(im), ty)
    for l, wrong, has in ((col[1], 'quod eum[ nos', '['), (col[2], 'quod ]eum nos', ']')):
        check.reset(l, wrong, here)
        got = [c for c in check.contests(l, here) if l['ch'][c[0]] == has and c[2] in '[]']
        assert got and all(c[5] < 0 for c in got), got


def test_a_spoilt_picture_blocks_the_line(drawn, known):
    """However many copies it was learned from.  An 'e' with a strip of another letter beside it would be
    printed so; one that came out in bits would lose to any letter, so it does not count as learned."""
    ty, im, _ = drawn
    for ch in ty.sorts:
        assert tf.spoilt(ty.T[ty.idx[ch]], ch) == '', ch
    strip, bits = ty.T.copy(), ty.T.copy()
    e = ty.idx['e']
    strip[e, 20:tf.UP, 52:55] = .5
    bits[e] = 0
    for a, b in ((20, 20), (20, 34), (30, 27), (40, 20), (40, 34)):
        bits[e, a:a + 5, b:b + 5] = .8
    for T, says in ((strip, "picture: 'e' was learned with a piece of another letter"), (bits, "look-alike: 'e' could be")):
        (col, here), = check.check(columns(im), tf.Type(ty.sorts, T, ty.off, ty.r, ty.q, ty.count))
        ok, why = check.remake(col[0], here, need_second=False)
        assert not ok and any(w.startswith(says) for w in why), why


def test_a_mark_the_table_lacks_blocks_the_line(drawn, known, monkeypatch):
    ty, im, _ = drawn
    monkeypatch.delitem(check.LOOKS, 'q')
    (col, here), = check.check(columns(im), ty)
    assert any(w == "look-alike: 'q' has none listed" for w in check.remake(col[0], here, need_second=False)[1])


def test_nobody_need_say_what_the_book_prints(drawn, known, tmp_path, capsys):
    """A type that never saw a bracket, a bar, a j or a k: no line with an h is safe, until
    `characters` finds none of them on the pages.  A k the OCR read as h is still held back."""
    ty, _, _ = drawn
    n = ty.count.copy()
    n[[ty.idx[c] for c in '[]|jkwJKW']] = 0
    ty = tf.Type(ty.sorts, ty.T, ty.off, ty.r, ty.q, n)
    say = ['quod haec habet', 'thema horum', 'quod eum uterque nos', 'haec sunt'] * 2 + ['quod kaec et nos']
    im = synth.page(tmp_path / 'page', say, seed=8)
    retext(im, 8, 'quod haec et nos')
    ty.save(tmp_path / 't.npz')
    run = lambda what, *more: (capsys.readouterr(), cli.main([what, str(im), '--type', str(tmp_path / 't.npz'), '--json', *more]),
                               json.loads(capsys.readouterr().out))[2]
    reasons = lambda got: [[w for w in r['why'] if not w.startswith('second')] for r in got['by_line']]
    strict = reasons(run('check', '--out', str(tmp_path / 'o')))
    assert any('could be' in w and 'k' in w and w.endswith('not learned well enough') for w in strict[0])
    auto = reasons(run('check', '--out', str(tmp_path / 'o'), '--characters', 'auto'))
    assert auto[0] == [] and auto[1] == [] and any(w.startswith(("look-alike: 'h' is unlike", 'flag')) for w in auto[8]), auto

    got = run('characters', '--out', str(tmp_path / 'c'))
    assert got['printed'] == [] and not any(got['found'].values())
    page = open(got['page'], encoding='utf-8').read()
    assert page.count('type="checkbox"') == len(characters.SETS) and '@' not in page.split('<script>')[0].split('</style>')[1]
    assert page.split('read as ')[1][0] == 'h'                                 # the k's picture comes first
    assert reasons(run('check', '--out', str(tmp_path / 'o'), '--characters', got['characters'])) == auto
    # a person ticks the k: then it must be learned
    ticks = json.loads(open(got['characters'], encoding='utf-8').read())
    (tmp_path / 'mine.json').write_text(json.dumps({**ticks, 'printed': ['j, k and w']}), encoding='utf-8')
    assert any(w.startswith("look-alike: 'h' could be k") for w in reasons(run('check', '--out', str(tmp_path / 'o'), '--characters', str(tmp_path / 'mine.json')))[0])
    (tmp_path / 'bad.json').write_text('[]', encoding='utf-8')
    with pytest.raises(SystemExit, match='not a file saved'):
        run('check', '--out', str(tmp_path / 'o'), '--characters', str(tmp_path / 'bad.json'))


def test_rn_is_never_told_from_m(drawn, tmp_path):
    """A broken m can win as rn by most of a clean print's lead, so rn keeps its scan; m need not."""
    im = synth.page(tmp_path / 'page', ['interna', 'intema'], seed=6)
    (col, here), = check.check(columns(im), drawn[0])
    rn, m = (check.remake(l, here, need_second=False)[1] for l in col)
    assert any(w.startswith("margin: 'rn'") and 'm' in w.split('beat')[1] for w in rn), rn
    assert not any(w.startswith("margin: 'm'") for w in m), m


def test_a_faint_accent_never_learned_is_held_back(drawn, tmp_path):
    """No accented u was learned.  A worn accent is no further from a plain u than ODD, and is caught by where it stands."""
    ty = drawn[0]
    keep = np.array([s not in 'ùúûü' for s in ty.sorts])
    ty = tf.Type([s for s, k in zip(ty.sorts, keep) if k], ty.T[keep], ty.off[keep], ty.r[keep], ty.q[keep], ty.count[keep])
    im = synth.page(tmp_path / 'page', ['quod haec sunt'] * 3, seed=4)
    (col, here), = check.check(columns(im), ty)
    odd = lambda l: [w for w in check.remake(l, here, need_second=False, absent='ùúûü')[1] if "'u' is unlike" in w]
    n = len('quodhaecs')
    assert all(l['ch'][n] == 'u' and not odd(l) for l in col)

    def ink(l, rows, cols, dark):                       # Pillow's font has no ú, so its accent is painted on
        x, y = int(l['xi'][n]), tf.EDGE + tf.UP
        l['P'] = l['P'].copy()
        l['P'][y + rows[0]:y + rows[1], x + cols[0]:x + cols[1]] = dark
        l.pop('unlike', None)
        return check.unlike(l, here)[n]
    whole, outside = ink(col[1], (-31, -26), (-1, 4), .3)
    assert whole <= check.ODD and outside > check.STANDS and odd(col[1])
    whole, outside = ink(col[2], (-12, -6), (-12, 0), 0)                    # a gap in the left stem
    assert whole > check.ODD and outside <= check.STANDS and odd(col[2])


def test_a_set_is_ticked_when_some_of_it_is_common():
    ty = tf.Type(['e'], np.zeros((1, tf.H, tf.W), np.float32), np.zeros(1), np.zeros(1), np.zeros(1), np.array([50]))
    got = characters.choose(characters.found(['é' * check.ENOUGH, 'naïf'], ty))
    assert 'French' in got['printed'] and 'German' not in got['printed']
    out = characters.absent(got)
    assert 'é' not in out and 'ï' in out and '[' in out                          # one ï does not make it common
    assert set('àÿ') <= set(out) and not set('äöü') & set(characters.absent({**got, 'printed': got['printed'] + ['German']}))
    assert all(c in check.LOOKS for v in characters.SETS.values() for c in v if c.islower() or not c.isalpha())


def test_the_table_goes_both_ways_and_holds_what_is_planted():
    for f, G in check.LOOKS.items():
        assert G and all(f in check.LOOKS[g] for g in G), f
    for a, b in list(check.PAIRS.items()) + [('I', '['), ('rn', 'm'), ('in', 'm'), ('ri', 'n'), ('.', ','), ('f', 'ſ'), ('é', 'è')]:
        assert b in check.LOOKS[a] and a in check.LOOKS[b]


def test_a_look_alike_is_parted_into_sorts_as_the_text_is():
    l = {'text': 'fin til', 'ch': ['fi', 'n', 't', 'i', 'l'], 'k': np.arange(5)}
    R = check.rivals(l)
    assert (0, 1, 't', ['t', 'i']) in R and (0, 2, 'm', ['f', 'm']) in R           # ti for fi; m for the in of fin
    assert (2, 4, 'f', ['fi']) in R and (0, 1, 'l', ['fl']) in R                   # fi for ti; fl for fi


def test_json_gains_remake_and_why(drawn, tmp_path, capsys):
    ty, im, say = drawn
    ty.save(tmp_path / 't.npz')
    run = lambda *more: cli.main(['check', str(im), '--type', str(tmp_path / 't.npz'), '--out', str(tmp_path / 'o'), '--json', *more])
    capsys.readouterr()
    run()
    got = json.loads(capsys.readouterr().out)
    assert got['lines'] == 6 and len(got['by_line']) == 6
    assert all(r['remake'] is False and 'second reading: none given' in r['why'] for r in got['by_line'])
    # plain text, in a folder; one line of it reads otherwise
    (tmp_path / 'two').mkdir()
    (tmp_path / 'two' / f'{im.stem}.txt').write_text('\n'.join(['quod eum uterque nox'] + say[1:]), encoding='utf-8')
    run('--second', str(tmp_path / 'two'))
    got = json.loads(capsys.readouterr().out)
    said = [[w for w in r['why'] if w.startswith('second')] for r in got['by_line']]
    assert said[0] == ["second reading: differs, 'quod eum uterque nox'"] and not any(said[1:])
    # a lines file, with ids of its own
    L = [json.loads(s) for s in open(im.with_suffix('.jsonl'), encoding='utf-8')]
    (tmp_path / 'b.jsonl').write_text(''.join(json.dumps({**l, 'id': f'other{n}'}) + '\n' for n, l in enumerate(L)), encoding='utf-8')
    run('--second', str(tmp_path / 'b.jsonl'))
    got = json.loads(capsys.readouterr().out)
    assert not any(w.startswith('second') for r in got['by_line'] for w in r['why'])
    with pytest.raises(SystemExit, match='not a second one'):
        run('--second', str(im.with_suffix('.jsonl')))


def test_word_by_word_keeps_only_the_wrong_word_out(drawn, known):
    ty, im, say = drawn
    (col, here), = check.check(columns(im), ty)
    l = col[0]                                                             # quod eum uterque nos
    words = lambda **k: check.remake_words(l, here, **(k or {'need_second': False}))
    assert words() == [('quod', True, []), ('eum', True, []), ('uterque', True, []), ('nos', True, [])]
    check.reset(l, 'quod cum uterque nos', here)
    got = words()
    # the bar of the e is left over beside quod too, which may keep its scan for it
    assert [ok for _, ok, _ in got][1:] == [False, True, True] and any("'c'" in w for w in got[1][2]), got
    check.reset(l, say[0], here)
    # the second reading, by word: a word it reads otherwise, and words it parts otherwise
    assert [w for _, _, w in words()] == [[]] * 4 and [w for _, _, w in words(second=None)] == [['second reading: none given']] * 4
    assert [ok for _, ok, _ in words(second='quod cum  uterque nos')] == [True, False, True, True]
    assert [ok for _, ok, _ in words(second='quodeum uterque nos')] == [False, False, True, True]


@pytest.mark.parametrize('wrong, n', [('quod eum terque nos', 2), ('quod eum uterqu nos', 2), ('quo eum uterque nos', 0),
                                      ('quod eum uterque os', 3), ('quod eum uterque no', 3)])
def test_a_letter_lost_at_the_edge_of_a_word_holds_it_back(drawn, known, wrong, n):
    """What is left of the word is printed as the text says; the lost letter's ink stands beside it."""
    ty, im, say = drawn
    (col, here), = check.check(columns(im), ty)
    check.reset(col[0], wrong, here)
    got = check.remake_words(col[0], here, need_second=False)
    check.reset(col[0], say[0], here)
    assert not got[n][1], got


def test_a_stop_the_text_leaves_out_holds_its_word_back(drawn, known):
    ty, im, _ = drawn
    (col, here), = check.check(columns(im), ty)
    check.reset(col[2], 'the raven a cat: do', here)
    got = check.remake_words(col[2], here, need_second=False)
    assert not got[1][1] and got[3][1], got


def test_figures_and_capitals_seldom_printed(drawn, known, tmp_path):
    """No 6 was learned: b waits for it, unless the characters are looked into, and then a letter close to
    its picture passes.  A 6 read as b does not."""
    ty, _, _ = drawn
    n = ty.count.copy()
    n[[ty.idx[c] for c in '6']] = 0
    ty = tf.Type(ty.sorts, ty.T, ty.off, ty.r, ty.q, n)
    say = ['quod ab eo tamen dictum', 'the raven, a cat: do', 'quod a6 eo tamen dictum']
    im = synth.page(tmp_path / 'page', say, seed=8)
    retext(im, 2, say[0])
    (col, here), = check.check(columns(im), ty)
    strict = check.remake_words(col[0], here, need_second=False)
    assert not strict[1][1] and any('6' in w and w.endswith('not learned well enough') for w in strict[1][2])
    absent = characters.absent(characters.choose(characters.found([l['text'] for l in col], ty)))
    assert '6' in absent and not set('Iec.,') & set(absent)           # these must always be learned
    got = check.remake_words(col[0], here, need_second=False, absent=absent)[1]
    assert got == ('ab', True, [])
    assert not check.remake_words(col[2], here, need_second=False, absent=absent)[1][1]


def test_json_tells_each_word(drawn, tmp_path, capsys):
    ty, im, say = drawn
    ty.save(tmp_path / 't.npz')
    capsys.readouterr()
    cli.main(['check', str(im), '--type', str(tmp_path / 't.npz'), '--out', str(tmp_path / 'o'), '--json'])
    got = json.loads(capsys.readouterr().out)['by_line']
    assert [[w['text'] for w in r['words']] for r in got] == [s.split() for s in say]
    assert all(w['remake'] is False and 'second reading: none given' in w['why'] for r in got for w in r['words'])


def test_the_next_word_cannot_hide_a_lost_letter(drawn, known, tmp_path):
    """The s of eos is lost, and the s of sunt is set on its ink: no ink is left, but no space either."""
    im = synth.page(tmp_path / 'page', ['quod eos sunt haec', 'the raven, a cat: do'], seed=3)
    (col, here), = check.check(columns(im), drawn[0])
    words = lambda: [ok for _, ok, _ in check.remake_words(col[0], here, need_second=False)]
    assert words() == [True] * 4
    check.reset(col[0], 'quod eo sunt haec', here)
    col[0]['xi'] = col[0]['xi'].copy()
    col[0]['xi'][6] = col[0]['xi'][5] + round(here.r[here.idx['o']] + here.q[here.idx['s']])
    assert not words()[1]


def test_a_capital_i_is_never_told_from_an_l():
    assert check.unsettled(['I'], 'l') and not check.unsettled(['l'], 'I')


def test_a_letter_unlike_its_picture_is_held_back_though_all_were_learned(drawn, known, tmp_path):
    im = synth.page(tmp_path / 'page', ['quod haec sunt'] * 2, seed=4)
    (col, here), = check.check(columns(im), drawn[0])
    l, n = col[0], len('quodhaecs')
    assert check.remake(l, here, need_second=False)[0]
    x, y = int(l['xi'][n]), tf.EDGE + tf.UP
    l['P'] = l['P'].copy()
    l['P'][y - 12:y - 6, x - 12:x] = 0                                     # a gap in the left stem of the u
    l.pop('unlike')
    assert check.unlike(l, here)[n][0] > check.ODD
    ok, why = check.remake(l, here, need_second=False)
    assert not ok and any(w.startswith("picture: 'u' is unlike") for w in why), why
    assert [ok for _, ok, _ in check.remake_words(l, here, need_second=False)] == [True, True, False]
