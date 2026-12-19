"""A letter seen a few times only is learned from what the known letters leave of the ink, and
that holds its neighbours too when they are rare: the made-up book's one 7, beside a rare 3, was
learned as 37 and set a ghost 3 on every 7.  It keeps only its own ink, up to halfway to a rare
letter beside it in its word, and the cut moves with the letter as its copies are lined up."""
import numpy as np

from overlay_proof import typefit as tf


def test_a_rare_letter_is_cut_halfway_to_a_rare_neighbour_only():
    l = {'xi': np.array([100, 116, 140]), 'gap': np.array([False, False, True]), 'k': np.array([-1, -1, 5])}
    assert tf._bounds(l, 1, old=3) == (-8, None)       # rare 3 on its left; a new word on its right
    assert tf._bounds(l, 0, old=3) == (None, 8)
    assert tf._bounds(l, 2, old=3) == (None, None)
    l['k'][0] = 1                                      # a known letter: its ink is already taken away
    assert tf._bounds(l, 1, old=3) == (None, None)


def test_the_cut_moves_with_the_letter():
    o = np.arange(tf.W) - tf.HALF                      # columns, from the letter's first place
    m = tf._keep((-8, None), 0, 3)
    assert (m[o < -11] == 0).all() and (m[o >= -11] == 1).all()
    m = tf._keep((-8, None), 4, 3)                     # slid 4 right: the halfway point moves 2
    assert (m[4 + o < -9] == 0).all() and (m[4 + o >= -9] == 1).all()
    assert (tf._keep((None, None), 7, 3) == 1).all()
