# OCR-overlay-proof

**Find the mistakes in a computer's reading of a printed book, by looking at them.**

See it on five books, with a step-by-step guide for people who don't code: **[overlay.johnhboyer.com](https://overlay.johnhboyer.com)**

OCR software reads the scan of a page and types out a transcription. It gets some letters
wrong, and reading the whole transcription against the scan to find them is slow. This tool
makes it quick. It sets each line of the transcription in the book's own type and lays it over
the scan of that line. Where transcription and scan agree, the letters are black. A letter that
stands in the transcription but not in the scan shows red. Ink that stands in the scan but not
in the transcription shows blue. Your eye goes
straight to the red and blue.

It makes one web page that you open in a browser. No programming is needed to read it.

![The review page: line 41 has red and blue marks at the raised a and at the last letter](docs/review-overlay.png)
*The review page, on a page of Bonitz's* Index Aristotelicus *(1870). The transcription is what a Kraken
model read. On line 41 the model wrote a plain a in "984a11", where the book prints a raised a
(red and blue), and it left the accent off the last letter, which shows blue.*

![The same page with "Show scan only" on, and line 41 corrected in its box](docs/review-scan-only.png)
*"Show scan only" switches every line to the plain scan, so you can see what the book really
says. To fix a line, click its box and type. The top of the page counts your changes.*

![A line with a yellow band over the capital Ἐ](docs/review-not-learned.png)
*A yellow band marks a letter the tool has not yet learned from the book, and the line's label
names it (here Ἐ). The tool cannot judge that letter, so check it by eye.*

The scans are from a book that is out of copyright: Hermann Bonitz died in 1888. The type was
learned from 44 other columns of the same book.

To use the page, you:

1. Open the file in a browser. It is one file, with the pictures inside, so you can send it by
   email.
2. Read each line. Black means the transcription and scan agree. Switch to "Show scan only" when a
   mark puzzles you. A yellow band marks a letter the tool has not yet learned from the book;
   check it by eye.
3. Type a fix in the line's box where the transcription is wrong. Tick "read through" when you have
   read a page to the end.
4. Press "Save corrections". The page gives you a file, `corrections.jsonl`, to send back.

The page does not mark the tool's own guesses, so that they do not steer your reading. Add
`--show-flags` to `check` if you want them listed.

It compares shapes and knows no language, so it cannot "correct" a misprint the way a reader
or a language model will. It is meant to sit beside them.

## How it works

The tool learns the type from the scan: it cuts out every copy of each letter and averages them
into one picture. It then sets each line of the transcription in those letters, in the same places, and
prints the scan in blue with the transcription in red on top. Where the two agree they make
black. Red or blue standing alone is a difference.

![A line with one wrong letter: the e of "est" shows blue and red](docs/example.png)

It also checks every letter itself, and lists the places where the ink fits another letter
better than the one the transcription has.

## How well does it work?

**A person read a page with it.** One page of Wallace's book (83 lines, from a 1992 scan): a
person read every line through the overlay and corrected 5 errors in the OCR transcription. The tool had
flagged 4 of the 5. The one it missed was a `?` the tool had never seen in this book's type; the
yellow "not learned yet" band marked that letter instead. On the 78 lines that were right, the
tool raised 32 flags.

**Planted errors.** The tool was also tested by putting one error at a time into lines
known to be right, on pages it had not learned from, and counting how many it flagged. The
text was raw OCR from a stock Kraken model, nothing checked by hand, and the type was learned
from five other page sides of each book. Two more page sides were tested.

| book | wrong letter | stop for comma | dropped letter | added letter | wrong digit | m for in or n for ri | in for m or ri for n | flags on lines with no planted error |
|---|---|---|---|---|---|---|---|---|
| Wallace (1992) | 79 of 79 | 62 of 62 | 81 of 81 | 81 of 81 | 12 of 12 | 68 of 68 | 78 of 78 | 38 in 83 lines |
| Cherniss, English with Greek | 79 of 81 | 60 of 60 | 83 of 83 | 83 of 83 | 38 of 38 | 53 of 53 | 75 of 75 | 196 in 85 lines |
| Riezler (1940) | 78 of 78 | 58 of 58 | 76 of 78 | 78 of 78 | 2 of 5 | 55 of 55 | 78 of 78 | 14 in 80 lines |

Some flags on raw OCR mark real misreadings. In Cherniss, most are Greek that Kraken read as
Latin letters. It missed 3 of the 5 wrong digits and 2 of the 78 dropped letters in Riezler's test.
"How well it works", further down, has more books and the details.

## On a real page

Page 218 of Bonitz's *Index Aristotelicus* (1870), as a language model (GPT-6-Astra) read it
from the scan, set in Bonitz's type over the scan:

![The model typed πχ 14 where the book has πγ 14: the χ stands in red](docs/bonitz-218-R53.png)
*πχ 14 for πγ 14.*

![The model typed ἔτȣς where the book has ȣ̔́τως: red and blue part over the word](docs/bonitz-218-R01.png)
*ἔτȣς for ȣ̔́τως.*

![The model left out a word: the book's ἢ stands in blue alone](docs/bonitz-218-L50.png)
*A word left out: the book's ἢ shows blue alone.*

![The model typed ἢ where the book has ϗ̀ (καί)](docs/bonitz-218-R08.png)
*ἢ for ϗ̀ (καί).*

The model's transcription differs from the scan in 22 of the page's 122 lines. The check flagged all
22, each at the wrong letter or the gap, and left 82 lines unflagged. Of the 113 flags, 47 fell
on one line whose letters Kraken had placed badly.

How it was run: Kraken, with a model trained on Bonitz, gave the line and letter positions,
and the model's text went in as rulings. Its spacing in citations and its column letters
(written raised, as Bonitz prints them) were first changed to the book's; its letters were
left as it read them. The type was learned in another project from the whole book's corrected
text, this page with it. That project pools Greek capitals with their Latin twins (one piece
of type served both), so a copy of the type gives each Greek capital its twin's shape.

## Try it without installing

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/johnhboyer-sys/OCR-overlay-proof/blob/main/notebooks/try-overlay-proof.ipynb)

The notebook runs in your browser on Google Colab (or Kaggle). Press *Run all*: it first shows a
made-up book with two planted errors, then asks for your own page scans, reads them with Kraken,
learns their type, and downloads `overlay-results.zip`: the review page (`review-page.html`), each
page's text (`transcription-text/`), Kraken's reading with line positions (`transcription-xml/`),
the learned type (`learned-type.npz`) and a `READ-ME.txt`. To put corrections in, run it again and
upload the page images, `overlay-results.zip` and the `corrections.jsonl` the review page saved:
it skips reading and learning and gives a new zip with the corrected text. A free GPU makes the
reading faster (*Runtime → Change runtime type → T4 GPU*).

## The easy way

You need no programming. Put your scans in a folder, open a coding agent there (Claude Code or
Codex), and paste:

> Use https://github.com/johnhboyer-sys/OCR-overlay-proof to proofread the scans in this
> folder. Follow its AGENTS.md.

The agent installs the tool, reads the pages, and makes the overlay. It asks you only what needs
your eye, with pictures, and you tell it corrections in plain words.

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
overlay-proof marks pages/ --out marks           # how the OCR wrote each mark, once a book
overlay-proof learn checked/ --type type.npz     # learn from pages whose text is checked
overlay-proof check pages/ --type type.npz       # overlay pages and a list of flags
overlay-proof measure test/ --type type.npz      # plant errors on checked pages not learned from
overlay-proof align pages/ --out rulings.jsonl   # rulings from a plain-text transcription
```

`marks` lists every mark the OCR wrote (comma, stop, quotation marks, the hyphen sign) with
pictures of it from the scan, in `marks/marks.html`, and a table, `marks/marks.tsv`. Some OCR
models write marks their own way: Kraken's CATMuS writes ¬ for a line-end hyphen and two commas
for „. The overlay cannot catch these, since the ink is the same however the mark is typed.
Where the print's mark differs, put its form in the table's `write as` column, then give
`--marks marks/marks.tsv` to `learn`, `check` and `measure`. A space in `write as` is kept, and
you can add rows of your own with spaces in them (`,, ` written as ` „` moves the space). Only
lines still in the OCR's own reading are changed.

`learn` also writes `type.png`, a sheet of every letter it learned with the number of copies
it saw. Look at it before trusting the type. Letters seen fewer than five times are drawn but
not used to judge.

`check` writes `overlay/index.html` (one line per card; the "Show scan only" button switches
every line to the plain scan and back, and a click on a picture switches that line alone; a
yellow band marks each letter the type has no picture of, and the line's label names it) and `overlay/flags.tsv`. The page is one file, pictures and all, so you can send
it to someone who has never used the tool: they open it in a browser, correct lines by typing in
them, tick each page they have read through, and press "Save corrections", which gives them a
`corrections.jsonl` to send back. The page marks nothing, so that a person reading it is not
steered. Add `--show-flags` to list the program's own flags under each line.

`overlay-proof score PAGES --type type.npz --rulings corrections.jsonl` counts the program's
flags against what the person corrected: each place they changed is caught if a flag falls
near it, and any other flag on a line they ruled is false. Give it the same `--marks`,
`--columns` and `--scale` as the `check` that made the page, and make that page without `--rulings`: a ruling
counts only where the line still reads as it did on the page. Use pages the type was not learned
from, and the corrections of someone who read without `--show-flags`. Unlike `measure`, which
plants made-up errors, this scores the OCR's real ones.

`check --json` also says of each line whether it may be printed again from the learned type in
place of its scan (`by_line`: `remake`, yes or no, and `why`). It says yes only when nothing
speaks against the text. `words` says the same of each word of the line by itself, so that the sure
words can be printed again and the rest keep their scan. Both need a second OCR's reading of the same pages: `--second FILE`
for one scan, or `--second FOLDER` of NAME.xml, NAME.jsonl or NAME.txt. Add `--characters auto`
as well, or no line passes in a book without, say, accents: the tool then finds out from the pages
which characters the book prints, and lets a letter that looks like a rare one pass if it is close to its
own picture. To see what it found, or change it, run `overlay-proof characters
PAGES --type type.npz`, which writes a page of tick boxes. The rule, and how often it was wrong on
made-up books and on real scans, is in [docs/remake-rule.md](docs/remake-rule.md).

`overlay-proof demo DIR` runs `learn` and `check` on a made-up book in about half a minute.

## Check a transcription you already have

Someone else may have read the book for you: a person, a language model, another OCR. If they
gave you PAGE or ALTO XML, `check` takes it as it is. If they gave you plain text, `align`
turns it into rulings. Put one text file beside each scan with the same name (`p218.txt` beside
`p218.jpg`), or in a folder of its own, with one line of text for each printed line, in reading
order: the left column first, then the right (a head across both columns comes first, a foot
last). Blank lines are ignored.

```
overlay-proof align pages/ --columns 2 --out rulings.jsonl
overlay-proof check pages/ --columns 2 --rulings rulings.jsonl --type type.npz
```

`--text FILE` names the file for a single scan, and `--text FOLDER` a folder of NAME.txt files.
Give `align` the same `--columns` and `--marks` as `check`: the ids in the rulings depend on them.

`align` sorts the OCR's lines top to bottom in each column and matches the text's lines to
them in order. If the OCR found lines the text lacks (running heads, page numbers, stray marks),
it drops them one at a time, each time the one whose loss makes the rest fit best by text
similarity. A dropped line gets a ruling with empty text, so `check` leaves it off the overlay
and lists it in `flags.tsv` as "not set". If the text has lines the OCR did not find, those match nothing and
are listed. It never changes the text but to put it in NFC.

It prints the lines matched in each column, the lines dropped (with the OCR's reading), the text
lines left over, and each matched pair less than half alike, which is likely a wrong match: if
you see one, the lines slipped there, so look at the text near it. `--json` gives the same as
one JSON object. The match is by order and text only, so a transcription that merges or splits
lines will slip; correct the text file and run `align` again.

## How many pages to learn from

Give `learn` as many pages as you like. More pages help in three ways (figures for John of St.
Thomas are under "How well it works"):

- Common letters: five pages are enough. 74 pages caught 1,017 of 1,024 wrong letters; five
  caught 1,010.
- Rare letters: more pages help most here. A letter needs five copies before the check trusts
  it. The five pages had no 0, 4 or 8, and the five-page type caught 9 of 37 wrong digits
  against 37 of 37. `learn` names the letters it saw fewer than five times.
- False flags: 3.3 a column from 74 pages, 5.5 from five.

Pages chosen to hold the rare letters help more than pages added at random: many of the 74 were
chosen for rare capitals, digits and œ. Learning time grows with the number of pages; five took
about three minutes on a laptop.

The same holds for training the OCR model: most of what the trained model still got wrong was
the low quotation mark „, which its five pages hardly had.

## Starting from nothing

You do not need a good OCR model to begin. The type can be learned from a stock model's raw
reading, and the overlay then helps you correct it. Each round improves both the model and the
type.

1. Read five pages with a stock model (for Latin print, Kraken's CATMuS-Print). Choose pages
   that between them have every digit and capital.
2. Run `marks` on them and fill in the table: say how each mark the model writes its own way
   should be written. This is a style choice and takes a few minutes.
3. Learn the type from that raw reading, with `--marks`.
4. Correct the five pages on the overlay page. That gives you five pages of ground truth.
5. Train the OCR model further on those pages, and read the rest of the book again with it.
6. Learn the type again, from the corrected pages.
7. Check more pages, correct them, add them to the ground truth, and go round again.

Do not check a page with a type learned from that page's own uncorrected text: split the pages,
learn from one half and check the other. The overlay does not make the first pages perfect by
itself. It misses u/n and e/c, letters too rare to judge, and italics, so read those pages with
care.

Corrections go in a rulings file, one JSON line per corrected line:
`{"page": "p012", "id": "LINE ID", "text": "the line as printed"}`. Give `--rulings
rulings.jsonl` to `learn` and `check` to put them in place. The overlay page writes this file
for you ("Save corrections"); add what it gives to the end of your rulings file
(`cat corrections.jsonl >> rulings.jsonl`), since the last ruling for a line stands. You can
also write the file by hand, or have a coding agent write it (see "The easy way").
`overlay-proof text PAGES --rulings rulings.jsonl --out text` writes each page's transcription
as plain text, `text/NAME.txt`, one line of print per line, with the corrections put in.
`overlay-proof export PAGES --rulings rulings.jsonl --out gt` writes every line of pages you have read through as an image with its text beside it, the form Kraken's
trainer reads with `ketos train -f path`.

Lines the tool cannot set (a block of one or two lines, a line with no text) are listed in
`flags.tsv` as "not set", for a person to read on the scan.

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

**One round of the loop, same book.** The text of all seven pages was checked line by line in
another project: our transcription, a fine-tuned Kraken and Claude agreed on 676 lines, and a
person ruled 10 more. That text was the answer key.

Kraken, reading pages 103 and 115 line by line (¬ counted as a hyphen):

| model | letters wrong | lines with an error |
|---|---|---|
| CATMuS-Print Large, stock | 79 of 6,282 (1.3%) | 39 of 189 |
| the same, trained on the five corrected pages | 35 of 6,282 (0.6%) | 18 of 189 |

Training took six minutes on a laptop's processor. Most of what is left is the low quote „,
which the five pages hardly have.

The type learned from the corrected pages caught no more planted errors than the type learned
from raw Kraken (wrong letter 177 against 178 of 181, stop 117 of 118 each), and raised about as
many false flags (77 against 70). Raw OCR is good enough to learn the type from.

On the 27 lines stock Kraken got wrong, the type learned from the corrected pages flagged all 9
misread letters (*aque*, *pramissa*, *Iy* for *ly*, *I* for *1*, and gutter numbers read into
the line); the raw type missed *Iy*. It flagged none of the other 18: quote marks Kraken writes
its own way (two commas for „, a straight quote for ”) and spaces missing after «.
A marks table filled in from the pictures (six rows, and two more added by hand for spacing)
fixed 15 of these 18, leaving 12 wrong lines of 188, most of them misread letters.

**Other books, this tool.** Three English books, nothing checked by hand: each type learned
from five page sides read by stock Kraken (CATMuS-Print Large), its raw reading as the text,
and errors planted in two other page sides. And Bonitz again with this tool: type learned
from 44 columns, letters placed where the Bonitz Kraken model put them, the corrected text as
rulings, errors planted in four other columns. Planted errors caught, and flags on lines with
no planted error:

| book | wrong letter | stop for comma | dropped letter | added letter | wrong digit | false flags |
|---|---|---|---|---|---|---|
| Wallace (1992), black-and-white scan | 79 of 79 | 62 of 62 | 81 of 81 | 81 of 81 | 12 of 12 | 38 in 83 lines |
| Cherniss, English with Greek | 79 of 81 | 60 of 60 | 83 of 83 | 83 of 83 | 38 of 38 | 196 in 85 lines |
| Riezler (1940) | 78 of 78 | 58 of 58 | 76 of 78 | 78 of 78 | 2 of 5 | 14 in 80 lines |
| Bonitz | 111 of 111 | 223 of 237 | 214 of 231 | 246 of 246 | 222 of 222 | 104 in 250 lines |

The three English rows were measured again on 19 December, for the section "How well does it work?"
above, which gives the same figures.

The English "false" flags are on raw OCR, so some mark real misreadings: in Cherniss, Greek
that Kraken read as Latin letters. Before this version, Wallace had 60 false flags, Cherniss
196 and Bonitz 139, with the same catches (Cherniss 77 of 81 letters, 58 of 60 stops).
The change that lowered them: italic words get italic sorts, raised note numbers get raised
sorts, ink of another line on the same baseline (a page number beside a running head) is
not read as the line's own, and margin line numbers are taken out of the strip. A styled
sort learned from fewer than 20 samples is too blurry to judge by, so the check sets it as
its roman sort. That is why Cherniss, whose italic and raised numbers are few, does not
improve: its 196 flags are mostly Greek read as Latin.

## Limits

- Printed type only, one typeface at a time. Not handwriting.
- It misses letters that differ in a small part: u/n and e/c most often. In Bonitz, whose comma
  tails are faint, it missed 14 of 237 stops set for commas.
- Ink the OCR model left out of a line is flagged like any missing letter. Margin line
  numbers are taken out where three or more lines of a column have one at the same place;
  a lone number is not.
- Letterspaced words need the OCR model's own letter positions. Where the input has none
  (training files often have none), the tool spreads the letters across the word, and in a
  letterspaced word they fall out of step.
- A book in two scripts wants an OCR model that reads both. With a model for one, the overlay
  flags many words in the other.
- It does not check spaces, or marks that look the same in the ink but are written
  differently (two commas for „). The marks table handles the second.
- Italic words and raised note numbers have sorts of their own, found by slant and by how far
  the ink stands over the baseline. Small capitals and bold do not: they are learned as if they
  were roman. A book whose own letters slant (Bonitz's Greek) gets no italic sorts. A styled
  sort with fewer than 20 samples is checked as its roman sort, so errors in rare italic
  letters are judged as roman ones.
- Two columns only, cut at the clearest paper between 15% and 85% of the page's width. A page
  with a white channel inside a column as clear as the gutter can be cut in the wrong place.
- Line numbers in the gutter are taken off a line only where three or more stand one under
  another; a lone number stays in the text.
- In the marks table, where two rows could match, the one that starts first wins.
- ALTO positions must be in pixels.
- The text it learns from need not be checked: a stock model's raw reading taught as good a
  type as corrected text did (above). Learn from pages other than the ones you check.

## Tests

```
uv run --with pytest --with numpy --with pillow --no-project pytest tests -q
```

## Where it came from

The method was worked out on Bonitz's *Index Aristotelicus* and then used on John of St.
Thomas, both for [aristotle-reader](https://github.com/johnhboyer-sys/aristotle-reader). This
repository joins the two versions into one tool.

## License

MIT. See [LICENSE](LICENSE).
