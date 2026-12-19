import json

from overlay_proof import cli, synth


def test_json_output(tmp_path, capsys):
    ims = synth.book(tmp_path / 'b', pages=2, lines=12)
    capsys.readouterr()
    cli.main(['marks', str(ims[0]), '--out', str(tmp_path / 'marks'), '--json'])
    got = json.loads(capsys.readouterr().out)
    assert got['marks'] and got['table'].endswith('marks.tsv')
    cli.main(['learn', str(ims[0]), '--type', str(tmp_path / 't.npz'), '--json'])
    got = json.loads(capsys.readouterr().out)
    assert got['sorts'] > 10 and got['letters'] > 100 and isinstance(got['rare'], list)
    cli.main(['check', str(ims[1]), '--type', str(tmp_path / 't.npz'), '--out', str(tmp_path / 'o'), '--json'])
    got = json.loads(capsys.readouterr().out)
    assert got['lines'] == 12 and 'flags' in got


def test_export_lines(tmp_path, capsys):
    from overlay_proof import pages, rulings
    ims = synth.book(tmp_path / 'b', pages=1, lines=6)
    L = pages.read_lines(ims[0].with_suffix('.jsonl'))
    R = tmp_path / 'rulings.jsonl'
    rulings.add(R, ims[0].stem, L[1]['id'], 'a ruled line', L[1]['read'])
    rulings.add(R, 'nowhere', 'x', 'lost', '')
    capsys.readouterr()
    cli.main(['export', str(ims[0]), '--rulings', str(R), '--out', str(tmp_path / 'gt'), '--json'])
    got = json.loads(capsys.readouterr().out)
    assert got['lines'] == 6 and got['unmatched_rulings'] == 1     # every line of a page read through
    assert (tmp_path / 'gt' / f"{ims[0].stem}-{L[1]['id']}.gt.txt").read_text() == 'a ruled line'
    assert (tmp_path / 'gt' / f"{ims[0].stem}-{L[2]['id']}.gt.txt").read_text() == L[2]['text']


def test_text(tmp_path, capsys):
    from overlay_proof import pages, rulings
    ims = synth.book(tmp_path / 'b', pages=2, lines=5)
    L = pages.read_lines(ims[0].with_suffix('.jsonl'))
    R = tmp_path / 'corrections.jsonl'
    rulings.add(R, ims[0].stem, L[1]['id'], 'a fixed line', L[1]['read'])
    rulings.add(R, ims[0].stem, L[2]['id'], L[2]['text'], L[2]['read'])         # read through, left as it was
    capsys.readouterr()
    cli.main(['text', *map(str, ims), '--rulings', str(R), '--out', str(tmp_path / 't'), '--json'])
    got = json.loads(capsys.readouterr().out)
    assert got['pages'] == 2 and got['corrected_lines'] == 1
    out = (tmp_path / 't' / f'{ims[0].stem}.txt').read_text(encoding='utf-8').splitlines()
    assert out == [L[0]['text'], 'a fixed line', *(l['text'] for l in L[2:])]
    cli.main(['text', str(ims[0]), '--out', str(tmp_path / 'ocr')])           # no corrections: the OCR's reading
    assert (tmp_path / 'ocr' / f'{ims[0].stem}.txt').read_text(encoding='utf-8').splitlines() == [l['text'] for l in L]
