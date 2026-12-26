# Промо кошница – public website (PWA)

Compares weekly promotions from Kaufland and Lidl (Fantastico: parser to be added) and finds the cheapest
way to buy the user's favourite products. Works in any browser; on iPhone/Android it can be installed
to the home screen ("Add to Home Screen") and works offline with the last downloaded data.

## Folder structure
| Path | What it is |
|---|---|
| `docs/` | The website (this folder is published) – `index.html`, `manifest.webmanifest`, `sw.js`, `icons/` |
| `docs/data/offers.json` | Offer data the website loads (generated – don't edit by hand) |
| `brochures/` | Drop this week's brochure PDFs here |
| `scripts/` | `kaufland_parser.py`, `lidl_parser.py`, `build_data.py` |
| `.github/workflows/update-offers.yml` | Rebuilds `offers.json` automatically when PDFs change |

## Publish on GitHub Pages (one-time setup, ~15 min)
1. Create a free account at github.com and click **New repository** → name e.g. `promo-koshnica` → **Public** → Create.
2. On the new repository page click **uploading an existing file**, drag in **all contents of this folder**
   (incl. the hidden `.github` folder – if your file browser hides it, use GitHub Desktop or `git push`) → **Commit changes**.
3. **Settings → Pages** → Source: *Deploy from a branch* → Branch: `main`, folder: `/docs` → **Save**.
4. **Settings → Actions → General** → Workflow permissions: **Read and write permissions** → Save.
5. After 1–2 minutes the site is live at `https://<your-user>.github.io/promo-koshnica/`.
   Custom domain (e.g. promokoshnica.bg): buy the domain, then Settings → Pages → Custom domain.

## Weekly update (≈2 minutes)
1. Download the new Kaufland and Lidl brochure PDFs.
2. In the repository open `brochures/` → **Add file → Upload files** → upload the new PDFs and
   delete last week's (open each old file → ⋯ → Delete file).
3. The **Update offers** action (Actions tab) runs automatically, regenerates `docs/data/offers.json`,
   and the site refreshes. Expired offers are hidden automatically by the website.

Tip: keep the Kaufland file name as downloaded (`Kaufland-DD-MM-YYYY-DD-MM-YYYY-00.pdf`) – the dates are read from it.

## Run locally
```
pip install pdfplumber
python scripts/build_data.py          # parses brochures/*.pdf -> docs/data/offers.json
cd docs && python -m http.server 8000 # open http://localhost:8000
```
(Opening `index.html` directly from disk won't load the data – browsers block it; use the local server.)

## Before going fully public
- Confirm with Kaufland / Lidl / Fantastico (or a data aggregator) that you may republish their offer data.
- Add a short "Prices are indicative – check in store" disclaimer and a contact/imprint page.
