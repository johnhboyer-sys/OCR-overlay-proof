# overlay-proof v0.1

Draft release notes. Not yet tagged or published.

## What it does

overlay-proof checks OCR text against the scan of a printed book. It learns the book's own type
from the scan, sets the OCR text in that type over the scan, and shows the result. Black means
the text and scan agree. Blue means ink only in the scan. Red means ink only in the text.

Its `check` command writes one web page, a single file with the pictures inside. A person who
does not program can open it, read down the lines, correct the text by typing, and save their
corrections.

It needs only Python 3.10 or later, numpy and Pillow. It runs on Linux, Mac and Windows.

## What is new

- **A review page for people who do not program.** Open it in a browser. A switch shows the
  plain scan. Each line has a box to type a fix in. Tick a page when you have read it through,
  and press "Save corrections" to get `corrections.jsonl`. A yellow band marks a letter the tool
  has not learned from the book, so a reader knows to check it by eye. The page does not mark
  the tool's own flags unless you ask (`--show-flags`), so they do not steer the reader.
- **`score`.** `overlay-proof score` counts the tool's flags against what a person corrected:
  how many real errors it caught, and how many flags fell on lines the person left alone. In
  one test a person read 83 lines of a page and corrected 5 errors. The tool had flagged 4 of
  them, and raised 32 flags on the 78 lines that were right.
- **Italic and raised letters are judged.** Italic words and raised note numbers get sorts of
  their own, found by slant and by height over the baseline. Before, they were learned as
  roman letters and caused false flags.
- **Fewer false flags.** Ink from another line on the same baseline, and margin line numbers,
  no longer count as part of the line.
- **Tests on Linux, Mac and Windows**, with Python 3.10 and 3.12, run on every change.
- **A made-up book to try it on:** `overlay-proof demo DIR` makes one, learns its type and
  writes a review page in about half a minute.

## Results

On pages the type was not learned from, with one error planted at a time in lines known to be
right, the check flagged every planted wrong letter, stop for comma, added letter and dropped
letter in Wallace; all but 2 wrong letters in Cherniss; and all but 2 dropped letters and
3 digits in Riezler. The README has the full table for each kind of error.

## Known limits

- **One typeface per book.** Printed type only. Not handwriting.
- **Rare letters are drawn but not judged.** A letter the tool has seen fewer than five times
  is drawn in the overlay, but the check does not rely on it. `learn` lists them.
- **Italic capitals seen fewer than 20 times are judged as roman.** An error in a rare italic
  letter is judged against the roman one.
- Small capitals and bold are learned as if they were roman.
- It misses letters that differ in a small part (u and n, e and c most often).
- Spaces are not checked.
- Two columns at most per page.

More are listed under "Limits" in the README.
