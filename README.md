# ChatterG

**Live:** https://chatterg.vercel.app

A facts-only mutual fund FAQ. Ask about a term or a scheme and get a short answer with one official source and the date
that source was last updated. It gives no advice, rankings or return figures.

**Coverage:** general mutual fund terms, plus four PPFAS schemes: Parag Parikh Flexi Cap, ELSS Tax Saver, Conservative
Hybrid and Liquid. The 21 sources are pages and documents from AMFI, SEBI and PPFAS.

## How it works

```
question -> personal data? -> reject; nothing saved or sent anywhere
         -> asks for advice, returns or an unknown fund? -> decline / "I won't guess"
         -> ChromaDB finds checked facts + chunks of the full documents
         -> Gemini answers from one passage and must quote it
         -> app checks the quote and every number -> not supported? not shown
         -> result saved -> /q/<id> reopens it
```

- **Two kinds of passage.** `data/sources.json` holds 64 key facts checked by hand. `data/chunks.json` holds about 390
  chunks split automatically from the full documents: up to 150 words, whole sentences, 30 words of overlap, split at
  question headings. Performance tables, address lists and blank forms are left out.
- **Scheme figures are never reworded.** If the best passage is a checked fact about a scheme, it is shown as it is.
- **Without an LLM key** the app still works, but answers only from the checked facts.
- **Search** uses ChromaDB with a small embedding model (all-MiniLM-L6-v2, quantised, Apache-2.0) stored in `data/model`.
- **Saved results** go to a private Vercel Blob store when hosted, or to `var/results.db` on your computer.

The checks catch invented quotes and figures. They can't catch every misreading, so the source link stays on every answer.

The data model is in [docs/data-model.md](docs/data-model.md).

## Run it locally

Use Python 3.12.

```
pip install -r requirements-dev.txt
uvicorn app:app --reload
```

Tests: `python -m pytest`

## Update the sources

1. In `data/sources.json`, **add** a new entry with the same title and the new `lastUpdatedOn`. Don't edit or delete the
   old entry, because saved links still use it.
2. `python scripts/verify_sources.py` checks the current version of every source against the live document.
3. `python scripts/chunk_sources.py` chunks any source version that has no chunks yet.
4. `python scripts/build_index.py` rebuilds the database and the search index.
5. Run the tests, commit and deploy.

The PPFAS factsheet, one-pagers and scheme information documents change often (the factsheet monthly), so check them
each month. If a source states no date, the server's Last-Modified date or the date it was fetched is used, and
`dateBasis` records which.

Expense figures are **base expense ratios**, as published in the factsheet. The total expense ratio is on the PPFAS website.

## Deploy

Hosted on Vercel's free Hobby plan (personal, non-commercial use).

```
vercel link
vercel blob create-store chatterg-results --access private --region bom1
vercel deploy --prod
```

## Language model

Create a free Gemini key at https://aistudio.google.com/apikey, then add it and deploy again:

```
vercel env add GEMINI_API_KEY production
vercel deploy --prod
```

The default model is `gemini-3.5-flash-lite`; set `LLM_MODEL` to change it. For another OpenAI-compatible service, set
`LLM_BASE_URL`, `LLM_API_KEY` and `LLM_MODEL` instead.

On Gemini's free tier, Google may use questions to improve its products and people there may read them, so the page says
so. Its terms require users to be 18 or over, and require the paid tier if the app is offered in the EEA, Switzerland or
the UK. When the free limit is reached, checked facts still work and other questions show a "try again later" message.
