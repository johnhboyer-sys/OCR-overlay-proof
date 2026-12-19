"""The page's scale comes from its line pitch and letter height.  Black-and-white scans and
pages with notes in smaller type must still give the right size."""
import random

import numpy as np
from PIL import Image

from overlay_proof import pages


def test_letter_height_spans_serifs_in_a_black_and_white_scan(tmp_path):
    """In a 1-bit scan the serif rows (x-height and baseline) can be more than twice as dark as
    the stems between them; the band is the whole x-height, not one serif row."""
    a = np.full((60, 400), 255, np.uint8)
    a[20:22, :280] = 0                                       # serifs at the x-height
    a[32:34, :280] = 0                                       # serifs on the baseline
    for x in range(0, 400, 10):
        a[22:32, x:x + 3] = 0                                # stems: 30% of the row
    img = tmp_path / 'line.png'
    Image.fromarray(a).save(img)
    h = pages.letter_height(img, [{'box': [0, 12, 400, 44]}])
    assert 13 <= h <= 15


def _lines(pitches, rng):
    y, out = 100., []
    for n, p in enumerate(pitches):
        y += p + rng.uniform(-3, 3)
        out.append({'id': str(n), 'block': 'b', 'box': [100, y - 15, 900, y + 15]})
    return out


def test_text_over_notes_in_smaller_type_are_parted():
    L = _lines([50] * 10 + [70] + [40] * 7, random.Random(1))     # notes start after a wider gap
    parts = pages.sizes(L)
    assert [[l['id'] for l in p] for p in parts] == [[str(n) for n in range(10)], [str(n) for n in range(10, 18)]]


def test_a_page_in_one_size_stays_whole():
    for seed in range(20):
        L = _lines([50] * 24, random.Random(seed))
        assert len(pages.sizes(L)) == 1


def test_letter_height_is_the_lines_own_not_its_neighbours(tmp_path):
    """The rows read around a line take in the foot of the line above, which may be darker than
    the line itself: the band is found inside the line's own box."""
    a = np.full((80, 400), 255, np.uint8)
    a[8:12, :360] = 0                                        # the foot of the line above, dark
    a[30:44, :] = 255
    for x in range(0, 400, 6):
        a[30:44, x:x + 3] = 0                                # this line: 14 rows, half dark
    img = tmp_path / 'line.png'
    Image.fromarray(a).save(img)
    h = pages.letter_height(img, [{'box': [0, 18, 400, 50]}])
    assert 13 <= h <= 15


def _page(tmp_path, runs):
    """A page of lines drawn as bands half dark, `runs` of (lines, pitch, letter height)."""
    a = np.full((2000, 600), 255, np.uint8)
    y, L = 60, []
    for n, (count, p, x) in enumerate(runs):
        y += 30 * (n > 0)                                    # a wider gap where the run changes
        for _ in range(count):
            for c in range(0, 600, 6):
                a[y - x:y, c:c + 3] = 0
            L.append({'id': str(len(L)), 'block': 'b', 'box': [0, y - x - 6, 600, y + 6]})
            y += p
    img = tmp_path / 'page.png'
    Image.fromarray(a).save(img)
    return img, L


def test_a_part_is_sized_by_its_letters_not_its_leading(tmp_path):
    """Lines set wider apart in the same type keep the text's scale; notes in smaller type are
    enlarged by as much as their letters are smaller."""
    img, L = _page(tmp_path, [(12, 50, 20), (6, 70, 20)])
    s = pages.part_scales(img, pages.sizes(L))
    assert len(s) == 2 and abs(s[1] / s[0] - 1) < .05
    img, L = _page(tmp_path, [(12, 50, 20), (8, 40, 16)])
    s = pages.part_scales(img, pages.sizes(L))
    assert len(s) == 2 and abs(s[1] / s[0] - 20 / 16) < .05


def test_notes_in_a_block_of_their_own_are_sized_by_their_letters(tmp_path):
    """Kraken may give the notes a block of their own (Wallace p. 25): in one size, they are not
    parted from the text, so they must be sized against it by their letters.  A short block (a
    heading, a page number) and a block in the text's size keep the page's scale."""
    img, L = _page(tmp_path, [(12, 50, 20), (6, 40, 16)])
    for l in L[12:]:
        l['block'] = 'n'
    text, notes = L[:12], L[12:]
    out = pages.own_size(img, [('b', text, 1.), ('n', notes, 1.)], [True, True])
    assert out[0][2] == 1. and abs(out[1][2] - 20 / 16) < .05
    out = pages.own_size(img, [('b', text, 1.), ('n', notes[:3], 1.)], [True, True])
    assert out[1][2] == 1.
    out = pages.own_size(img, [('b', text[:6], 1.), ('c', text[6:], 1.)], [True, True])
    assert out[1][2] == 1.
    out = pages.own_size(img, [('b', text, 1.), ('n', notes, .9)], [True, False])
    assert out[1][2] == .9
    img, L = _page(tmp_path, [(12, 50, 16), (6, 60, 20)])      # notes the largest part, or a heading in larger type
    out = pages.own_size(img, [('n', L[:12], 1.), ('b', L[12:], 1.)], [True, True])
    assert out[1][2] == 1.


def test_letter_height_does_not_run_into_the_next_line(tmp_path):
    """Below the box, a faint row then the next line's ink: the band stops at the box, as it did
    before, and does not cross into the neighbour (a finding of the review)."""
    a = np.full((50, 400), 255, np.uint8)
    a[20:30] = 155                                           # this line, ten rows
    a[30] = 225                                              # a faint row under it
    a[31:38] = 175                                           # the next line's top
    img = tmp_path / 'line.png'
    Image.fromarray(a).save(img)
    h = pages.letter_height(img, [{'box': [0, 20, 400, 30]}])
    assert 9 <= h <= 11


def test_letter_height_of_a_box_starting_above_the_scan(tmp_path):
    a = np.full((40, 400), 255, np.uint8)
    for x in range(0, 400, 6):
        a[2:11, x:x + 3] = 0
    img = tmp_path / 'line.png'
    Image.fromarray(a).save(img)
    h = pages.letter_height(img, [{'box': [0, -1, 400, 12]}])
    assert 8 <= h <= 10


def test_columns_sets_text_and_notes_each_at_its_size(tmp_path, monkeypatch):
    """Through `columns`: the text at its line pitch, the notes enlarged by their letters."""
    from overlay_proof import typefit as tf
    img, L = _page(tmp_path, [(12, 50, 20), (8, 40, 16)])
    for l in L:
        l.update(read='abc', text='abc', use=True, x=[[10 * c, 10 * c + 8] for c in range(3)])
    seen = {}
    monkeypatch.setattr(tf, 'cut_lines', lambda gray, rows, name: seen.setdefault(name, rows) and [])
    pages.columns(img, L)
    assert sorted(seen) == ['b~0', 'b~1']
    scale = {n: [(r['box'][1] - r['box'][0]) / h for r in rows] for n, h in (('b~0', 32), ('b~1', 28)) for rows in [seen[n]]}
    assert abs(np.median(scale['b~0']) - tf.PITCH / 50) < .03
    assert abs(np.median(scale['b~1']) / np.median(scale['b~0']) - 20 / 16) < .05


def test_ink_of_a_line_beside_this_one_is_not_this_ones(tmp_path):
    """A page number and its running head are two lines on one baseline, in one block: the
    head's letters must not show in the number's strip as ink the number does not account for."""
    from overlay_proof import typefit as tf
    a = np.full((260, 900), 255, np.uint8)
    for x0 in (60, 560):                                  # two words of upright bars on one baseline
        for x in range(x0, x0 + 90, 15):
            a[100:134, x:x + 4] = 0
    for y in (20, 180):                                   # a line over and one under, to give a pitch
        for x in range(60, 150, 15):
            a[y:y + 34, x:x + 4] = 0
    img = tmp_path / 'p.png'
    Image.fromarray(a).save(img)
    mk = lambda i, x0, x1, y0: {'id': i, 'block': 'b', 'box': [x0, y0, x1, y0 + 34], 'read': 'hhhhhh', 'text': 'hhhhhh', 'use': True,
                                'x': [[x0 + 15 * c, x0 + 15 * c + 8] for c in range(6)]}
    col = pages.columns(img, [mk('top', 60, 150, 20), mk('left', 60, 150, 100), mk('right', 560, 650, 100), mk('low', 60, 150, 180)], scale=1.0)[0]
    left = next(l for l in col if l['id'] == 'left')
    right_of_left = left['P'][:, tf.PAD + 480:tf.PAD + 720]        # where the other line stands
    assert right_of_left.sum() == 0
    assert left['P'][:, tf.PAD + 50:tf.PAD + 150].sum() > 0        # its own ink is there


def test_a_line_touching_this_one_is_not_beside_it():
    mk = lambda a, b: {'box': (a, 100, b, 140)}
    l, near, far = mk(100, 150), mk(150, 190), mk(200, 240)
    assert pages.beside(l, [l, near, far]) == [far]
    assert pages.beside(far, [l, near, far]) == [l, near]     # clear of it on the left
    assert pages.beside(near, [l, near, far]) == [far]        # `l` touches it on the left


def test_a_neighbour_at_a_small_scale_is_clear_by_more_than_the_mask():
    mk = lambda a, b: {'box': (a, 100, b, 140)}
    l, near = mk(100, 150), mk(160, 190)
    assert pages.beside(l, [l, near], scale=1.) == [near]
    assert pages.beside(l, [l, near], scale=.25) == []      # 10 scan px is 2.5 enlarged ones: the mask would reach l


def test_ink_of_a_line_in_another_block_beside_this_one_is_not_this_ones(tmp_path):
    """The OCR may put the running head in a block of its own (Wallace p. 35): it is still beside
    the page number, and its letters must not show in the number's strip."""
    from overlay_proof import typefit as tf
    a = np.full((260, 900), 255, np.uint8)
    for x0 in (60, 560):
        for x in range(x0, x0 + 90, 15):
            a[100:134, x:x + 4] = 0
    for y in (20, 180):                                   # page-wide lines over and under: the block's crop takes in the head
        for x in range(60, 800, 15):
            a[y:y + 34, x:x + 4] = 0
    img = tmp_path / 'p.png'
    Image.fromarray(a).save(img)
    mk = lambda i, b, x0, x1, y0: {'id': i, 'block': b, 'box': [x0, y0, x1, y0 + 34], 'read': 'hhhhhh', 'text': 'hhhhhh',
                                   'use': True, 'x': [[x0 + 15 * c, x0 + 15 * c + 8] for c in range(6)]}
    L = [mk('top', 'b', 60, 800, 20), mk('left', 'b', 60, 150, 100), mk('right', 'h', 560, 650, 100), mk('low', 'b', 60, 800, 180)]
    left = next(l for col in pages.columns(img, L, scale=1.0) for l in col if l['id'] == 'left')
    assert left['P'][:, tf.PAD + 480:tf.PAD + 720].sum() == 0
    stems = (left['P'][:, :tf.PAD + 400] > .5).any(0).astype(int)
    assert (np.diff(stems) == 1).sum() == 6                      # all six of its own letters are there
