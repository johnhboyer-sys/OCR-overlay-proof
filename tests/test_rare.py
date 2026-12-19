"""A letter seen a few times only is learned from what the known letters leave of the ink, and
that holds its neighbours too when they are rare: the made-up book's one 7, beside a rare 3, was
learned as 37 and set a ghost 3 on every 7.  It keeps only its own ink, up to halfway to the
letters beside it in its word."""
import numpy as np

from overlay_proof import typefit as tf


def test_a_rare_letter_keeps_ink_only_up_to_halfway_to_its_neighbours():
    l = {'xi': np.array([100, 116, 140]), 'gap': np.array([False, False, True])}
    w = 61
    at = np.arange(w) - w // 2
    m = tf._halfway(l, 1, w)                       # 3 to its left (8 off), a new word to its right
    assert (m[at + 116 < 108 - 3] == 0).all() and (m[at + 116 >= 108 - 3] == 1).all()
    m = tf._halfway(l, 0, w)                       # first letter: nothing on its left to cut
    assert (m[at + 100 > 108 + 3] == 0).all() and (m[at + 100 <= 108 + 3] == 1).all()
    m = tf._halfway(l, 2, w)                       # a word to itself: all of it
    assert (m == 1).all()
