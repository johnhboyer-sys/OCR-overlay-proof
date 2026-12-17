# OCR-overlay-proof

Check an OCR transcription against the scan it came from by setting the transcription in the
book's own type and laying it over the ink.

The tool learns the type from the scan: it cuts out every copy of each letter and averages them
into one picture. It then sets each line of the transcription in those letters, in the same
places, and prints the scan in blue with the transcription in red on top. Where the two agree
they make black. Any colour left over is a difference.

![A line with one wrong letter: the e of "est" shows blue and red](docs/example.png)

It also checks every letter itself, and lists the places where the ink fits another letter
better than the one the transcription has.

It compares shapes and knows no language, so it cannot "correct" a misprint the way a reader
or a language model will. It is meant to sit beside them.

## What you need

- A clean scan of a printed book in one typeface. It has been used at 182 to 400 dpi.
- Line positions for each page, from Kraken, eScriptorium, Transkribus, or any OCR that exports
  ALTO or PAGE XML. The text in the file is the transcription that gets checked.
- A few pages whose text you have checked by hand, to learn the type from. Five pages were
  enough in one test (below), except for digits the five pages did not include.

## Install

```
pip install git+https://github.com/johnhboyer-sys/OCR-overlay-proof
```

Python 3.10 or later; needs only numpy and Pillow.

## Use

Put each scan beside its lines file, with the same name: `p012.png` and `p012.xml`.

```
overlay-proof learn checked/ --type type.npz     # learn from pages whose text is checked
overlay-proof check pages/ --type type.npz       # overlay pages and a list of flags
overlay-proof measure test/ --type type.npz      # plant errors on checked pages not learned from
```

`learn` also writes `type.png`, a sheet of every letter it learned with the number of copies
it saw. Look at it before trusting the type. Letters seen fewer than five times are drawn but
not used to judge.

`check` writes `overlay/index.html` (one line per card; hold the space bar or press `o` to see
the scan alone) and `overlay/flags.tsv`. The overlay page marks nothing, so that a person
reading it is not steered. Add `--show-flags` to list the program's own flags under each line.

`overlay-proof demo DIR` runs all of this on a made-up book in about half a minute.

## Starting from nothing

You do not need a good OCR model to begin. The type can be learned from a stock model's raw
reading, and the overlay then helps you correct it. Each round improves both the model and the
type.

1. Read five pages with a stock model (for Latin print, Kraken's CATMuS-Print). Choose pages
   that between them have every digit and capital.
2. Learn the type from that raw reading.
3. Correct the five pages on the overlay page. That gives you five pages of ground truth.
4. Train the OCR model further on those pages, and read the rest of the book again with it.
5. Learn the type again, from the corrected pages.
6. Check more pages, correct them, add them to the ground truth, and go round again.

Do not check a page with a type learned from that page's own uncorrected text: split the pages,
learn from one half and check the other. The overlay does not make the first pages perfect by
itself. It misses u/n and e/c, letters too rare to judge, and italics, so read those pages with
care.

Corrections go in a rulings file (`overlay_proof/rulings.py`), one JSON line per line ruled.
`rulings.export` writes each ruled line as an image with its text beside it, the form Kraken's
trainer reads with `ketos train -f path`.

## How well it works

Measured by planting one error at a time in lines whose text is known to be right, on pages
the type was not learned from.

**Bonitz, *Index Aristotelicus* (1870), Greek and Latin, 400 dpi.** Type learned from 44
columns:

| wrong accent | wrong letter | stop for comma | wrong digit | dropped letter | added letter | false flags |
|---|---|---|---|---|---|---|
| 289 of 289 | 301 of 305 | 279 of 291 | 246 of 246 | 297 of 305 | 303 of 305 | about 7 a column |

**John of St. Thomas, Reiser's edition (1930s), Latin, 182 to 200 ppi.**

| type learned from | wrong letter | stop for comma | wrong digit | false flags |
|---|---|---|---|---|
| 74 pages | 1,017 of 1,024 | 507 of 507 | 37 of 37 | 3.3 a column |
| 5 pages | 1,010 of 1,024 | 507 of 507 | 9 of 37 | 5.5 a column |

The five pages had no 0, 4 or 8, so the five-page type could not check most digits.

Both were measured with the code each book used.

**This tool, with nothing checked by hand.** Same book, pages 82, 231, 370, 862 and 869 read by
a stock Kraken model (CATMuS-Print Large), its raw reading used as the text to learn from;
tested on pages 103 and 115:

| wrong letter | stop for comma | dropped letter | added letter | dot (in/m) | wrong digit |
|---|---|---|---|---|---|
| 183 of 185 | 121 of 122 | 188 of 190 | 190 of 190 | 281 of 284 | 1 of 5 |

It raised 80 flags on the two pages (20 a column). Because the text is raw OCR, some of these
are real misreadings the check found (*pramissa* for *præmissa*, *aque* for *æque*). Most of
the rest are italic, small capital and letterspaced words, which this version does not learn.

## Limits

- Printed type only, one typeface at a time. Not handwriting.
- It misses letters that differ in a small part: u/n and e/c most often. In Bonitz, whose comma
  tails are faint, it missed some commas set as stops; in Reiser it caught them all.
- It does not check spaces.
- Italic, small capitals and bold need sorts of their own; this version learns roman only.
- It needs checked text to learn from. Wrong text teaches wrong letters.

## Tests

```
uv run --with pytest --with numpy --with pillow --no-project pytest tests -q
```

## Where it came from

The method was worked out on Bonitz's *Index Aristotelicus* and then used on John of St.
Thomas, both for [aristotle-reader](https://github.com/johnhboyer-sys/aristotle-reader). This
repository joins the two versions into one tool.
