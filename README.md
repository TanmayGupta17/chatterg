# ChatterG

**Live:** https://chatterg.vercel.app

A facts-only mutual fund FAQ. Ask about a term or a scheme and get a short answer with one official source and the date
that source was last updated. It gives no advice, rankings or return figures.

**Coverage:** general mutual fund terms, plus four PPFAS schemes: Parag Parikh Flexi Cap, ELSS Tax Saver, Conservative
Hybrid and Liquid. The 21 sources are pages and documents from AMFI, SEBI and PPFAS.

## How it works

```
question -> personal data? -> reject, nothing saved
         -> asks for advice? -> polite decline + AMFI guide
         -> ChromaDB finds the passage (scheme and topic must match)
              found     -> answer + source + date
              not found -> "I won't guess"
         -> result saved -> /q/<id> reopens it
```

- **Answers are source text.** Each passage in `data/sources.json` is at most three sentences and lists the exact words
  in the official document that support it. No language model is needed, so there is no key and no cost.
- **Search** uses ChromaDB with a small embedding model (all-MiniLM-L6-v2, quantised, Apache-2.0) stored in `data/model`.
- **Saved results** go to a private Vercel Blob store when hosted, or to `var/results.db` on your computer.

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
3. `python scripts/build_index.py` rebuilds the database and the search index.
4. Run the tests, commit and deploy.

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

## Optional: let a language model phrase the answers

Set `LLM_BASE_URL`, `LLM_API_KEY` and `LLM_MODEL` for any OpenAI-compatible service. A reply is used only if it is short,
contains exactly the numbers in the source passage and gives no advice. Otherwise the source text is shown. This sends
users' questions to that service, after the personal-data check.
