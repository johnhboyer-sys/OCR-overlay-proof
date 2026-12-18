from pathlib import Path

from overlay_proof import marks, pages, synth


def test_apply_longest_first_and_spaces():
    t = {',,': '„', '"': '”', '«': '« ', '¬': '-'}
    assert marks.apply('catum,, animal" disiunc¬', t) == 'catum„ animal” disiunc-'
    assert marks.apply('ut «Omnes', t) == 'ut « Omnes'
    assert marks.apply('ut « Omnes', t) == 'ut « Omnes'          # no doubled space
    assert marks.apply('a, b', t) == 'a, b'                      # a lone comma is not ,,
    assert marks.apply('a, b', {}) == 'a, b'


def test_rewrite_leaves_checked_text_alone():
    L = [{'read': 'a,, b', 'text': 'a,, b'}, {'read': 'a,, b', 'text': 'a „b'}]
    assert marks.rewrite(L, {',,': '„'}) == 1
    assert L[0]['text'] == 'a„ b' and L[1]['text'] == 'a „b'


def test_table_round_trip(tmp_path: Path):
    ims = synth.book(tmp_path, pages=1, lines=6)
    L = pages.read_lines(ims[0].with_suffix('.jsonl'))
    seen = marks.survey([(ims[0], L)])
    assert seen, 'the made-up book has stops and commas'
    page, tsv, listed = marks.write(seen, tmp_path / 'marks')
    assert page.exists() and '<img' in page.read_text()
    assert [m['ocr writes'] for m in listed] == list(seen)
    assert all(Path(m['image']).exists() for m in listed)
    assert all(k == w for k, w in marks.load(tsv).items())       # untouched table changes nothing
    first = next(iter(seen))
    rows = tsv.read_text(encoding='utf-8').splitlines()
    rows[1] = rows[1].rsplit('\t', 1)[0] + '\tX'
    tsv.write_text('\n'.join(rows) + '\n', encoding='utf-8')
    assert marks.load(tsv)[first] == 'X'


def test_table_saved_by_a_windows_editor(tmp_path):
    t = tmp_path / 'm.tsv'
    t.write_bytes('\ufeffocr writes\ttimes\twrite as\r\n,,\t3\t„\r\n«\t2\t« \r\n'.encode('utf-8'))
    assert marks.load(t) == {',,': '„', '«': '« '}
