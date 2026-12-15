# P5 — FinTrade dataset provenance

**Status:** dataset-level provenance note, 2026-12-14. Not a leakage finding. It explains why P5 stays unauditable at run level even though the paper says the datasets are released.

## What the paper claims

> "All datasets, results, and codes are released for the research community" — P5, Introduction, footnote 1 (`https://github.com/The-FinAI/PIXIU`).

FinTrade is described as "10 stocks over one year", 3,384 samples, MIT-licensed, with CR/SR/DV/AV/MD metrics (§2.3, Table 2).

## What is actually public

The PIXIU repository links `FinMem-LLM-StockTrading` as a submodule. Its `data-pipeline/README.md` states:

- News comes from **Refinitiv Real-Time News**, labelled "**Private Dataset**", mainly Reuters articles.
- SEC filings require an **SEC API key** (`sec-api.io`).
- News can also come from the **Alpaca News API**, which requires a key.
- The public sample is `Fake-Sample-Data.zip`; the README says the toy data "**does not** contain real stock data" and is "utilized solely as a test case to demonstrate the functionality of our data pipeline".

The generic `financial-evaluation` submodule contains no FinTrade files. No HuggingFace or DOI release of the actual 10-stock panel was found in the read text or the linked repositories.

## Consequence

| Layer | Status |
|---|---|
| Code | Public (pipeline scripts) |
| Sample data | Public, explicitly fake |
| Price data | Downloadable from Yahoo Finance by the pipeline |
| News data | **Private** (Refinitiv), or keyed (Alpaca) |
| Filing data | Keyed (SEC API) |
| Exact FinTrade panel | Not found |

A third party can run the pipeline on their own inputs, but cannot rebuild **the paper's** 10-stock context. That is a data-availability limit, not a defect and not a leakage finding. This is a search of the public links in the read text, not a claim that no release exists anywhere.

## Effect on the score

None. D6 remains 1: code plus a fake sample, not the actual inputs. P5 remains **unauditable at run level (2/14)** because D1 = D2 = 0; the provenance note reinforces the reason rather than changing the band.

## What would change it

1. A public release of the actual 10-stock price/news/filing files, with dates.
2. A DOI or HuggingFace dataset card that identifies the FinTrade panel.
3. An authors' data-availability statement saying where the panel is archived.

## Sources

- `https://github.com/The-FinAI/PIXIU` (retrieved 2026-12-14)
- `https://github.com/pipiku915/FinMem-LLM-StockTrading` → `data-pipeline/README.md` (retrieved 2026-12-14)
- P5 arXiv `2402.12659v2`, §2.3 and Table 2
