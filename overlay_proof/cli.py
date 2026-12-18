"""overlay-proof: learn a book's type from its scan, then check a transcription against the ink.

Each scan (PNG, JPEG, TIFF) needs a lines file beside it with the same name: NAME.xml (ALTO or
PAGE XML, as Kraken, eScriptorium or Transkribus export it) or NAME.jsonl (see pages.py).

    overlay-proof marks   SCANS... --out marks          list how the OCR wrote each mark (once a book)
    overlay-proof learn   SCANS... --type type.npz      learn from pages whose text is checked
    overlay-proof check   SCANS... --type type.npz      write the overlay pages and the flags
    overlay-proof measure SCANS... --type type.npz      planted errors on checked pages not learned from
    overlay-proof demo    DIR                           all three on a made-up book
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

from . import check, marks, pages, picture, synth, typefit as tf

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
        if name == 'check':
            p.add_argument('--out', type=Path, default=Path('overlay'), help='folder for the pages and flags')
            p.add_argument('--show-flags', action='store_true', help="list the program's flags under each line")
        if name == 'measure':
            p.add_argument('--seed', type=int, default=1)
    m = sub.add_parser('marks')
    m.add_argument('scans', nargs='+', help='scan files, or folders of them')
    m.add_argument('--columns', type=int, default=1)
    m.add_argument('--out', type=Path, default=Path('marks'))
    d = sub.add_parser('demo')
    d.add_argument('dir', type=Path)
    a = ap.parse_args(argv)
    t0 = time.time()
    log = lambda *x: print(*x, f'({time.time() - t0:.0f}s)', file=sys.stderr, flush=True)

    table = marks.load(a.marks) if getattr(a, 'marks', None) else None
    if a.do == 'marks':
        seen = marks.survey([(s, _lines(s, a.columns)) for s in _scans(a.scans)])
        page, tsv = marks.write(seen, a.out)
        print(f'{len(seen)} marks -> {tsv}')
        print(f'open {page}, fill in the "write as" column of {tsv.name}, then give --marks {tsv} to learn and check')

    elif a.do == 'learn':
        cols = _columns(_scans(a.scans), True, a.scale, log, a.columns, table)
        ty = check.learn(cols, log=log)
        ty.save(a.type)
        picture.sheet(ty, a.type.with_suffix('.png'))
        rare = [s for s, n in zip(ty.sorts, ty.count) if n < tf.MIN_CHECK]
        print(f'{len(ty.sorts)} sorts from {int(ty.count.sum())} letters -> {a.type}')
        print(f'look over {a.type.with_suffix(".png")} before trusting it')
        if rare:
            print(f'{len(rare)} sorts seen fewer than {tf.MIN_CHECK} times, drawn but not used to judge: {" ".join(rare)}')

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
        print(f'{n} flags -> {a.out / "flags.tsv"}')
        print(f'open {page}')

    elif a.do == 'measure':
        ty = tf.Type.load(a.type)
        m = check.measure(_columns(_scans(a.scans), True, a.scale, log, a.columns, table), ty, seed=a.seed, log=log)
        print(check.report(m))

    elif a.do == 'demo':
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


if __name__ == '__main__':
    main()
