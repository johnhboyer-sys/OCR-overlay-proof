# overlay.johnhboyer.com

The product page for the tool, served by Cloudflare as static files (`wrangler.jsonc`).

- `public/index.html`: the page. `public/img/`: pictures cut from the overlay (copies of `docs/`).
- `public/guide.html`: the step-by-step guide for people who don't code.
- `public/demo/*.html`: whole review pages, kept out of git because they are large (Bonitz
  p. 218 is about 9 MB) and `pip install` from GitHub downloads the whole history. Build each
  with `overlay-proof check` and copy `overlay/index.html` here:
  - `bonitz-218.html`: Bonitz's *Index Aristotelicus* p. 218 as a language model (GPT-6-Astra)
    read it; Kraken lines with the Bonitz model, the model's text as rulings, type learned from
    44 other Bonitz columns, running heads given empty text.
  - `jowett.html`, `cicero.html`: Kraken's reading (stock print model) of Jowett p. ccii and
    Cicero p. 52, type learned from five other pages of each.
  - `cicero-tesseract.html`, `fischer.html`: the same with Tesseract 5.3.4 (lat+grc+deu;
    Fraktur for Fischer p. 38).

Deploy from this folder, with wrangler signed in to the account that holds johnhboyer.com:

    CLOUDFLARE_ACCOUNT_ID=6ff75c6d6c06d1092df2c7efd42077ba npx wrangler deploy
