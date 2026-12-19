"""`align`: match a plain-text transcription to the OCR's lines and write rulings."""
import json
import random

from PIL import Image

from overlay_proof import cli, pages, rulings, synth


def _page(folder, lines, name='p1', seed=1):
    """A made-up one-column scan whose OCR lines read exactly `lines`."""
    return synth.page(folder / name, lines, seed=seed)


def _run(capsys, *argv):
    capsys.readouterr()
    cli.main(['align', *map(str, argv), '--json'])
    return json.loads(capsys.readouterr().out)


def _rows(path):
    return [json.loads(l) for l in open(path, encoding='utf-8') if l.strip()]


def test_in_order_one_column(tmp_path, capsys):
    ocr = synth.text_lines(10, random.Random(3))
    scan = _page(tmp_path, ocr)
    said = list(ocr)
    said[4] += ' æ'                                           # a reader's own reading differs a little
    scan.with_suffix('.txt').write_text('\n'.join(said) + '\n', encoding='utf-8')
    got = _run(capsys, scan, '--text', scan.with_suffix('.txt'), '--out', tmp_path / 'r.jsonl')
    rows = _rows(tmp_path / 'r.jsonl')
    ids = [l['id'] for l in pages.read_lines(scan.with_suffix('.jsonl'))]
    assert [(r['page'], r['id']) for r in rows] == [('p1', i) for i in ids]
    assert [r['text'] for r in rows] == said                 # the transcription's own text, line for line
    p = got['scans']['p1']
    assert p['matched'] == {'all': 10} and not p['dropped'] and not p['unmatched'] and not p['low']


def test_running_head_dropped(tmp_path, capsys):
    body = synth.text_lines(8, random.Random(4))
    scan = _page(tmp_path, ['QUOD AUTEM EST 218'] + body)
    (tmp_path / 'p1.txt').write_text('\n'.join(body), encoding='utf-8')     # beside the scan: no --text
    got = _run(capsys, scan, '--out', tmp_path / 'r.jsonl')
    rows = _rows(tmp_path / 'r.jsonl')
    assert len(rows) == 9
    assert rows[0]['id'] == 'l000' and rows[0]['text'] == ''                 # the head: empty text
    assert [r['text'] for r in rows[1:]] == body
    assert got['scans']['p1']['dropped'] == [{'id': 'l000', 'column': 'all', 'text': 'QUOD AUTEM EST 218'}]
    assert got['scans']['p1']['matched'] == {'all': 8}
    ruled = rulings.load(tmp_path / 'r.jsonl')                               # check takes it as it is
    L = rulings.apply(pages.read_lines(scan.with_suffix('.jsonl')), 'p1', ruled, only_ruled=False)
    assert L[0]['text'] == '' and L[1]['text'] == body[0]


def _two_columns(folder, left, right):
    """Two made-up columns side by side on one scan, one block of lines, ids a000.. and b000.."""
    a = synth.page(folder / 'ca', left, seed=1)
    b = synth.page(folder / 'cb', right, seed=2)
    A, B = Image.open(a), Image.open(b)
    gap = 160
    im = Image.new('L', (A.width + gap + B.width, max(A.height, B.height)), 235)
    im.paste(A, (0, 0))
    im.paste(B, (A.width + gap, 0))
    scan = folder / 'p2.png'
    im.save(scan)
    rows = [{**r, 'id': 'a' + r['id'][1:]} for r in pages.read_lines(a.with_suffix('.jsonl'))]
    for r in pages.read_lines(b.with_suffix('.jsonl')):
        d = A.width + gap
        rows.append({**r, 'id': 'b' + r['id'][1:], 'box': [r['box'][0] + d, r['box'][1], r['box'][2] + d, r['box'][3]],
                     'x': [[p + d, q + d] for p, q in r['x']]})
    with open(scan.with_suffix('.jsonl'), 'w', encoding='utf-8') as fh:
        for r in rows:
            fh.write(json.dumps(r) + '\n')
    return scan


def test_two_columns(tmp_path, capsys):
    rng = random.Random(5)
    left, right = synth.text_lines(8, rng), synth.text_lines(8, rng)
    scan = _two_columns(tmp_path, left, right)
    (tmp_path / 'p2.txt').write_text('\n'.join(left + right), encoding='utf-8')   # left column, then right
    got = _run(capsys, scan, '--columns', 2, '--out', tmp_path / 'r.jsonl')
    rows = _rows(tmp_path / 'r.jsonl')
    assert [r['id'] for r in rows] == [f'a{i:03d}L' for i in range(8)] + [f'b{i:03d}R' for i in range(8)]
    assert [r['text'] for r in rows] == left + right
    assert got['scans']['p2']['matched'] == {'L': 8, 'R': 8}


def test_extra_transcription_line_unmatched(tmp_path, capsys):
    ocr = synth.text_lines(7, random.Random(6))
    scan = _page(tmp_path, ocr)
    extra = 'a line the scan does not have, at all'
    said = ocr[:3] + [extra] + ocr[3:]
    scan.with_suffix('.txt').write_text('\n'.join(said), encoding='utf-8')
    got = _run(capsys, scan, '--out', tmp_path / 'r.jsonl')
    rows = _rows(tmp_path / 'r.jsonl')
    assert [r['text'] for r in rows] == ocr                    # every OCR line keeps its own reading's match
    assert got['scans']['p1']['unmatched'] == [{'line': 4, 'text': extra}]
    assert not got['scans']['p1']['dropped']


def test_low_similarity_reported(tmp_path, capsys):
    ocr = synth.text_lines(6, random.Random(7))
    scan = _page(tmp_path, ocr)
    said = list(ocr)
    said[2] = 'zzzz xxxx qqqq jjjj'                             # nothing like the line it stands against
    scan.with_suffix('.txt').write_text('\n'.join(said), encoding='utf-8')
    got = _run(capsys, scan, '--out', tmp_path / 'r.jsonl')
    low = got['scans']['p1']['low']
    assert [(m['id'], m['line']) for m in low] == [('l002', 3)]
    assert low[0]['sim'] < .5 and low[0]['ocr'] == ocr[2] and low[0]['text'] == said[2]
    assert _rows(tmp_path / 'r.jsonl')[2]['text'] == said[2]   # still written: a person decides


def test_text_folder_and_nfc(tmp_path, capsys):
    ocr = synth.text_lines(4, random.Random(8))
    scan = _page(tmp_path, ocr)
    t = tmp_path / 'texts'
    t.mkdir()
    (t / 'p1.txt').write_text('\n'.join(ocr[:3] + ['é' + ocr[3]]), encoding='utf-8')
    _run(capsys, scan, '--text', t, '--out', tmp_path / 'r.jsonl')
    assert _rows(tmp_path / 'r.jsonl')[3]['text'] == 'é' + ocr[3]    # NFC, nothing else changed


def test_head_across_both_columns_is_read_first(tmp_path, capsys):
    rng = random.Random(9)
    left, right = synth.text_lines(8, rng), synth.text_lines(8, rng)
    scan = _two_columns(tmp_path, left, right)
    head = 'QUOD AUTEM EST'
    rows = pages.read_lines(scan.with_suffix('.jsonl'))
    w = Image.open(scan).width
    rows.append({'id': 'head', 'block': 'bh', 'box': [30, 4, w - 30, 24], 'read': head,
                 'x': [[30 + i * 10, 40 + i * 10] for i in range(len(head))], 'text': head, 'use': True})
    with open(scan.with_suffix('.jsonl'), 'w', encoding='utf-8') as fh:
        for r in rows:
            fh.write(json.dumps(r) + '\n')
    (tmp_path / 'p2.txt').write_text('\n'.join([head] + left + right), encoding='utf-8')
    got = _run(capsys, scan, '--columns', 2, '--out', tmp_path / 'r.jsonl')
    got = got['scans']['p2']
    out = _rows(tmp_path / 'r.jsonl')
    assert not got['dropped'] and got['matched'] == {'L': 9, 'R': 8}
    assert [r['text'] for r in out] == [head] + left + right and out[0]['id'] == 'head'
