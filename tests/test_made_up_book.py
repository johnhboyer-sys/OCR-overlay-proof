"""The whole method on a made-up book: learn the type from two pages, then plant errors on a third.

The failing case comes first: a check that examines nothing must not pass (`measure` must have
planted something of every kind it reports)."""
import pytest

from overlay_proof import check, pages, synth


@pytest.fixture(scope='module')
def book(tmp_path_factory):
    d = tmp_path_factory.mktemp('book')
    ims = synth.book(d, pages=3, lines=24)
    cols = [pages.columns(im, pages.read_lines(im.with_suffix('.jsonl')), name=im.stem) for im in ims]
    return ims, check.learn(cols[0] + cols[1]), cols[2]


def test_scale_is_found(book):
    ims, _, _ = book
    assert abs(pages.pitch(pages.read_lines(ims[0].with_suffix('.jsonl'))) - 40) < 1


def test_type_has_the_common_letters(book):
    _, ty, _ = book
    for c in 'aeimnorstu,.':
        assert c in ty.idx and ty.count[ty.idx[c]] >= 5, c


def test_planted_errors_are_caught(book):
    _, ty, test = book
    m = check.measure(test, ty, kinds=('letter', 'stop', 'drop', 'add'))
    for k in ('letter', 'stop', 'drop', 'add'):
        assert m['planted'].get(k, 0) >= 10, f'too few {k} planted to say anything'
        assert m['caught'].get(k, 0) >= .9 * m['planted'][k], check.report(m)
    assert len(m['false']) <= 6, check.report(m)


def test_a_wrong_text_is_flagged_where_it_is_wrong(book):
    _, ty, test = book
    l = test[0][3]
    right = l['text']
    i = right.index('e')
    wrong = right[:i] + 'c' + right[i + 1:]
    (col, here), = check.check(test, ty)
    check.reset(l, right, here)
    before = check.flags(l, here)
    check.reset(l, wrong, here)
    after = check.fresh(check.flags(l, here), before)
    at = l['xi'][check.changed(right, wrong)[0]]
    assert any(abs(f['x'] - at) <= check.NEAR for f in after), after
    check.reset(l, right, here)
