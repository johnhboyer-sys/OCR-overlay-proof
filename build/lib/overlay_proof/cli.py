"""overlay-proof: learn a book's type from its scan, then check a transcription against the ink.

Each scan (PNG, JPEG, TIFF) needs a lines file beside it with the same name: NAME.xml (ALTO or
PAGE XML, as Kraken, eScriptorium or Transkribus export it) or NAME.jsonl (see pages.py).

    overlay-proof marks   SCANS... --out marks          list how the OCR wrote each mark (once a book)
    overlay-proof learn   SCANS... --type type.npz      learn from pages whose text is checked
    overlay-proof check   SCANS... --type type.npz      write the overlay pages and the flags
    overlay-proof measure SCANS... --type type.npz      planted errors on checked pages not learned from
    overlay-proof export  SCANS... --rulings R --out D   ruled lines as training images for Kraken
    overlay-proof demo    DIR                           all three on a made-up book

Add --json to any command for one JSON object on standard output (progress goes to standard
error).  Coding agents: read AGENTS.md.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

from . import check, marks, pages, picture, rulings, synth, typefit as tf

IMAGES = ('.png', '.jpg', '.jpeg', '.tif', '.tiff')


def _lines_for(scan: Path) -> Path:
    for ext in ('.xml', '.jsonl'):
        p = scan.with_suffix(ext)
        if p.exists():
            return p
    raise SystemExit(f'{scan}: no {scan.stem}.xml or {scan.stem}.jsonl beside it')


def _scans(args: list[str]) -> list[Path]:
    out = []
    for a in map(Path, args):
        if a.is_dir():
            out += sorted(p for p in a.iterdir() if p.suffix.lower() in IMAGES)
        else:
            out.append(a)
    if not out:
        raise SystemExit('no scans given')
    return out


def _lines(scan: Path, split: int) -> list[dict]:
    L = pages.read_lines(_lines_for(scan))
    return pages.split_columns(scan, L, split) if split > 1 else L


def _columns(scans: list[Path], use: bool | None, scale: float | None, log, split: int = 1,
             table: dict | None = None) -> list[list[dict]]:
    """use=True: every line is checked text.  None: as the lines file says."""
    cols = []
    for s in scans:
        L = _lines(s, split)
        if table:
            marks.rewrite(L, table)
        if use is not None:
            for l in L:
                l['use'] = use
        cols += pages.columns(s, L, scale, name=s.stem)
        log(f'{s.name}: {len(L)} lines')
    return cols


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog='overlay-proof', description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='do', required=True)
    for name in ('learn', 'check', 'measure'):
        p = sub.add_parser(name)
        p.add_argument('scans', nargs='+', help='scan files, or folders of them')
        p.add_argument('--type', type=Path, required=True, help='the learned type (.npz)')
        p.add_argument('--scale', type=float, help=f'enlarge the scans this much (default: to a line pitch of {tf.PITCH} px)')
        p.add_argument('--columns', type=int, default=1,
                       help='2: part lines the OCR ran across two columns, at the gutter')
        p.add_argument('--marks', type=Path, help="the marks table (marks.tsv) filled in after 'marks'")
        p.add_argument('--json', action='store_true', help='print the result as one JSON object')
        if name == 'check':
            p.add_argument('--out', type=Path, default=Path('overlay'), help='folder for the pages and flags')
            p.add_argument('--show-flags', action='store_true', help="list the program's flags under each line")
        if name == 'measure':
            p.add_argument('--seed', type=int, default=1)
    m = sub.add_parser('marks')
    m.add_argument('scans', nargs='+', help='scan files, or folders of them')
    m.add_argument('--columns', type=int, default=1)
    m.add_argument('--out', type=Path, default=Path('marks'))
    m.add_argument('--json', action='store_true', help='print the result as one JSON object')
    e = sub.add_parser('export')
    e.add_argument('scans', nargs='+', help='scan files, or folders of them')
    e.add_argument('--rulings', type=Path, required=True, help='the rulings file (JSON lines: page, id, text)')
    e.add_argument('--out', type=Path, required=True, help='folder for NAME.png and NAME.gt.txt')
    e.add_argument('--columns', type=int, default=1)
    e.add_argument('--json', action='store_true', help='print the result as one JSON object')
    d = sub.add_parser('demo')
    d.add_argument('dir', type=Path)
    a = ap.parse_args(argv)
    t0 = time.time()
    log = lambda *x: print(*x, f'({time.time() - t0:.0f}s)', file=sys.stderr, flush=True)

    table = marks.load(a.marks) if getattr(a, 'marks', None) else None
    as_json = getattr(a, 'json', False)
    say = (lambda *x: None) if as_json else print
    if a.do == 'marks':
        seen = marks.survey([(s, _lines(s, a.columns)) for s in _scans(a.scans)])
        page, tsv, listed = marks.write(seen, a.out)
        say(f'{len(seen)} marks -> {tsv}')
        say(f'open {page}, fill in the "write as" column of {tsv.name}, then give --marks {tsv} to learn and check')
        result = {'table': str(tsv), 'page': str(page), 'marks': listed}

    elif a.do == 'learn':
        cols = _columns(_scans(a.scans), True, a.scale, log, a.columns, table)
        ty = check.learn(cols, log=log)
        ty.save(a.type)
        picture.sheet(ty, a.type.with_suffix('.png'))
        rare = [s for s, n in zip(ty.sorts, ty.count) if n < tf.MIN_CHECK]
        say(f'{len(ty.sorts)} sorts from {int(ty.count.sum())} letters -> {a.type}')
        say(f'look over {a.type.with_suffix(".png")} before trusting it')
        if rare:
            say(f'{len(rare)} sorts seen fewer than {tf.MIN_CHECK} times, drawn but not used to judge: {" ".join(rare)}')
        result = {'type': str(a.type), 'sheet': str(a.type.with_suffix('.png')), 'sorts': len(ty.sorts),
                  'letters': int(ty.count.sum()), 'rare': rare, 'marks_changed': table or {}}

    elif a.do == 'check':
        ty = tf.Type.load(a.type)
        done = check.check(_columns(_scans(a.scans), None, a.scale, log, a.columns, table), ty)
        a.out.mkdir(parents=True, exist_ok=True)
        with open(a.out / 'flags.tsv', 'w', newline='', encoding='utf-8') as fh:
            w = csv.writer(fh, delimiter='\t')
            w.writerow(['page', 'line', 'kind', 'has', 'fits', 'letter', 'text'])
            n = 0
            for col, here in done:
                for l in col:
                    for f in check.flags(l, here, all_kinds=True):
                        w.writerow([l.get('page', ''), l['id'], f['kind'], f['has'], f['fits'], f['i'], l['text']])
                        n += f['kind'] not in ('unseen', 'worn')
        page = picture.page(done, a.out, f'overlay: {", ".join(s.stem for s in _scans(a.scans))}',
                            a.show_flags, check.flags)
        say(f'{n} flags -> {a.out / "flags.tsv"}')
        say(f'open {page}')
        result = {'flags': n, 'flags_tsv': str(a.out / 'flags.tsv'), 'page': str(page),
                  'lines': sum(len(col) for col, _ in done)}

    elif a.do == 'measure':
        ty = tf.Type.load(a.type)
        m = check.measure(_columns(_scans(a.scans), True, a.scale, log, a.columns, table), ty, seed=a.seed, log=log)
        say(check.report(m))
        result = m

    elif a.do == 'export':
        ruled, n, per = rulings.load(a.rulings), 0, {}
        for s in _scans(a.scans):
            per[s.stem] = rulings.export(s, _lines(s, a.columns), s.stem, ruled, a.out)
            n += per[s.stem]
        missing = len(ruled) - n
        say(f'{n} lines -> {a.out}' + (f'; {missing} rulings matched no line of these scans' if missing else ''))
        say(f'train with: ketos train -f path -i MODEL --resize union {a.out}/*.png')
        result = {'lines': n, 'per_scan': per, 'unmatched_rulings': missing, 'out': str(a.out)}

    elif a.do == 'demo':
        result = None
        ims = synth.book(a.dir, pages=3, lines=24)
        log('made 3 pages in', a.dir)
        main(['learn', str(ims[0]), str(ims[1]), '--type', str(a.dir / 'type.npz')])
        L = pages.read_lines(ims[2].with_suffix('.jsonl'))
        L[2]['text'] = L[2]['text'].replace('e', 'c', 1)        # two errors for the eye to find
        L[9]['text'] = L[9]['text'].replace('n', 'u', 1)
        with open(ims[2].with_suffix('.jsonl'), 'w', encoding='utf-8') as fh:
            for l in L:
                fh.write(json.dumps(l) + '\n')
        main(['check', str(ims[2]), '--type', str(a.dir / 'type.npz'), '--out', str(a.dir / 'overlay')])
        print('two errors were planted on page 3, in lines l002 and l009')
    if as_json and result is not None:
        print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
