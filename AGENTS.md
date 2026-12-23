# Instructions for a coding agent

The person who sent you here may not be a programmer. They have scans of a printed book and want
a checked transcription. You run every command. Ask them only what needs their eye, in plain
words, one question at a time, with the picture beside it. Never ask them to type a command.

Run every command with `--json` and read its output; progress goes to standard error.

## 1. Find out what they have

Look in their folder. You need page images (PNG, JPEG or TIFF), or a PDF to take them from.
Ask only what you cannot see:

- Do they already have a transcription? If so, in what form (ALTO or PAGE XML, plain text)?
  ALTO or PAGE XML goes beside each scan as its lines file. For plain text, put one `NAME.txt`
  beside each scan (one line per printed line: the whole left column, then the whole right),
  run `overlay-proof align PAGES --out rulings.jsonl --json`, and give `--rulings rulings.jsonl`
  to `check`. Give `align` and `check` the same `--columns` and `--marks`. Read its report: tell the person about any
  `low` or `unmatched` line, since the text and the scan slipped apart there.
- What language and script is the book?
- Which pages are the book's own text (not title pages, plates or indexes)?

Pages and lines files go in one working folder, each lines file beside its scan with the same
name: `p012.png` and `p012.xml`.

## 2. Install

The tool runs on Linux, Mac and Windows (Python 3.10 or later). On Windows, write
`.venv\Scripts\` where these commands say `.venv/bin/`.

Kraken's makers support Linux and Mac only. On Windows, run Kraken inside WSL (Windows'
own Linux: `wsl --install` in an administrator PowerShell, then restart) and the tool wherever
is easier: the files Kraken writes can be read from either side.

```
python3 -m venv .venv && .venv/bin/pip install "git+https://github.com/johnhboyer-sys/OCR-overlay-proof"
```

If `python3 -m venv` fails over `ensurepip` (Debian and Ubuntu leave it out), install
`python3-venv`, or make the environment with uv: `uv venv --seed .venv`.

If there is no transcription, also install Kraken in its own environment and fetch a model.
For Latin-script print, CATMuS-Print Large:

```
python3 -m venv .kraken && .kraken/bin/pip install "kraken>=7.3,<8"
curl -L -o catmus-print-large.mlmodel "https://zenodo.org/records/10592716/files/catmus-print-fondue-large.mlmodel?download=1"
```

(`kraken get 10.5281/zenodo.10592716` should do the same, but it was refused in one test.)
The commands here were tried with Kraken 7.3; its options have changed between major versions,
so keep to version 7 unless you check them.

## 3. Read the pages with Kraken (no transcription only)

```
.kraken/bin/kraken -a -i p012.png p012.xml segment -bl ocr -m catmus-print-large.mlmodel
```

Read five pages first, chosen between them to hold every digit and capital you can find. Set
aside two more pages for testing. If the book is printed in two columns, pass `--columns 2`
to every command below.

## 4. The marks table

```
overlay-proof marks LEARN_PAGES --out marks --json
```

For each mark in the output, open its `image` (the mark is boxed in red). Where the print's
mark differs from what the OCR typed (Kraken writes ¬ for a line-end hyphen and two commas for
„), propose the print's form. Show the person each picture you want to change, with your
proposal, and ask yes or no. Write what they approve into the `write as` column of
`marks/marks.tsv`. Give `--marks marks/marks.tsv` to every command after this.

## 5. Learn the type

```
overlay-proof learn LEARN_PAGES --type type.npz --marks marks/marks.tsv --json
```

Open `type.png` yourself. If a letter's picture is blurred or holds a piece of its neighbor,
say so to the person. Tell them which letters were seen fewer than five times (`rare`): the
check cannot judge those, so they should read them with care. Five pages take a few minutes.

## 6. Make the overlay

```
overlay-proof check PAGES --type type.npz --marks marks/marks.tsv --out overlay --json
```

Open `overlay/index.html` for the person, or tell them where it is. Tell them how to read it:
the scan is blue, the transcription is red, and where they agree the ink is dark; color shows a
difference. The "Show scan only" button at the top shows the plain scan; a click on a picture
switches that line alone. The page is one file they can also
send to someone else to read: that reader types corrections into the lines, ticks the pages
they read through, and presses "Save corrections" for a `corrections.jsonl` to send back.

Never check a page with a type learned from that same page's uncorrected text.

`check --json` also says of each line whether it may be printed again from the learned type
(`by_line`: `remake`), and the same of each word (`words`). On real pages use the words: almost no
whole line passes. Only if the person wants that, add `--characters auto` and `--second` with
another OCR's reading. Do not ask them which characters the book prints. If they want to see what
the tool took for granted, run `overlay-proof characters PAGES --type type.npz --out characters --json`
and open `characters/characters.html` for them; give the file it saves to `check --characters`.

## 7. Corrections

The person decides every reading. If they give you a `corrections.jsonl` saved from the
overlay page, add it to the end of `rulings.jsonl` (`cat corrections.jsonl >> rulings.jsonl`).
To see how well the flags did against what they corrected, run
`overlay-proof score PAGES --type type.npz --rulings corrections.jsonl --json` with the same
`--marks`, `--columns` and `--scale` as the `check` that made the page. Only a page made without
`--rulings` can be scored this way: a line whose text a ruling had changed counts as stale. Otherwise they will tell you corrections in chat ("p. 12, line 4:
æque, not aque"). You may point to a place (the flags are in `overlay/flags.tsv`) and say what
you see, but write a correction only when they approve it.
Write each as one line of `rulings.jsonl`, and give `--rulings rulings.jsonl` to `learn` and
`check` from then on:

```
{"page": "p012", "id": "LINE ID", "text": "the line as printed", "was": "the line as it read"}
```

`page` is the scan's name without its extension (with its folder in front if two scans share a
name); `id` is the line's id from `flags.tsv`. Lines listed in `flags.tsv` as "not set" could
not be overlaid: ask the person to read those on the scan.

## 8. Give them the corrected text

When they want the text, write it for them:

```
overlay-proof text PAGES --rulings rulings.jsonl --marks marks/marks.tsv --out text --json
```

Give it the same `--columns` as `check`. It writes `text/NAME.txt` for each scan: the
transcription as plain text, one line of print per line, in reading order, with every
correction put in. Tell them where it is. The lines files (`NAME.xml`) keep the OCR's own reading;
`rulings.jsonl` holds every correction, so keep it with them.

## 9. Train Kraken on the corrected pages (optional)

When five pages are fully read through (every line of them goes into training, ruled or not):

```
overlay-proof export CORRECTED_PAGES --rulings rulings.jsonl --marks marks/marks.tsv --out gt --json
.kraken/bin/ketos train -f path -i catmus-print-large.mlmodel --resize union -o model -q early --lag 5 --min-epochs 5 -B 8 -r 0.0001 --augment gt/*.png
```

On a laptop this took six minutes for 500 lines. Read the rest of the book again with the new
model (`model/best_*.safetensors`), learn the type again from the corrected pages, and go back
to step 6. On the test pages, compare the old and new model's readings with the person's
corrections and tell them how many letters each got wrong.

## Rules

- The person decides readings. You run commands, point to places, and propose.
- Keep their scans and text in their folder. Do not upload them anywhere.
- If a command fails, read its message, fix what you can, and tell them in one plain sentence
  what went wrong only if you cannot.
