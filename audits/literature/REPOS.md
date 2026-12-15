# Code and artifact availability

**Status:** repository search, 2026-12-14. It complements [`ACCESS.md`](ACCESS.md), which covers the **data** inputs; this file covers the **code and artifact** path. A repository found by search is not the same as a repository the paper cites. No leakage finding.

| Paper | Official code | Data / artifacts | Cited in the paper? | D6 |
|---|---|---|---|---|
| P1 Chrono LLMs | Mendeley `10.17632/s6yt64mrwb.2` — CC BY 4.0, 1,520 files: code, derived series, synthetic stand-ins, model checkpoints | Derived series and synthetic stand-ins; raw Dow Jones/CRSP not redistributed; models at `huggingface.co/manelalab` | Yes (Crossref supplement) | 2 |
| P2 MarketSenseAI | No public code repository found; MarketSenseAI is a commercial product (`marketsense-ai.com`) | EDGAR, macro reports, prices; transcripts and vendor news keyed | No | 0 |
| P3 FinAgent | `github.com/DVampire/FinAgent` — MIT, full code, prompts, configs, strategy records | Downloaders need FMP, Polygon, RapidAPI, and OpenAI keys; no data snapshot | **No** (the paper's appendix shows code but gives no URL) | 1 |
| P4 FinCon | `github.com/The-FinAI/FinCon` — README only; it says code release is delayed because the data agent relies on commercial APIs | Not released | It says "will release" | 1 |
| P5 FinBen / FinTrade | `github.com/The-FinAI/PIXIU` → `FinMem-LLM-StockTrading` — pipeline code | `Fake-Sample-Data.zip` only; Refinitiv/SEC/Alpaca keyed | Yes (PIXIU) | 1 |

P1's headline table was re-run from the shipped series (4.80/4.92); see [`p1-chrono-llm/replication.md`](p1-chrono-llm/replication.md).

## What changed after the search

- **P3's D6 stays 1, but the reason changes.** A full public implementation exists under the first author's handle, with prompts and configs. It is not a paper-provided path: the paper does not cite it, the data downloaders need commercial keys, and the model string (`gpt-4-vision-preview`) is not a dated snapshot. The intake no longer says "no repository"; it says "not cited, but public".
- **P4's D6 = 1 is confirmed.** The promised repository is a README that says the code is delayed; it is not a code release. The review's "repo not checked" gap is closed.
- **P1 rises to D6 = 2.** The Mendeley package (`10.17632/s6yt64mrwb.2`, CC BY 4.0) includes code, derived series, synthetic stand-ins, and checkpoints; the raw newswire/CRSP are not redistributed. P2 remains 0.
- **P2 has no public code.** It is a commercial product; D6 = 0 is unchanged.

## Commits checked (2026-12-14)

| Repository | Commit | Commit date |
|---|---|---|
| `DVampire/FinAgent` | `17248a0b8b729ee3e093e30bb7bea7f52181f363` | 2024-08-31 |
| `The-FinAI/FinCon` | `3ee6854ad6e45a86d9a858a6d5306213dcfc2003` | 2026-10-08 |
| `The-FinAI/PIXIU` | `860d6a085378ee0bd2c21287d978f00393f17aaa` | 2026-10-08 |
| `pipiku915/FinMem-LLM-StockTrading` | `be814aa47970de9bf2fdd6a1d5a60ae5cf361b46` | 2024-08-18 |
| Mendeley `10.17632/s6yt64mrwb.2` | version 2 | 2026-09-01 |

A commit hash pins what was checked; it does not prove the paper used that commit.

## Method and limits

- Searched the paper's links, the GitHub API (`chronobert`, `chronologically consistent language models`, `MarketSenseAI`), and the repository names in the read text.
- A public repo may exist under a name this search did not try. This is a search result, not proof of absence.
- A repository found by search is not evidence that the **paper's exact experiment** is reproducible. The data snapshot, model version, and prompts must still match.
