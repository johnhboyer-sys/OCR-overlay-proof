"""Italic words and raised numerals are told by the ink, and set as sorts of their own, so that
they are not learned as roman letters nor judged against roman ones."""
import numpy as np

from overlay_proof import typefit as tf

BASE = 100                      # the baseline row of the made-up page


def page(words, lean=None, raised=(), step=14):
    """A one-line page: each word a run of upright bars 34 rows tall on the baseline (sheared by
    lean[n] for word n); a numeral in `raised` stands 20 rows up instead.  Returns the gray
    image, the reading, and where each letter stands."""
    lean = lean or [0.] * len(words)
    gray = np.full((160, 40 + 60 * sum(len(w) + 1 for w in words)), 255, np.float32)
    read, gx, x = '', [], 30
    for n, w in enumerate(words):
        for c in w:
            up = 20 if c in raised else 0
            for y in range(BASE - 34 - up, BASE - up):
                s = int(round(lean[n] * (BASE - 17 - up - y)))
                gray[y, x + s:x + s + 4] = 0
            gx.append(x + 2)
            x += step
        read += w + ' '
        gx.append(x + 10)                       # the space has a place too, as the OCR gives one
        x += 20
    return gray, read.strip(), gx[:-1]


def set_line(words, **kw):
    gray, read, gx = page(words, **kw)
    return tf.cut_lines(gray, [{'id': 'a', 'box': (BASE - 40, BASE + 4), 'read': read, 'gx': gx, 'text': read,
                                 'use': True}])[0]


def styles(l):
    """Each word's style mark ('-' for none), the same for every letter of it, or '?' where they differ."""
    out, n = [], 0
    for w in l['text'].split():
        marks = {c[1:] or '-' for c in l['ch'][n:n + len(w)]}
        out.append(marks.pop() if len(marks) == 1 else '?')
        n += len(w)
    return out


def test_a_slanted_word_is_italic_and_upright_ones_are_not():
    l = set_line(['hill', 'mulin', 'nihil', 'unit'], lean=[0, .3, 0, 0])
    assert styles(l) == ['-', tf.ITAL, '-', '-']


def test_a_word_of_diagonal_strokes_is_not_taken_for_italic():
    # w, v, y, x lean in roman type: a roman word of them is judged as roman, as before
    l = set_line(['hill', 'wwvy', 'nihil', 'unit'], lean=[0, .3, 0, 0])
    assert styles(l) == ['-', '-', '-', '-']


def test_a_planted_letter_in_an_italic_word_is_set_in_italic():
    l = set_line(['hill', 'mulin', 'nihil', 'unit'], lean=[0, .3, 0, 0])
    tf.set_text(l, 'hill mulan nihil unit')
    assert styles(l) == ['-', tf.ITAL, '-', '-']
    tf.set_text(l, 'hill mulain nihil unit')            # one letter more
    assert styles(l)[1] == tf.ITAL


def test_a_word_put_for_an_italic_one_is_set_in_italic():
    # a letter put for another, or a word's letters all changed, keep the style of what they replace
    l = set_line(['hill', 'in', 'nihil', 'unit'], lean=[0, .3, 0, 0])
    assert styles(l) == ['-', tf.ITAL, '-', '-']
    tf.set_text(l, 'hill m nihil unit')
    assert styles(l) == ['-', tf.ITAL, '-', '-']
    tf.set_text(l, 'hill ii nihil unit')
    assert styles(l) == ['-', tf.ITAL, '-', '-']


def test_a_wrong_numeral_put_for_a_raised_one_is_raised():
    l = set_line(['hill', '2nihil', '3unit', 'nil'], raised='2')
    tf.set_text(l, 'hill 7nihil 3unit nil')
    assert [c for c in l['ch'] if c[0].isdigit()] == ['7' + tf.RAISED, '3']
    tf.set_text(l, 'hill 2nihil 7unit nil')
    assert [c for c in l['ch'] if c[0].isdigit()] == ['2' + tf.RAISED, '7']


def test_a_neighbours_stem_does_not_hide_a_raised_numeral():
    # the numeral stands 20 rows up; the next letter's stem, 9 columns off, runs down to the baseline
    gray, read, gx = page(['hill', '2l', 'nihil', 'unit'], raised='2', step=9)
    l = tf.cut_lines(gray, [{'id': 'a', 'box': (BASE - 40, BASE + 4), 'read': read, 'gx': gx, 'text': read, 'use': True}])[0]
    assert [c for c in l['ch'] if c[0].isdigit()] == ['2' + tf.RAISED]


def test_a_numeral_standing_over_the_baseline_is_raised():
    l = set_line(['hill', '2nihil', '3unit', 'nil'], raised='2')
    assert [c for c in l['ch'] if c[0].isdigit()] == ['2' + tf.RAISED, '3']


def test_a_raised_sort_is_not_a_style_mark_nor_a_letter():
    assert tf.RAISED not in tf.STYLES and not tf.RAISED.isalpha()


def test_a_book_set_in_slanted_type_has_no_italic_words():
    # Bonitz's Greek leans in every word; a word that leans a little more is no italic among roman
    l = set_line(['hill', 'mulin', 'nihil', 'unit'], lean=[.2, .425, .2, .2])
    assert styles(l) == ['-', '-', '-', '-']


def _strip(first, last, number=None, strewn=()):
    """A line's strip: letters from `first` to `last` (bars), an optional blob (a margin number) at
    columns `number`, and optional bars strewn past the reading (`strewn`)."""
    P = np.zeros((tf.H + 2 * tf.EDGE, 900), np.float32)
    for x in range(first, last, 16):
        P[tf.EDGE + 20:tf.EDGE + 60, x:x + 4] = 1
    if number:
        P[tf.EDGE + 25:tf.EDGE + 60, number[0]:number[1]] = 1
    for x in strewn:
        P[tf.EDGE + 20:tf.EDGE + 60, x:x + 4] = 1
    return {'P': P, 'gx': np.array([first + 2., last - 14.])}


def test_margin_numbers_standing_in_a_column_are_taken_out():
    col = [_strip(200, 700, number=(90, 125)) for _ in range(3)] + [_strip(200, 700) for _ in range(4)]
    tf.margins(col)
    assert all(l['P'][:, 90:125].sum() == 0 for l in col[:3])           # the numbers are gone
    assert all(l['P'][:, 200:700].sum() > 0 for l in col)                # the text is not


def test_a_lone_blob_is_left_in_it_may_be_a_word_the_ocr_left_out():
    col = [_strip(200, 700, number=(90, 125))] + [_strip(200, 700) for _ in range(5)]
    tf.margins(col)
    assert col[0]['P'][:, 90:125].sum() > 0


def test_ink_strewn_past_a_short_reading_is_not_taken_for_numbers():
    # three lines whose reading stops early, with words after it at one place: the OCR cut them short
    col = [_strip(200, 400, strewn=(520, 560, 600, 640)) for _ in range(3)]
    tf.margins(col)
    assert all(l['P'][:, 500:700].sum() > 0 for l in col)


def _type(counts, checking):
    n = len(counts)
    return tf.Type(['a', 'aⁱ', '2', '2↑'][:n], np.zeros((n, 4, 4), np.float32), np.zeros((n, 2)), np.zeros(n), np.zeros(n),
                   np.array(counts), checking=checking)


def test_a_thin_styled_sort_is_checked_as_the_roman_sort_it_came_from():
    ty = _type([80, 5, 60, 3], checking=True)
    assert ty.idx['aⁱ'] == ty.idx['a'] and ty.idx['2↑'] == ty.idx['2']


def test_a_styled_sort_seen_often_enough_is_its_own():
    ty = _type([80, 25, 60, 30], checking=True)
    assert ty.idx['aⁱ'] != ty.idx['a'] and ty.idx['2↑'] != ty.idx['2']


def test_learning_keeps_a_thin_styled_sort_apart():
    ty = _type([80, 5, 60, 3], checking=False)
    assert ty.idx['aⁱ'] != ty.idx['a']


def test_a_styled_letter_the_type_lacks_is_set_as_its_roman_sort_when_checking():
    ty = tf.Type(['a', 'b'], np.zeros((2, 4, 4), np.float32), np.zeros((2, 2)), np.zeros(2), np.zeros(2),
                 np.array([80, 80]), checking=True)
    assert ty.idx.get('aⁱ') == ty.idx['a']
    assert ty.idx.get('cⁱ') is None
    assert tf.Type(ty.sorts, ty.T, ty.off, ty.r, ty.q, ty.count).idx.get('aⁱ') is None   # learning: no fallback


def test_one_line_does_not_make_a_column_of_margin_numbers():
    col = [_strip(200, 700) for _ in range(3)]
    for l, x in ((col[0], 80), (col[0], 100), (col[1], 90)):        # three blobs near one place, on two lines
        l['P'][:, x:x + 10] = 1
    tf.margins(col)
    assert all(l['P'][:, x:x + 10].sum() > 0 for l, x in ((col[0], 80), (col[0], 100), (col[1], 90)))


ROMAN = ['hill', 'nihil', 'unit', 'hill']           # upright words, so the column's usual slant stays upright


def test_a_word_leaning_less_beside_an_italic_word_is_italic_too():
    # a heading (Wallace p. 35, "Active and Passive Truth"): its words lean, but not all of them
    # measure as italic alone; leaning half as much and next to an italic word is enough
    l = set_line(['mulin', 'nihil'] + ROMAN, lean=[.3, .15] + [0] * 4)
    assert styles(l) == [tf.ITAL, tf.ITAL] + ['-'] * 4


def test_a_word_leaning_less_with_no_italic_beside_it_is_roman():
    l = set_line(['mulin', 'nihil'] + ROMAN, lean=[0, .15] + [0] * 4)
    assert styles(l) == ['-'] * 6


def test_a_word_of_diagonal_strokes_joins_italic_only_between_italic_words():
    # a roman "we" beside an italic word stays roman; "New" in "Two New Sciences" is italic
    l = set_line(['mulin', 'wwvy'] + ROMAN, lean=[.3, .3] + [0] * 4)
    assert styles(l) == [tf.ITAL, '-'] + ['-'] * 4
    l = set_line(['mulin', 'wwvy', 'mulin'] + ROMAN, lean=[.3, .3, .3] + [0] * 4)
    assert styles(l) == [tf.ITAL] * 3 + ['-'] * 4



def test_a_headword_set_out_past_the_column_edge_is_shown_and_judged():
    """A dictionary sets each headword out into the margin (Bonitz's δυάς): the column's usual
    edge must not cut it off the line's picture, nor keep it from being checked."""
    P = np.zeros((10, 900))
    l = {'P': P, 'xi': np.array([60, 200, 600]), 'gx': np.array([60., 90., 200., 600.]), 'edge': (150, 700)}
    lo, hi = tf.span(l, (0, 900))
    assert lo <= 60 - tf.HALF and hi == 700
    # a text with letters past the ink: those placed at the strip's end do not open it
    assert tf.span({**l, 'xi': np.array([60, 200, 600, 869])}, (0, 900)) == (lo, hi)
    assert tf.span({**l, 'gx': np.array([200., 600.])}, (0, 900)) == (150, 700)
    assert tf.span({'P': P, 'xi': np.array([100, 300]), 'gx': np.array([100., 300.])}, (0, 900)) == (0, 900)
    # the check looks for a missing letter there too: ink left over at x=75, in the headword
    l.update(ch=['δ', 'ς', 'α'], k=np.array([0, 1, 2]))
    s = {'margin': np.zeros(3), 'free': np.zeros(3), 'alien': np.zeros(3), 'held': np.ones(3),
         'other': ['', '', ''], 'loose': [(20., 'υ', 75)], 'dot': np.full(3, np.nan), 'tight': []}
    assert [f['kind'] for f in tf.flags(l, s, count=np.array([50, 50, 50]))] == ['missing']
    assert tf.flags({**l, 'gx': np.array([200., 600.])}, s, count=np.array([50, 50, 50])) == []
