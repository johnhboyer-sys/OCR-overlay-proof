# When a line may be remade

`check.remake` says of one line whether it may be printed again from the learned type in place of
its scan. It answers yes or no, with every reason for a no. `check --json` gives the same for each
line as `by_line`: `remake` and `why`. A second OCR's reading goes in with `--second`.

**In short.** On twelve made-up books the rule called none of 10,499 lines with a planted error
safe. It also refused most good lines: it passed 22 of 96 plain lines in clean books, and none in
worn ones. Where a book never prints `|` or the long s, it passes no line at all. As it stands it
is strict enough to trust on pages like these, and of little use for most real books. No real page
has been tried with it.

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
3. Each letter beats each look-alike on the line's own ink. (`margin`)
   - The measure is how much of the ink each one's picture accounts for, at the inking that suits
     it best. A pale or heavy letter is not held against its shape.
   - Blank paper counts as a look-alike of every mark. If ink that no letter accounts for could be
     a mark, the line is refused.
4. A second OCR reads the line the same, after NFC and with spacing evened out. With no second
   reading the line is not safe. `need_second=False` leaves this condition out. (`second reading`)

The table is `LOOKALIKES` in `overlay_proof/check.py`. It holds all the forms asked for and more:
every digit against every other, small letters against capitals of the same shape, and pairs such as
`in` and `m`, `li` and `h`. It works both ways, 628 pairs in all.

## Settings

| Setting | Value | Meaning |
|---|---|---|
| `ENOUGH` | 10 | copies a sort must be learned from |
| `BEATS` | 2 | ink by which a letter must beat a look-alike |
| `SHARE` | .3 | the same lead, as a share of what a clean print of the letter gives |
| `BLANK` | .5 | share of a mark's ink that counts as a mark left out |

They were set on nine books and confirmed on the test books of the two earlier rounds below.
On those nine, the lowest `SHARE` that stopped every wrong line lay between .25 and .3 (`l` printed,
`1` in the text, FreeSerif). At .25 one wrong line passed. At .4 about a quarter fewer good lines
pass; at .6 almost none do.

## The measurement

`python tools/measure_remake.py --work DIR` runs it, in about 45 minutes on four cores.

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
| of these, in lines that were safe before the error | 0 of 985 | 0.30% |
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
| Plain text | 22 of 96 (23%) | 0 of 96 | 0 of 96 |
| Plain text, no flag but `worn` (condition 1 alone) | 67 of 96 | 37 of 96 | 6 of 96 |
| Half the letters rare ones | 8 of 96 | 0 of 96 | 0 of 96 |
| Plain text, `\|` and the long s never learned | 0 of 96 | 0 of 96 | 0 of 96 |

- 16 of the 22 are in DejaVu Serif. The other three faces give 1, 3 and 2 of 24.
- The figure moves a lot from book to book: the two earlier rounds gave 37 and 46 of 96.
- A second reading costs more. If it misreads 18 lines of 189, as the trained Kraken in the README
  does, about 10% of the lines that pass are lost: 6.9% of all plain lines pass, not 7.6%. This is
  worked out from that rate, not measured.
- The commonest letters that fail the margin on good lines are `m` against `rn`, `i` against `í` and
  `ì`, and a comma against a period.

### Proof that the measure can fail

| Left out | Wrong lines called safe |
|---|---|
| Condition 3 | 97 of 10,499 |
| Condition 2, where the printed letter was never learned | 31 of 7,322 (0 with it on) |

### Two earlier rounds

There were two rounds of test books before this one. Each showed a fault, so the code was changed
and new books were made. The settings stayed the same from the first round to the last.

| Round | `KINDS` and pairs | Kinds added | What it showed |
|---|---|---|---|
| 1 | 0 of 10,479 | 0 of 1,043 | `[` set for a printed `]` won easily, as the right one was tried a few pixels off. Other letters stopped those lines. |
| 2 | 0 of 10,554 | 2 of 1,008 | Two broken dashes were left out unseen. An `A` learned from 14 copies was only bits. |
| 3 | 0 of 10,499 | 0 of 1,013 | The numbers above. |

Two rounds in three found a new fault, so a fourth might too.

## What is not proved

- **A real page.** The check on John's real pages waits for his own machine. Made-up books have
  one size of type, straight lines and even paper.
- **Worn print.** In 3 of the 116 look-alike errors with no flag, the wrong letter still beat the
  printed one, all on worn pages. Something else stopped the line. A broken `I` can look just like
  an `i`. The rule is safe on worn pages because it refuses nearly all of them.
- **Italics and small capitals.** None were in the test books.
- **Spaces.** Conditions 1 to 3 do not see a space lost or added. Only the second reading does.
- **An error both readings share** is stopped only by conditions 1 to 3.
- **The faces.** Liberation Serif and FreeSerif are both like Times.
- **Review.** A model of another family still has to review the rule and this measurement.

## For John to decide

Most books never print `|`, the long s or every accented letter, so the rule refuses all their lines.
One way out is to let a person name the forms a book never prints, and leave those out of the
table for that book. A form named by mistake would then be a look-alike that nothing checks. This is not built.
