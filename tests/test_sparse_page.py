"""Not every book is set close in columns: verse, headings and double-spaced pages stand far
apart, and an OCR may give each line a block of its own.  The type learned from close-set pages
must still fit such a page, at the same size."""
import json
import random

from overlay_proof import cli, pages, synth


def test_sparse_page_is_set_at_the_right_size(tmp_path, capsys):
    rng = random.Random(5)
    dense = [synth.page(tmp_path / f'dense-{n}', synth.text_lines(24, rng), seed=n) for n in (1, 2)]
    sparse = synth.page(tmp_path / 'sparse', synth.text_lines(14, rng, width=30), pitch=95, seed=9,
                        own_blocks=True)
    L = pages.read_lines(sparse.with_suffix('.jsonl'))
    assert len({l['block'] for l in L}) == len(L)            # every line a block of its own

    capsys.readouterr()
    cli.main(['learn', *map(str, dense), '--type', str(tmp_path / 't.npz'), '--json'])
    learned = json.loads(capsys.readouterr().out)
    assert learned['skipped'] == []
    cli.main(['measure', str(sparse), '--type', str(tmp_path / 't.npz'), '--json'])
    m = json.loads(capsys.readouterr().out)
    assert m['skipped'] == [] and m['lines'] == 14            # no line left out for standing alone
    for k in ('letter', 'drop', 'add'):
        assert m['planted'].get(k, 0) >= 10, k
        assert m['caught'].get(k, 0) >= .9 * m['planted'][k], (k, m['caught'], m['planted'])
    assert len(m['false']) <= 6, m['false']


def test_a_page_with_no_lines_gives_no_columns(tmp_path):
    """The OCR may find no line on a page (a plate, a blank): the other pages go on."""
    from PIL import Image
    blank = tmp_path / 'blank.png'
    Image.new('L', (400, 600), 255).save(blank)
    skipped = []
    assert pages.columns(blank, [], skipped=skipped) == []
    assert skipped == []
