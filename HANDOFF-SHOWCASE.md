# Handoff: README pictures from Bonitz (done 2026-12-17)

The README's "On a real page" shows four lines of Bonitz p. 218 as GPT-6-Astra read them
(`docs/bonitz-218-*.png`, cut from the overlay page `check` wrote).

## How they were made

- Scan: `https://archive.org/download/aristotelisopera05arisuoft/page/n467_w4000.jpg`
  (comes as 2912 px wide; line pitch 55.5 px, so the default scale is right).
- Kraken 7.1 with `bonitz-text/work/kraken15-102/models/e11-0.9967.safetensors`:
  `kraken -a -i p218.jpg p218.xml segment -bl ocr -m ...`. After `--columns 2`: 61 lines a
  column, in order, beside the two running heads.
- Astra's lines (`bonitz-text/raw/astra/page-218-{L,R}.txt`) took the corrected text's spacing
  where only spaces differ, and raised ᵃ ᵇ, as the old handoff said. Then 22 lines differ
  from the corrected text, not the 41 the old handoff counted (it may have compared against the
  corrected text before raising its column letters too; 89 differ that way).
- Rulings, one a line, matched in order per column; then
  `overlay-proof check p218.jpg --columns 2 --rulings rulings.jsonl --type type-twins.npz --out ov`.
- Result: 113 flags; all 22 wrong lines flagged at the error; 82 lines with none; 47 flags on
  L61, whose Kraken reading was garbage and so its letters badly placed.

## Two things the Bonitz type needed

1. **Marks Unicode cannot compose** (ȣ͂, ϗ̀, ȣ̔́): the Bonitz type has one sort for each, as the
   printer did, but `typefit.split` cut text one code point at a time, so ȣ͂ was set as ȣ with
   its accent unset. Fixed in the tool: a combining mark now goes with its letter
   (`tests/test_sorts.py`). Before: 154 flags, false ȣ→ȣ͂ flags on L14, R22, R50.
2. **Greek capitals**: bonitz-text pools them with their Latin twins
   (`bonitz_pipeline/type_fit.py` TWIN: one piece of type for Α and A), so the type has Z, not
   Ζ, and the overlay drew every Greek capital blue. A copy of the type gives each of
   ΑΒΕΖΗΙΚΜΝΟΡΤΧ its twin's shape. This is a matter of how that type was made, so the tool
   was left alone. The copy is not kept; this makes it:

       TWIN = dict(zip('ΑΒΕΖΗΙΚΜΝΟΡΤΧ', 'ABEZHIKMNOPTX'))
       t = tf.Type.load(src); k = [t.sorts.index(l) for g, l in TWIN.items()]
       grow = lambda a: np.concatenate([a, a[k]])
       tf.Type(list(t.sorts) + list(TWIN), grow(t.T), grow(t.off), grow(t.r), grow(t.q),
               grow(t.count), t.ratio).save(dst)

## The bold mark

`typefit.BOLD` was 'ᵇ', the raised b Bonitz prints. It did collide: `score` took the sort
"ᵇ" for a bold letter, so no roman sort could challenge it, and ᵇ read for ᵃ went unflagged.
BOLD is now 'ᴮ'. Nothing in the tool marks words bold yet, so no saved type changes.

## Review (Codex, GPT-6.2-Sol)

It found six faults in the first form of the split fix, all fixed with tests in
`tests/test_sorts.py`: `check.sorts_in` still cut the old way (it now shares
`typefit.word_sorts` with `split`); a planted drop left the letter's accent on its neighbour; a
ligature took a mark that belongs to its last letter; `set_text` styled no letter that has a
mark; an i with a mark under it fell out of the dot check (`typefit.dotted`); marks were found
by combining class, which misses enclosing marks (now by Unicode category M).

Two it raised are left, as they predate this work:

- Any style suffix can still clash with a letter a book prints: a type with a literal `ⁱ`, `ˢ`
  or `ᴮ` sort has the same fault `ᵇ` had. Marks that are not letters would end it; nothing in
  the tool sets styles yet, so no saved type would change.
- A type saved by this tool before the split fix, from a book with marks Unicode cannot
  compose, has the mark as a sort of its own; it cannot set the joined sort. Learn it again.

A second pass found the six fixed, and two more, fixed: a cedilla is a mark under the letter
too (`typefit.BELOW`), and `loosen` took any sort of two code points for a ligature. Left, as
older than this work: `rulings.load` does not NFC a hand-written ruling, so `measure` can look
for a planted error in the wrong place; `plant` finds no letter to drop in a word whose every
letter carries a mark; `check.changed('ȣ͂', '')` returns `[-1]`.

## Other books (2026-12-18)

To see whether the tool was tuned to Reiser, it was run on three English books from the PDF
Cropper test set (Wallace 1992, black and white; Cherniss, with Greek; Riezler 1940) and on
Bonitz with this tool's code. Results are in the README under "Other books". All runs were on
Kaggle (private dataset `johnhboyer/overlay-proof-tests`, kernels `johnhboyer/overlay-proof-run`
and `johnhboyer/overlay-proof-bonitz`); the work folder is `~/Developer/overlay-tests`. Kraken
goes in its own venv in /tmp there (uv; pip-installing it into Kaggle's Python pinned an old
safetensors, and Kraken's segmentation model would not load).

Three faults turned up, each fixed with a test that failed first:

- **A page where Kraken finds no line** made `learn` stop with "no line to measure the type
  by". `pages.columns` now gives no columns (`tests/test_sparse_page.py`).
- **Letter height on black-and-white scans** (`pages.letter_height`): the band across a line
  broke at the thin rows between serifs, and the padding took in the foot of the line below,
  darker than the line's own letters. The scale came out about twice too big and Wallace
  raised 31 false flags a line. Now the band grows from the line's darkest row; inside the
  line's box it may dip to a quarter of that row's darkness, outside it only to half
  (`tests/test_scale.py`).
- **Text and notes in one Kraken block** (Cherniss): one scale for both set one of them wrong.
  `pages.sizes` parts a block where the median line pitch on one side differs from the other
  by more than 12%, with at least four lines a side; `pages.part_scales` sizes each part by its
  letter height against the block's largest part (`tests/test_scale.py`).

And one setting: **`SWAP` 6 → 4**, from a sweep of thresholds over all four books. At 4,
Bonitz caught 223 of 237 stops set for commas (200 at 6) and 111 of 111 wrong letters (109),
for 2 more false flags in 250 lines; Wallace raised 3 more in 83 lines, Cherniss 1 more in
85, Riezler none. SWAP also decides which letter a flag suggests, so the full runs at 4 were
done again (below). Reiser has not been measured at 4.

On Bonitz, the old and new sizing code gave the same figures at the same threshold.
A Codex review (GPT-6.2-Sol) of the sizing code found three faults, fixed: the band ran
across the padding into the next line; a box starting above the scan gave an empty band; the
test went only through the helpers (a `columns` test now covers it). Two it raised are left: a
tie between two equally good places to part a block may move one line across; a type at
different pitches in different blocks behaves as before.

Not done: Bonitz margin line numbers inside the column crop (52 of 137 flags at the old
threshold were at a line's first or last letter, mostly these), which the Bonitz model leaves
out; italic and small capitals, which still need sorts of their own.

## Still open

- The tool has not been run on Windows. Kraken needs WSL there (see AGENTS.md).
- `claude/agent-ready` is not merged into `main`; the README's paste-this prompt works only
  once it is. No pull request yet: ask John first.
