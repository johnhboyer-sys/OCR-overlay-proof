# Handoff: README pictures from Bonitz

## The task

Put pictures in README.md that show the tool catching real OCR errors. Use the best
type there is, the Bonitz 1870 type: `~/Developer/bonitz-text/work/type-fit/type.npz`
(281 sorts). Pick lines where the error is plain to see. Bonitz (1870) is in the public
domain; do not use Reiser pages here until their copyright is checked.

Move this work to a local session: the Bonitz-trained Kraken model and its ALTO files
(`bonitz-text/work/kraken15-102/...`) are on the laptop and not in git. They read the
Greek and give the letter positions the type was fitted against.

## Page and texts

- Page 218 of Bonitz. Scan: `https://archive.org/download/aristotelisopera05arisuoft/page/n467_w4000.jpg`
  (leaf = page + 249). Line pitch at that size is 55.5 px, so no rescaling is needed.
- Corrected text: `bonitz-text/work/reconciled/page-218-L.txt` and `-R.txt`, 61 lines each.
- Raw reading with real errors: `bonitz-text/raw/astra/page-218-L.txt` and `-R.txt`,
  61 lines each, line for line with the corrected text.

## Preparing Astra's lines

Two changes, both to writing habits, not to letters:

1. Astra writes citations as "Μμ6. 1080 a26" where the book has "Μμ 6. 1080a26". Where
   Astra's line and the corrected line differ only in spaces, take the corrected spacing
   (difflib opcodes on the two strings; keep Astra's side unless the two sides are equal
   with spaces removed). Strip trailing spaces.
2. The Bonitz type has raised ᵃ and ᵇ for Bekker column letters. Write them raised:
   `re.sub(r'(?:(?<=\d)|(?<=^)|(?<=[\s,]))([ab])(?=\d)', ...)`.

After that, 41 lines still differ. Letter errors worth showing:

| line | Astra | book |
|---|---|---|
| L50 | ποιητικὴν παθητικὴν | ποιητικὴν ἢ παθητικὴν |
| L54 | ταδὶ | τοδὶ |
| L59 | ὅπως | ȣ̔́τως |
| R01 | ἔτȣς | ȣ̔́τως |
| R03 | δημιουργή- | δημιȣργή- |
| R08 | ἢ | ϗ̀ |
| R31 | Πα3. | Πε 3. |
| R52 | πκϛ40. | πκγ 40. |
| R53 | πχ14. | πγ 14. |
| R61 | τὸν διπλασίονα | τὴν διπλασίαν |

## Running it

Run it the way a user does: Kraken on the page gives the ALTO, then Astra's text goes in
as rulings (`{"page": "p218", "id": <line id>, "text": ...}`, lines matched in order per
column after `--columns 2`):

    overlay-proof check p218.jpg --columns 2 --rulings rulings.jsonl \
        --type ~/Developer/bonitz-text/work/type-fit/type.npz --out ov

## What failed

- A hand-made JSON lines file with only a box for each line: 773 flags on 122 lines.
  The letters were spread evenly over 1,300 px and the fit started far from the ink.
- Patching the tool to place words by gaps in the ink: worse, 2,384 flags. Reverted.
- Stock CATMuS ALTO plus rulings: 751 flags. Most lines get 0 to 5; about 20 get 15 to
  45, partly real errors, partly bad placement where CATMuS misread the Greek.

## A clash to settle

In the Bonitz type "ᵇ" is the raised b. In this tool `typefit.BOLD = 'ᵇ'` ends the name
of a bold sort ("Aᵇ"). A bare "ᵇ" does not collide today, but the two meanings should not
share a character. Change BOLD to another mark before anyone learns a type with bold.

## Also open

- The tool has not been run on Windows. Kraken needs WSL there (see AGENTS.md).
- `claude/agent-ready` is not merged into `main`; the README's paste-this prompt works only
  once it is. No pull request yet: ask John first.
