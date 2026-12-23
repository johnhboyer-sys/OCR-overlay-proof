"""overlay-proof: learn a book's type from its scan, then check a transcription against the ink.

Each scan (PNG, JPEG, TIFF) needs a lines file beside it with the same name: NAME.xml (ALTO or
PAGE XML, as Kraken, eScriptorium or Transkribus export it) or NAME.jsonl (see pages.py).

    overlay-proof marks   SCANS... --out marks          list how the OCR wrote each mark (once a book)
    overlay-proof learn   SCANS... --type type.npz      learn from pages whose text is checked
    overlay-proof characters SCANS... --type type.npz   which characters the book prints, for 'remake' (optional)
    overlay-proof check   SCANS... --type type.npz      write the overlay pages and the flags
    overlay-proof measure SCANS... --type type.npz      planted errors on checked pages not learned from
    overlay-proof score   SCANS... --type T --rulings R  the flags against a person's corrections
    overlay-proof export  SCANS... --rulings R --out D   pages read through, as training lines for Kraken
    overlay-proof text    SCANS... --out D [--rulings R] each page's transcription as NAME.txt, corrections in
    overlay-proof align   SCANS... --text T --out R     match a plain-text transcription to the OCR's lines
    overlay-proof demo    DIR                           learn and check on a made-up book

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

from . import align, characters, check, marks, pages, picture, rulings, score, synth, typefit as tf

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


def _names(scans: list[Path]) -> dict[Path, str]:
    """Each scan's name on the overlay page and in rulings: its file name without the extension,
    or with its folder in front where two scans share a file name."""
    stems = [s.stem for s in scans]
    return {s: (s.stem if stems.count(s.stem) == 1 else f'{s.parent.name}-{s.stem}') for s in scans}


def _lines(scan: Path, split: int) -> list[dict]:
    L = pages.read_lines(_lines_for(scan))
    return pages.split_columns(scan, L, split) if split == 2 else L


def _columns(scans: list[Path], use: bool | None, scale: float | None, log, split: int = 1,
             table: dict | None = None, ruled: dict | None = None, skipped: list | None = None,
             ratio: float | None = None) -> list[list[dict]]:
    """use=True: every line is checked text, unless a JSON lines file says otherwise.  None: as
    the lines file says.  Rulings put the person's text in place and mark those lines checked."""
    cols, names = [], _names(scans)
    for s in scans:
        L = _lines(s, split)
        if table:
            marks.rewrite(L, table)
        if use is not None:
            for l in L:
                l['use'] = l['use'] if l.get('use_given') else use
        if ruled:
            rulings.apply(L, names[s], ruled, only_ruled=False)
        cols += pages.columns(s, L, scale, name=names[s], skipped=skipped, ratio=ratio)
        log(f'{s.name}: {len(L)} lines')
    return cols


def _second(path: Path, scans: list[Path], split: int, table: dict | None, ruled: dict | None) -> dict[tuple[str, str], str]:
    """Another OCR's reading of each line, by (page, line id).  Its lines are matched to the scan's by
    their text and order, as `align` matches a transcription, for another OCR cuts and numbers the
    lines its own way.  The marks table is applied to both."""
    if path.is_file() and len(scans) > 1:
        raise SystemExit('--second is one file, but several scans were given: give a folder')
    out, names = {}, _names(scans)
    for s in scans:
        f = path if path.is_file() else next((p for e in ('.xml', '.jsonl', '.txt')
                                              if (p := path / f'{names[s]}{e}').exists()), None)
        if f is None:
            raise SystemExit(f'{s.name}: no second reading {names[s]}.xml, .jsonl or .txt in {path}')
        if f.samefile(_lines_for(s)):
            raise SystemExit(f'{f} is the reading being checked, not a second one')
        L = _lines(s, split)
        if f.suffix.lower() in ('.xml', '.jsonl'):
            two = pages.read_lines(f)
            two = pages.split_columns(s, two, split) if split == 2 else two
            text = [l['text'] for _, l in align.order(two, split == 2)]
        else:
            text = [t for _, t in align.read_text(f)]
        if table:
            marks.rewrite(L, table)
            text = [marks.apply(t, table) for t in text]
        rulings.apply(L, names[s], ruled or {}, only_ruled=False)
        got = align.align(L, [(n, t) for n, t in enumerate(text, 1) if t.strip()], split == 2)
        dropped = {d['id'] for d in got['dropped']}
        out.update({(names[s], r['id']): r['text'] for r in got['rows'] if r['id'] not in dropped})
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog='overlay-proof', description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='do', required=True)
    for name in ('learn', 'check', 'measure', 'score', 'characters'):
        p = sub.add_parser(name)
        p.add_argument('scans', nargs='+', help='scan files, or folders of them')
        p.add_argument('--type', type=Path, required=True, help='the learned type (.npz)')
        p.add_argument('--scale', type=float, help=f'enlarge the scans this much (default: to a line pitch of {tf.PITCH} px)')
        p.add_argument('--columns', type=int, default=1, choices=(1, 2),
                       help='2: part lines the OCR ran across two columns, at the gutter')
        p.add_argument('--rulings', type=Path, help='corrections (JSON lines: page, id, text) to put in place first')
        p.add_argument('--marks', type=Path, help="the marks table (marks.tsv) filled in after 'marks'")
        p.add_argument('--json', action='store_true', help='print the result as one JSON object')
        if name == 'check':
            p.add_argument('--out', type=Path, default=Path('overlay'), help='folder for the pages and flags')
            p.add_argument('--second', type=Path, help="another OCR's reading of the same pages, for 'remake' in the --json "
                           'output: a lines file or plain text (for one scan), or a folder of NAME.xml, NAME.jsonl or NAME.txt')
            p.add_argument('--characters', metavar='FILE', help="for 'remake' in the --json output: the characters.json that "
                           "'characters' wrote, or 'auto' to take the characters found on these pages")
            p.add_argument('--show-flags', action='store_true', help="list the program's flags under each line")
        if name == 'characters':
            p.add_argument('--out', type=Path, default=Path('characters'), help='folder for characters.html and characters.json')
        if name == 'measure':
            p.add_argument('--seed', type=int, default=1)
    m = sub.add_parser('marks')
    m.add_argument('scans', nargs='+', help='scan files, or folders of them')
    m.add_argument('--columns', type=int, default=1, choices=(1, 2))
    m.add_argument('--out', type=Path, default=Path('marks'))
    m.add_argument('--json', action='store_true', help='print the result as one JSON object')
    e = sub.add_parser('export')
    e.add_argument('scans', nargs='+', help='scan files, or folders of them')
    e.add_argument('--rulings', type=Path, required=True,
                   help='the rulings file; every line of the pages given is written, ruled or not, so give only pages read through')
    e.add_argument('--out', type=Path, required=True, help='folder for NAME.png and NAME.gt.txt')
    e.add_argument('--columns', type=int, default=1, choices=(1, 2))
    e.add_argument('--marks', type=Path, help="the marks table, as given to learn")
    e.add_argument('--json', action='store_true', help='print the result as one JSON object')
    x = sub.add_parser('text')
    x.add_argument('scans', nargs='+', help='scan files, or folders of them')
    x.add_argument('--rulings', type=Path, help='corrections (JSON lines) to put in place; without it, the OCR as it read')
    x.add_argument('--out', type=Path, required=True, help='folder for NAME.txt, one per scan')
    x.add_argument('--columns', type=int, default=1, choices=(1, 2))
    x.add_argument('--marks', type=Path, help="the marks table, as given to check")
    x.add_argument('--json', action='store_true', help='print the result as one JSON object')
    g = sub.add_parser('align')
    g.add_argument('scans', nargs='+', help='scan files, or folders of them')
    g.add_argument('--text', type=Path, help='the transcription: a text file (for one scan) or a folder of NAME.txt; '
                   'default: NAME.txt beside each scan')
    g.add_argument('--out', type=Path, required=True, help='the rulings file to write (JSON lines)')
    g.add_argument('--columns', type=int, default=1, choices=(1, 2))
    g.add_argument('--marks', type=Path, help="the marks table, as given to check")
    g.add_argument('--json', action='store_true', help='print the result as one JSON object')
    d = sub.add_parser('demo')
    d.add_argument('dir', type=Path)
    a = ap.parse_args(argv)
    t0 = time.time()
    log = lambda *x: print(*x, f'({time.time() - t0:.0f}s)', file=sys.stderr, flush=True)

    table = marks.load(a.marks) if getattr(a, 'marks', None) else None
    ruled = rulings.load(a.rulings) if getattr(a, 'rulings', None) else None
    skipped: list = []

    def nothing_set(cols):
        if not any(cols):
            raise SystemExit('no line could be set: ' + (f'{len(skipped)} skipped, e.g. {skipped[0]["why"]}'
                                                         if skipped else 'no lines found'))
    as_json = getattr(a, 'json', False)
    say = (lambda *x: None) if as_json else print
    if a.do == 'marks':
        seen = marks.survey([(s, _lines(s, a.columns)) for s in _scans(a.scans)])
        page, tsv, listed = marks.write(seen, a.out)
        say(f'{len(seen)} marks -> {tsv}')
        say(f'open {page}, fill in the "write as" column of {tsv.name}, then give --marks {tsv} to learn and check')
        result = {'table': str(tsv), 'page': str(page), 'marks': listed}

    elif a.do == 'learn':
        if a.type.suffix.lower() == '.png':
            raise SystemExit('--type names the type file (.npz); its sheet is written beside it as .png')
        scans = _scans(a.scans)
        ratio = pages.book_ratio([(s, _lines(s, a.columns)) for s in scans])
        cols = _columns(scans, True, a.scale, log, a.columns, table, ruled, skipped, ratio)
        nothing_set(cols)
        try:
            ty = check.learn(cols, log=log)
        except ValueError as e:
            raise SystemExit(str(e))
        ty.ratio = ratio
        ty.save(a.type)
        picture.sheet(ty, a.type.with_suffix('.png'))
        rare = [s for s, n in zip(ty.sorts, ty.count) if n < tf.MIN_CHECK]
        say(f'{len(ty.sorts)} sorts from {int(ty.count.sum())} letters -> {a.type}')
        say(f'look over {a.type.with_suffix(".png")} before trusting it')
        if rare:
            say(f'{len(rare)} sorts seen fewer than {tf.MIN_CHECK} times, drawn but not used to judge: {" ".join(rare)}')
        result = {'type': str(a.type), 'sheet': str(a.type.with_suffix('.png')), 'sorts': len(ty.sorts),
                  'letters': int(ty.count.sum()), 'rare': rare, 'skipped': skipped,
                  'marks_changed': {k: w for k, w in (table or {}).items() if k != w}}

    elif a.do == 'check':
        ty = tf.Type.load(a.type)
        cols = _columns(_scans(a.scans), None, a.scale, log, a.columns, table, ruled, skipped, ty.ratio)
        nothing_set(cols)
        second = _second(a.second, _scans(a.scans), a.columns, table, ruled) if a.second else {}
        done = check.check(cols, ty)
        absent = '' if not a.characters else characters.load(Path(a.characters)) if a.characters != 'auto' else \
            characters.absent(characters.choose(characters.found([l['text'] for col in cols for l in col] + list(second.values()), ty)))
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
            for k in skipped:                          # lines that could not be set: a person must look
                w.writerow([k['page'], k['id'], 'not set', k['why'], '', '', k['text'] or k['read']])
        page = picture.page(done, a.out, f'overlay: {", ".join(s.stem for s in _scans(a.scans))}',
                            a.show_flags, check.flags)
        say(f'{n} flags -> {a.out / "flags.tsv"}')
        if skipped:
            say(f'{len(skipped)} lines could not be set (listed in flags.tsv as "not set"); read them on the scan')
        say(f'open {page}')
        result = {'flags': n, 'flags_tsv': str(a.out / 'flags.tsv'), 'page': str(page),
                  'lines': sum(len(col) for col, _ in done), 'skipped': skipped}
        if as_json:
            result['by_line'] = []
            for col, here in done:
                for l in col:
                    other = second.get((l.get('page', ''), l['id']))
                    ok, why = check.remake(l, here, other, absent=absent)
                    result['by_line'].append({'page': l.get('page', ''), 'id': l['id'], 'remake': ok, 'why': why, 'words': [
                        {'text': w, 'remake': ok, 'why': why} for w, ok, why in check.remake_words(l, here, other, absent=absent)]})
            result['by_line'] += [{'page': k['page'], 'id': k['id'], 'remake': False, 'why': [f"not set: {k['why']}"], 'words': []}
                                  for k in skipped]

    elif a.do == 'characters':
        ty = tf.Type.load(a.type)
        cols = _columns(_scans(a.scans), None, a.scale, log, a.columns, table, ruled, skipped, ty.ratio)
        nothing_set(cols)
        page, tsv, got = characters.write(check.check(cols, ty), [l['text'] for col in cols for l in col]
                                          + [k['text'] or k['read'] for k in skipped], ty, a.out)
        on = characters.choose(got)['printed']
        say(f'ticked: {", ".join(on) or "none"}; not found: {", ".join(k for k in got if k not in on)}')
        say(f'open {page} to change that, or give --characters {tsv} to check as it is')
        result = {'page': str(page), 'characters': str(tsv), 'printed': on, 'found': got, 'skipped': skipped}

    elif a.do == 'measure':
        ty = tf.Type.load(a.type)
        cols = _columns(_scans(a.scans), True, a.scale, log, a.columns, table, ruled, skipped, ty.ratio)
        nothing_set(cols)
        m = check.measure(cols, ty, seed=a.seed, log=log)
        if not m['lines']:
            raise SystemExit('no line is marked checked, so nothing could be measured')
        say(check.report(m))
        result = {**m, 'skipped': skipped}

    elif a.do == 'score':
        if not a.rulings:
            raise SystemExit('score needs --rulings: the corrections saved from the overlay page')
        ty = tf.Type.load(a.type)
        scans = _scans(a.scans)
        cols = _columns(scans, None, a.scale, log, a.columns, table, None, skipped, ty.ratio)   # as the OCR read them
        nothing_set(cols)
        s = score.score(check.check(cols, ty), ruled)
        names = set(_names(scans).values())
        s['unmatched_rulings'] = sum(1 for (pg, i) in ruled if pg not in names)
        say(score.report(s))
        result = {**s, 'skipped': skipped}

    elif a.do == 'export':
        ruled, n, per = rulings.load(a.rulings), 0, {}
        scans = _scans(a.scans)
        names = _names(scans)
        for s in scans:
            L = _lines(s, a.columns)
            if table:
                marks.rewrite(L, table)
            per[names[s]] = rulings.export(s, L, names[s], ruled, a.out, every=True)
            n += per[names[s]]
        missing = sum(1 for (pg, i) in ruled if pg not in names.values())
        say(f'{n} lines -> {a.out}' + (f'; {missing} rulings are for other pages' if missing else ''))
        say(f'train with: ketos train -f path -i MODEL --resize union {a.out}/*.png')
        result = {'lines': n, 'per_scan': per, 'unmatched_rulings': missing, 'out': str(a.out)}

    elif a.do == 'text':
        scans = _scans(a.scans)
        names, n = _names(scans), 0
        a.out.mkdir(parents=True, exist_ok=True)
        for s in scans:
            L = _lines(s, a.columns)
            if table:
                marks.rewrite(L, table)
            n += sum(1 for l in L if (names[s], l['id']) in (ruled or {}) and ruled[names[s], l['id']]['text'] != l['text'])
            rulings.apply(L, names[s], ruled or {}, only_ruled=False)
            (a.out / f'{names[s]}.txt').write_text(''.join(l['text'] + '\n' for _, l in align.order(L, a.columns == 2)),
                                                    encoding='utf-8')
        missing = sum(1 for (pg, i) in (ruled or {}) if pg not in names.values())
        say(f'{len(scans)} pages -> {a.out}' + (f', corrections in {n} of their lines' if ruled else '')
            + (f'; {missing} corrections are for other pages' if missing else ''))
        result = {'pages': len(scans), 'corrected_lines': n, 'unmatched_rulings': missing, 'out': str(a.out)}

    elif a.do == 'align':
        scans = _scans(a.scans)
        names = _names(scans)
        if a.text and a.text.is_file() and len(scans) > 1:
            raise SystemExit('--text is one file, but several scans were given: give a folder of NAME.txt files')
        per, n, rows = {}, 0, []
        for s in scans:
            t = a.text if a.text and a.text.is_file() else \
                a.text / f'{names[s]}.txt' if a.text else s.with_suffix('.txt')
            if not t.exists():
                raise SystemExit(f'{s.name}: no transcription at {t}')
            text = align.read_text(t)
            if not text:
                raise SystemExit(f'{t}: no lines of text')
            L = _lines(s, a.columns)
            if table:
                marks.rewrite(L, table)
            got = align.align(L, text, a.columns == 2)
            rows += [{'page': names[s], **r} for r in got.pop('rows')]
            per[names[s]] = got
            log(f'{s.name}: {got["ocr_lines"]} OCR lines, {got["text_lines"]} of text')
        a.out.parent.mkdir(parents=True, exist_ok=True)
        with open(a.out, 'w', encoding='utf-8') as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + '\n')
        for name, p in per.items():
            say(f'{name}: matched ' + ', '.join(f'{c} {k}' for c, k in p['matched'].items()) + ' lines')
            for d_ in p['dropped']:
                say(f'  dropped ({d_["column"]}) {d_["id"]}: {d_["text"]!r}')
            for m in p['low']:
                say(f'  low similarity {m["sim"]:.2f}: text line {m["line"]} {m["text"]!r} against OCR {m["id"]} {m["ocr"]!r}')
            for u in p['unmatched']:
                say(f'  left over, matches no OCR line: text line {u["line"]} {u["text"]!r}')
        say(f'{len(rows)} rulings -> {a.out}')
        result = {'rulings': str(a.out), 'scans': per}

    elif a.do == 'demo':
        result = None
        ims = synth.book(a.dir, pages=3, lines=24)
        log('made 3 pages in', a.dir)
        main(['learn', str(ims[0]), str(ims[1]), '--type', str(a.dir / 'type.npz')])
        L = pages.read_lines(ims[2].with_suffix('.jsonl'))
        for i, right, wrong in ((2, 'his', 'bis'), (9, 'quoddam', 'quodam')):   # two errors for the eye to find:
            assert right in L[i]['text'], (i, L[i]['text'])                     # a wrong letter, a letter left out
            L[i]['text'] = L[i]['text'].replace(right, wrong, 1)
        with open(ims[2].with_suffix('.jsonl'), 'w', encoding='utf-8') as fh:
            for l in L:
                fh.write(json.dumps(l) + '\n')
        main(['check', str(ims[2]), '--type', str(a.dir / 'type.npz'), '--out', str(a.dir / 'overlay')])
        print('two errors were planted on page 3: bis for his in line 3, quodam for quoddam in line 10')
    if as_json and result is not None:
        print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
