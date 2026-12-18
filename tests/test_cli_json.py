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
