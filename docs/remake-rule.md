# When a line may be remade

`check.remake` says of one line whether it may be printed again from the learned type in place of
its scan. It answers yes or no, with every reason for a no. `check --json` gives the same for each
line as `by_line`: `remake` and `why`. A second OCR's reading goes in with `--second`.

**In short.** Ask it word by word (`words`), with `--characters auto`. On five real books it had not
seen, it called no wrong word safe, and it passed 46% of the words the OCR had read right. The more
worn a word is, the less often it passes. Whole lines hardly ever pass: 1% on the same books.

## The rule

A line is safe only if all of these hold. Each reason starts with the word in brackets.

1. The check has no flag on the line but `worn`. (`flag`)
2. Every look-alike of every letter was learned from at least 10 copies, and so was the letter.
   (`look-alike`)
   - A learned picture that is only bits does not count, however many copies it had.
   - A line is refused if one of its own letters was learned with a piece of another letter beside
     it, for it would be printed so. (`picture`)
   - A character that is not in the table has no known look-alikes, so its line is refused. This
     holds for `/`, `«`, `„`, Greek, and all raised note numbers.
   - With `--characters`, see below, some look-alikes need not be learned.
3. Each letter beats each look-alike on the line's own ink. (`margin`)
   - The measure is how much of the ink each one's picture accounts for, at the inking that suits
     it best. A pale or heavy letter is not held against its shape.
   - Blank paper counts as a look-alike of every mark. If ink that no letter accounts for could be
     a mark, the line is refused.
   - `rn` is always refused, since a worn `m` can win as `rn`. So is `I`, since a smeared `l` can win
     as `I` (`UNSETTLED`).
   - Every letter must be close to its own picture (`ODD`), whatever it is up against. (`picture`)
4. A second OCR reads the line the same, after NFC and with spacing evened out. With no second
   reading the line is not safe. `need_second=False` leaves this condition out. (`second reading`)

The table is `LOOKALIKES` in `overlay_proof/check.py`. It holds all the forms asked for and more:
every digit against every other, small letters against capitals of the same shape, and pairs such as
`in` and `m`, `li` and `h`. It works both ways, 628 pairs in all.

## Characters the book does not print

Most books never print `|`, the long s or every accent, so those can never be learned, and by
condition 2 alone no line would pass. `check --characters auto` deals with this without asking anyone.

- The characters come in sets: French, German, long s, square brackets and so on (`SETS` in
  `overlay_proof/characters.py`). One that stands 10 times or more on the pages, or in the learned
  type, is common in the book and must be learned as before.
- Any other character of the sets need not be learned. In its place, each letter that could be one
  must be close to its own learned picture (`ODD`). Where the other would have ink above or below
  the letter, as an accent does, that space must also be bare (`STANDS`). An OCR's silence proves nothing, since it can
  read `[` as `I`, but a `[` is unlike the picture of an `I`.
- Digits, capitals, `q x y z` and marks such as `!` are treated the same way where they were not
  learned well (`ORDINARY`). This loosens condition 2, and only with `--characters`.
- The common small letters, `I`, the period, the comma and the hyphen must always be learned
  (`LEARNED`). On worn print a `c` can be as close to an `e` as an `e` is.

## Word by word

`check.remake_words` asks the same of each word by itself, and `check --json` gives it as `words`. The
words it is sure of can be printed again, and the rest of the line keeps its scan. Two things differ:

- A reason counts only against the word whose letters it touches. A flag about a place between two
  letters counts against the words on both sides.
- The paper beside the word must hold no ink that no letter accounts for (`STRAY`). Without this, a
  `with` that the text gives as `wit` would pass, since what is left of it matches.
- The word must have space on both sides (`GAP`). Without it, the next word may have been set on the
  ink of the lost letter.

`overlay-proof characters` writes a page of tick boxes, already filled in, with a button for each
language and pictures of the oddest letters on the pages. Nobody has to open it. If a person ticks a
set, its common characters must be learned, or all of them if none is common. The file it saves goes
to `check --characters`.

## Settings

| Setting | Value | Meaning |
|---|---|---|
| `ENOUGH` | 10 | copies a sort must be learned from |
| `BEATS` | 2 | ink by which a letter must beat a look-alike |
| `SHARE` | .4 | the same lead, as a share of what a clean print of the letter gives |
| `BLANK` | .5 | share of a mark's ink that counts as a mark left out |
| `ODD` | .32 | how far a letter may be from its own picture |
| `STANDS` | .25 | the same, only above and below the letter, where that look-alike would have ink |
| `STRAY` | .1 | ink beside a word that no letter accounts for, as a share of a usual letter's |
| `GAP` | 4 | pixels of space a word needs on both sides |

`ODD`, `STANDS`, `STRAY` and `GAP` were set on four real books. **The measurements on made-up books
below were made before that, with `ODD` .42 and `STANDS` .2. Those with the new limits are under
"Real scans".**

The old values were fixed on six made-up setting books. On those, every `ODD` tried from .34 to .50 let no
foreign character through and passed the same 33 good lines; at .54 one got through. `STANDS` at .15
passes 10 of those lines, and from .25 up it passes 35 or 36.

The others were set on nine books. `SHARE` was .3 until this was found: on 14 books with no foreign
characters, 129 look-alike errors had no flag, and in three of them the wrong letter still beat the
printed one. All three were `rn` for a printed `m`, at shares of .32, .32 and .78. Another letter
stopped each line. So `SHARE` went up to .4, and `rn` is refused outright. On the nine setting books
this passes 28 of 72 plain clean lines, not 38.

## The measurement

`python tools/measure_remake.py --work DIR` runs it, in about an hour on four cores.

- **Books.** Each is one typeface at one wear, with its own type learned from four pages. The faces
  are Liberation Serif, DejaVu Serif and FreeSerif. FreeSerif Bold is only in the test books.
- **Wear.** Clean, worn, or badly worn: more blur and noise, with broken and thickened strokes.
- **Errors.** One to a line, on short lines, so that fewer other letters can stop the line. They are
  every kind in `KINDS`, and each of the 628 pairs once a book where the page prints it. I added
  three kinds: a mark left out, a mark put in, and a letter changed for any other.

### Wrong lines called safe, twelve test books

"No second reading" is also the result where both readings share the error, since condition 4 then
passes. The bound is the one-sided 95% upper bound.

| Lines with a planted error | Called safe | Upper bound |
|---|---|---|
| `KINDS` and look-alike pairs | 0 of 10,499 | 0.03% |
| of these, `KINDS` | 0 of 3,177 | 0.09% |
| of these, look-alike pairs | 0 of 7,322 | 0.04% |
| of these, in lines that were safe before the error | 0 of 771 | 0.39% |
| of these, with no flag from the check | 0 of 143 | 2.07% |
| the three kinds added | 0 of 1,013 | 0.30% |

With a second reading that has the print right, the number is 0 by the rule itself: the reading
differs from the text.

The 0.03% looks better than it is. Most of those lines have a flag, or stand on worn pages where
nothing passes. The rows for lines that were safe before, and for lines with no flag, are the fairer
ones. The bounds also treat the lines as independent, though they come from twelve books in four faces.

### Good lines called safe

These are whole lines with no error, with no second reading asked for.

| Lines | Clean | Worn | Badly worn |
|---|---|---|---|
| Plain text | 21 of 96 (22%) | 0 of 96 | 0 of 96 |
| Plain text, no flag but `worn` (condition 1 alone) | 67 of 96 | 37 of 96 | 6 of 96 |
| Half the letters rare ones | 1 of 96 | 0 of 96 | 0 of 96 |
| Plain text, `\|` and the long s never learned | 0 of 96 | 0 of 96 | 0 of 96 |

- 16 of the 21 are in DejaVu Serif. The other three faces give 5 of 72 between them.
- The figure moves a lot from book to book: the two earlier rounds gave 37 and 46 of 96, with `SHARE` at .3.
- These books were judged again with `SHARE` at .4 from what was kept of each line.
- A second reading costs more. If it misreads 18 lines of 189, as the trained Kraken in the README
  does, about 10% of the lines that pass are lost: 6.6% of all plain lines pass, not 7.3%. This is
  worked out from that rate, not measured.
- The commonest letters that fail the margin on good lines are `m` against `rn`, `i` against `í` and
  `ì`, and a comma against a period.

### Proof that the measure can fail

| Left out | Wrong lines called safe |
|---|---|
| Condition 3 | 97 of 10,499 |
| Condition 2, where the printed letter was never learned | 20 of 7,322 (0 with it on) |

### Books with no foreign characters, `--characters auto`

These are eight more test books, in the same four faces, clean and worn. Their types were learned
from pages with none of the characters in the sets. Some pages then print one such character on each
line, and the text has a plain look-alike in its place.

| Lines with an error, no second reading | Called safe | Upper bound |
|---|---|---|
| `KINDS` and look-alike pairs | 0 of 3,835 | 0.08% |
| of these, in lines that were safe before the error | 0 of 908 | 0.33% |
| the three kinds added | 0 of 1,057 | 0.28% |
| a foreign character read as a plain one | 0 of 688 | 0.43% |
| of these, with no flag from the check | 0 of 276 | 1.08% |

With `ODD` and `STANDS` left out, 103 of the 688 get through.

| Good lines called safe | Clean | Worn |
|---|---|---|
| Plain text | 39 of 96 (41%) | 0 of 96 |
| Half the letters rare ones | 21 of 96 | 0 of 96 |
| Either, without `--characters` | 0 of 192 | 0 of 192 |

By face, of 24 plain clean lines: FreeSerif Bold 16, DejaVu Serif 14, FreeSerif 5, Liberation Serif 4.

These books were run a second time when `SHARE` was raised, which can only refuse more lines.
Two rounds came before them, each on other books:

- **First round:** 0 of 688 foreign characters passed. A later look at setting and test books showed
  that `ODD` alone would trust 8 of 404 worn accents that had no flag. Other letters stopped those
  lines. Its FreeSerif figure was also wrong. The script had enlarged pages of one book by two
  amounts, which the command `learn` does not do.
- **Second round:** accents were looked for only above and below the letter. 1 of 688 passed, an `í`
  in worn bold print read as `i`. The dot of the learned `i` had run into its stem, so the space beside
  the dot was not looked at. Now both tests must pass.

### Two earlier rounds

The first twelve test books also had two rounds before them. Each showed a fault, so the code was changed
and new books were made. The settings stayed the same from the first round to the last.

| Round | `KINDS` and pairs | Kinds added | What it showed |
|---|---|---|---|
| 1 | 0 of 10,479 | 0 of 1,043 | `[` set for a printed `]` won easily, as the right one was tried a few pixels off. Other letters stopped those lines. |
| 2 | 0 of 10,554 | 2 of 1,008 | Two broken dashes were left out unseen. An `A` learned from 14 copies was only bits. |
| 3 | 0 of 10,499 | 0 of 1,013 | The numbers above. |

Of six rounds in all, four showed a fault, so a new one might too.

## Real scans

Nine books from archive.org were used, with the archive's own OCR. The true text is Wikisource's
proofread text, laid on the OCR's lines. The type of each was learned from 8 pages with their true
text. No second reading was asked for, and `--characters auto` was on.

**Four setting books** (1761, 1857, 1870 in Latin, 1898). With the old limits no wrong word passed on
them, but no whole line did either, and only 17% of the words read right. `ODD`, `STANDS`, `STRAY` and `GAP`
were then set on them. Most of the gain came from the rare characters: they no longer have to be
learned if the letter is close to its own picture (`ORDINARY`).

**Five test books** (1792 with the long s, 1830, 1866, 1889, 1912), 10 pages each:

| Words with an error | Called safe | 95% upper bound |
|---|---|---|
| Read wrong by the OCR | 0 of 716 | 0.42% |
| Planted: `KINDS`, look-alike pairs, the kinds added | 0 of 7,309 | 0.04% |
| Planted: a rare letter, taken as never learned, read as a common one | 0 of 1,745 | 0.17% |

| Read right by the OCR | Called safe |
|---|---|
| Words | 5,018 of 10,923 (46%) |
| Whole lines | 9 of 778 (1%) |

- **By book:** 1912 70%, 1866 57%, 1889 35%, 1792 20%, 1830 19%.
- **By wear:** of the fifth of the words closest to the learned type 64% pass, of the fifth furthest
  from it 30%, and of the worst tenth 16%. This is from two pages of each book.
- **By length:** half or more of the words of up to three letters pass, and about a quarter of those
  of seven or more.
- A word with only a space lost or added is not counted as wrong. 27 of 815 of those passed.

Three things were put right after this test was first run:

- `I` was moved to the letters that must be learned. With `I` taken as never learned, an `l` standing
  alone had passed for it twice. The change can only refuse more. The one book where it matters was
  judged again, and the tries with `I` taken as never learned (165) are left out above.
- Ten words counted as wrong were right. The true text lacked dots that are printed, and had one slip
  of its own. Each was looked at on the scan, and the true text was corrected.
- In the 1792 book the proofread text has `s` for the long s. It was put back by the rules of the
  time and checked against the OCR and, where they differed, the scan.

Lines whose OCR could not be matched to the true text were left out, so the worst OCR is not
in these numbers. The scripts for this test are not in the repository.

**The made-up books again.** The eight books under "Books with no foreign characters" were judged
again word by word, with the new limits. They are no fresh test: a first try let four wrong words
through, and the rule was changed for them.

| | Clean | Worn |
|---|---|---|
| Good words called safe, plain text | 783 of 877 (89%) | 182 of 898 (20%) |
| Good lines called safe, plain text | 41 of 96 | 0 of 96 |
| Words with an error called safe | 0 of 2,779 | 1 of 2,801 |

The one is a word whose faint full stop the text had lost. The stop stands beside the word, where the
scan is kept, so it would still be on the page.

## What is not proved

- **John's own pages.** The check on them waits for his own machine. The nine books above are
  good scans of ordinary print.
- **Worn print.** In 2 of the 116 look-alike errors with no flag, the wrong letter still beat the
  printed one, both on worn pages. Something else stopped the line. A broken `I` can look just like
  an `i`. The rule is safe on worn pages because it refuses nearly all of them.
- **Italics and small capitals.** None were in the made-up books, and none were counted apart in the
  real ones.
- **Spaces.** Conditions 1 to 3 do not see a space lost or added. Only the second reading does.
- **An error both readings share** is stopped only by conditions 1 to 3.
- **The faces.** Liberation Serif and FreeSerif are both like Times.
- **Review.** A model of another family still has to review the rule and this measurement.
