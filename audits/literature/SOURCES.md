# Literature sources — retrieval and hashes

**Purpose:** pin exactly what was read on 2026-12-14. The intakes cite locators; this file pins the bytes. The HTML and extracted text are **not** committed (arXiv licences differ), only their hashes.

**Method:** `https://arxiv.org/html/<id>` fetched with a `Chronofence/0.1` User-Agent, saved as `pN.html`, then converted with `chronofence.connectors.edgar.html_to_text` (stdlib `html.parser`) to `pN.txt`. Character counts are Python `len(str)`; byte counts differ for UTF-8.

| ID | Version read | URL | Licence (from HTML) | HTML SHA-256 | TXT SHA-256 | TXT chars |
|---|---|---|---|---|---|---:|
| P1 | arXiv `2502.21206v3` | `https://arxiv.org/html/2502.21206v3` | CC BY 4.0 | `af47b69f6c5a42550a5c92c7fa139da66b868d764f64708c7d1984d6078c9c54` | `fd5961857392ec67515a906d7a58749b8af0174d9599c1bff02855a4f21a6cc3` | 91,257 |
| P2 | arXiv `2502.00415v2` | `https://arxiv.org/html/2502.00415v2` | CC BY-NC-ND 4.0 | `8ca65eaa4b341bd34ad092a114ef6d0fff3fcdd363cd3ed2ea1f8e8239fd7ad0` | `3160aadbe142fb96e9abd1f5804bfd527116020addfdff6aa0850f1a157fab5a` | 59,725 |
| P3 | arXiv `2402.18485v3` | `https://arxiv.org/html/2402.18485v3` | CC BY 4.0 | `7dbe9056de543b09e339319564fc23d45a7061b44b801a5e4e3b239414462633` | `05d2f0d7fe3243cc1c3b7d9fa77c01ab8cb17962c3a8aa50a4e2a1c9071d6f9b` | 182,523 |
| P4 | arXiv `2407.06567v3` | `https://arxiv.org/html/2407.06567v3` | CC BY-NC-SA 4.0 | `e6be8d4aa5ae57f47b16572116d12d28ea0074b754dcb060a33b32d77def46ed` | `7142ed0d3774d8a72bda3803290fa1e22a1f95f6e64c606859740177456eac09` | 102,609 |
| P5 | arXiv `2402.12659v2` | `https://arxiv.org/html/2402.12659v2` | arXiv default | `65fae9a96775d223ea1fb958b2360fc4c7cd5006764521b76e32bb2eea2a55f2` | `97f893827981f2f99cdb3b3ec364214592a398d5e6fbbdf213e0fd43b9276fd1` | 104,177 |

## PDF cross-checks

The saved arXiv PDFs were extracted with `pypdf` and searched for `commission`, `fee`, `slippage`, `transaction cost`, `bps`, `basis point`, and numeric rates. None is committed.

| Paper | PDF | Pages | Bytes | SHA-256 | Result |
|---|---|---:|---:|---|---|
| P2 | `2502.00415v2` | 10 | 4,233,812 | `3755b957dc366d0e9117fffb2ae6ddc241e682498bcd7b4ce1c830119d99db65` | No appendix; only "10bps/trade"; no fill/slippage/commission; no filing timestamp; no model snapshot; no repo |
| P3 | `2402.18485v3` | 43 | 15,364,998 | `c5964450c7dd29c00cc92cbc845cd14223d08f04429f6b4b0c612c8678b69922` | Full appendices; "commission fee" only inside the cited reward definition; no rate, no slippage, no fill |
| P4 | `2407.06567v3` | 30 | 14,678,128 | `3c09f3f3d9d2d2e50ef91e0ab6759dc2793755b94acd5a41e272dd63f9d54723` | Full appendices; "cost" only communication cost and a reference title; no fee, slippage, or fill |

The P3 and P4 checks matter because those papers cite appendices for prompts and code. Their PDF appendices do **not** contain a fee table. The cost gap in those two is therefore an absence in the full author copy, not an artifact of the HTML extraction. Publisher versions of record and any later revisions remain unread.

## P1 replication package

Crossref lists a Mendeley supplement for P1. It was inspected on 2026-12-14.

| Item | Value |
|---|---|
| DOI | `10.17632/s6yt64mrwb.2` |
| Version / date | 2, published 2026-09-01 |
| Licence | CC BY 4.0 |
| Files | 1,520 |
| Contents | Code, derived series, synthetic stand-ins for Dow Jones/CRSP, model checkpoints, README |
| Root README SHA-256 | `9e22c0eee7bbfea86175400d097eb786cc12376a3255063daf308ab2b08083fe` |
| `table08_decile_portfolios.py` SHA-256 | `55720f902edb650192b9b6b8c10e918104e075579dbb64224fdbe8ca2b13d050` |
| `table10_portfolio_alphas.py` SHA-256 | `8bef0686446828d67dd2b07c2888cc2bd1f991e6447798e11aea6e8cce43b82c` |
| Table 8 (arXiv Table 7) output CSV SHA-256 | `82390cd65be6233fa0dacf2f4782d1dec47c21c822d7f94ce5f5585e58fe91e9` |

The exact input set is [`p1-chrono-llm/replication-inputs.csv`](p1-chrono-llm/replication-inputs.csv): 42 files, 40 read by Table 8 (the two 2024 vintages are unused).

The package reproduces the paper's tables and figures from derived series; the README says those series are "strategy-level daily aggregates ... computed from the proprietary inputs," not pseudo data. `table08_decile_portfolios.py` builds daily-rebalanced, equal-weighted deciles with **no transaction-cost term**, which confirms D3 = 0. Running it on the shipped series reproduced the H-L Sharpe ratios **4.80** (ChronoBERT) and **4.92** (ChronoGPT); see `p1-chrono-llm/replication.md`. Raw newswire and CRSP data are not redistributed. This raises P1 D6 from 1 to 2.

## Limits

- A hash pins the retrieval, not the paper. arXiv HTML can change between versions; a later v4 would have a different hash.
- The extracted text drops table layout, equations, and figure captions. A claim marked `not-stated` means "not in the extracted text", not "not anywhere in the paper". The intakes say "read text" for this reason.
- Licences differ; do not redistribute the HTML or long extracts. Quote short passages with a locator.
- P2's intake predates this ledger, but `p2.txt` carries the `arXiv:2502.00415v2` banner and is hashed here; the hash pins the file that the P2 intake was checked against.
- The published versions (JFE, IEEE ICDMW, KDD, NeurIPS) may differ from the arXiv versions. The intakes record both identifiers; the hashes are arXiv-only.

## Reproduce

```powershell
# fetch (public, rate-limited; do not run in tests)
Invoke-WebRequest -Uri "https://arxiv.org/html/2502.21206v3" -OutFile p1.html `
  -Headers @{ "User-Agent" = "Chronofence/0.1 (research)" }
python -c "from pathlib import Path; from chronofence.connectors.edgar import html_to_text; p=Path('p1.html'); Path('p1.txt').write_text(html_to_text(p.read_text(encoding='utf-8', errors='replace')), encoding='utf-8')"
python -c "import hashlib,pathlib; [print(p.name, hashlib.sha256(p.read_bytes()).hexdigest()) for p in map(pathlib.Path, ['p1.html','p1.txt'])]"
```
