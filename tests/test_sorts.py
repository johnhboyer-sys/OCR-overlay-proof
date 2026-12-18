"""How a text is cut into sorts, the pieces of type it was set in.

The marks that end a styled sort's name must not be letters a book prints.  Bonitz prints
Bekker's column letters raised: 1080ᵃ26, ᵇ3.  When BOLD was 'ᵇ', `score` took the raised b for
a bold sort, so no roman sort could challenge it: a ᵇ read for ᵃ went unflagged.
"""
from overlay_proof import typefit as tf


def test_raised_column_letters_are_not_style_marks():
    for c in 'ᵃᵇ':
        assert c not in tf.STYLES


def test_style_marks_differ():
    assert len(set(tf.STYLES)) == len(tf.STYLES) == 3


def test_mark_unicode_cannot_compose_stays_with_its_letter():
    # Bonitz's ȣ (the ου ligature) takes accents no precomposed character has: one sort each
    ch, gap = tf.split('τȣ͂ ϗ̀ ἄλλȣ̓́')
    assert ch == ['τ', 'ȣ͂', 'ϗ̀', 'ἄ', 'λ', 'λ', 'ȣ̓́']
    assert gap == [False, False, True, True, False, False, False]


def test_a_mark_goes_with_its_letter_not_with_a_ligature():
    assert tf.split('fi̍')[0] == ['f', 'i̍']
    assert tf.split('fi fī')[0] == ['fi', 'f', 'ī']


def test_every_kind_of_mark_goes_with_its_letter():
    assert tf.split('a⃝')[0] == ['a⃝']            # an enclosing mark has combining class 0


def test_measure_numbers_sorts_as_split_does():
    from overlay_proof import check
    assert check.sorts_in('ȣ͂ 1 x', (3, 4)) == [1]
    assert check.sorts_in('fi̍ x', (1, 3)) == [1]


def test_a_dropped_letter_takes_its_marks_with_it():
    import random
    from overlay_proof import check
    for seed in range(20):
        new, i, what, span = check.plant('aȣ͂b', 'drop', random.Random(seed))
        assert new in ('ȣ͂b', 'ab', 'aȣ͂'), new


def test_a_letter_with_a_mark_takes_its_style():
    l = {'read': 'Ȣ͂A', 'gx': [0., 1., 2.], 'it': (0,)}
    tf.set_text(l, 'Ȣ͂A')
    assert l['ch'] == ['Ȣ͂' + tf.ITAL, 'A' + tf.ITAL]


def test_an_i_with_a_mark_below_keeps_its_dot():
    assert tf.dotted('i') and tf.dotted('i' + tf.ITAL) and tf.dotted('i̱') and tf.dotted('i̧')
    assert not tf.dotted('n') and not tf.dotted('í')
