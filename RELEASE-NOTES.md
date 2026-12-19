# overlay-proof v0.1

Released 2026-12-19. Examples and a guide for people who don't code: https://overlay.johnhboyer.com

## What it does

overlay-proof checks an OCR transcription against the scan of a printed book. It learns the
book's own type from the scan, sets the transcription in that type over the scan, and shows the
result. Black means the transcription and scan agree. Blue means ink only in the scan. Red means
ink only in the transcription.

Its `check` command writes one web page, a single file with the pictures inside. A person who
does not program can open it, read down the lines, correct the transcription by typing, and save their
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
- **Try it with nothing to install:** a notebook for Google Colab or Kaggle reads your scans
  with Kraken, learns the type and gives you the review page.
- **`align`.** Have only a plain-text transcription? `overlay-proof align` matches its lines to
  the OCR's lines and writes them as rulings, so the check runs on your text.
- **Tested on more books:** Bonitz (Greek and Latin) as a language model read it; Jowett
  (English), Cicero (Latin, Greek, German) and Fischer (German in Fraktur), each read by both
  Kraken and Tesseract.
- **Clearer pictures:** full red and blue; yellow bands that cover the whole unlearned letter;
  notes in smaller type set at their own size; headwords set out past the column's edge.
- **Several proofreaders:** their corrections files can be joined; a line one of them left as
  it was does not undo another's fix. A `--rulings` file that is not there is an error.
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
