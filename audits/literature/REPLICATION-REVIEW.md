# Stage 4 replication review — P1 Table 8

**Agent review, not a human peer review.** I read `p1-chrono-llm/replication.md`, `boundary.md`, `intake.md`, `review.md`, `SYNTHESIS.md`, `scores.csv`, `SOURCES.md`, `REPOS.md`, `decisions.md`, `PORTFOLIO.md`, the internal review notes, and `docs/LITERATURE-WORKFLOW.md` §5. I inspected `temp\p1_repro` and `temp\p1_repro2`, the package README copy in `temp\opencode\p1_pkg`, and the pinned `p1.txt`; I reran the script in a fresh copy with no `output/` directory and recomputed the cost sensitivity from the pickles. I changed no file but this one, make no leakage finding, and name no author as careless.

| # | Check | Result | Locator | Note |
|---|---|---|---|---|
| 1 | Claim support | **Pass** | `replication.md:72`; package README `README_6_da749e95.md:187-189` (SHA-256 matches `SOURCES.md:38`); `intake.md:19`; `p1.txt:3614` | README: "The series in `data/derived/` are **strategy-level daily aggregates** — portfolio returns, not security-level records — computed from the proprietary inputs." Intake P1-C1 (§3.4; Table 7): "Real-time ChronoBERT long-short decile Sharpe 4.80; ChronoGPT 4.92." Paper text confirms the same two values. |
| 2 | File set | **Pass with note** | `_exhibit_lib.py:36,52-63,73-82`; `temp\p1_repro\data\derived\port_ts`; `table08_decile_portfolios.csv:13`; `p1.txt:3267,3273` | Script reads vintages 2007–2023 for both families (lag 1 and lag 0 across 2008–2023) plus six benchmarks: 40 files. The 42 downloaded files include two unused 2024 vintages; no needed year is missing. Printed H-L Sharpe 4.80/4.92 matches the paper. |
| 3 | Determinism | **Pass** | `replication.md:64,66`; rerun path `temp\opencode\p1_review_rerun\output\tables\table08_decile_portfolios.csv`; `p1_repro2\output\tables\...csv` | Fresh rerun printed the same ten values and wrote CSV SHA-256 `82390cd65be6233fa0dacf2f4782d1dec47c21c822d7f94ce5f5585e58fe91e9`, matching both prior copies. Script and `_exhibit_lib.py` hashes also match `replication.md:62-63`. |
| 4 | Labeling | **Pass** | `replication.md:43-56`; `SYNTHESIS.md:63`; `internal review notes:99`; `boundary.md:31,48` | Cost sensitivity is titled "audit calculation, not the paper's"; full daily turnover and lower-bound direction are stated; the paper's 4.80/4.92 are called gross, and "net" is never applied to them without negation/caveat. |
| 5 | Stage discipline | **Pass** | `replication.md:3,41,72,76`; `SYNTHESIS.md:47,81`; `decisions.md:10,15` | Called a Stage 4 statistic replication, explicitly not Stage 3/context rebuild; no leakage finding; line 72 explicitly says it does not prove the raw pipeline is point-in-time. |
| 6 | Score consistency | **Pass** | `scores.csv:2`; `boundary.md:25-29`; `SYNTHESIS.md:18,43-45`; `internal review notes:86,91`; `decisions.md:22-23` | P1 D6 = 2, total 10/14; headline 1/3/1/0. 9/14 appears only in historical log/correction context (`decisions.md:22`, `internal worklog:79`), never as current. |
| 7 | Overclaim sweep | **Pass with note** | `replication.md:41,56,70-72,76`; `SOURCES.md:43` | No "validates the paper", "no leakage", "package is point-in-time", or "net Sharpe" claim. Two wording/locator issues remain (Must fix 1–2; Optional 1–2). |
| 8 | Arithmetic | **Pass** | `replication.md:47-54`; recomputed from `_exhibit_lib.load_all()` | Recalculated: means 24.21/24.96 bps/day, SD 80.15/80.52; Sharpe 4.795/4.921; at 10 bps 2.815/2.949; at 16 bps 1.627/1.767; breakeven 24.21/24.96 bps/day. All reported values and "about 40%"/"about two-thirds" hold. |

## Must fix

1. **Table number contradicts the pinned read text.** `replication.md:1,70` (and `boundary.md:25`, `SYNTHESIS.md:47`) call this the paper's "Table 8"; the arXiv v3 text pinned in `SOURCES.md` labels it **Table 7** (`p1.txt:3605,3614`; `intake.md:19`). The package script is named `table08_decile_portfolios.py`. Add the mapping (package `table08` = arXiv v3 Table 7) or align the labels across files.
2. **Input-file locator is false and the set is misdescribed.** `replication.md:66` says "The 42 input files are identified in `SOURCES.md`"; `SOURCES.md` contains no file list. Also, 42 were downloaded but the script reads 40 (2007–2023 vintages plus six benchmarks); the 2024 pair is unused. Identify the set explicitly (pattern/ranges, or add it to `SOURCES.md`) and say which 40 are read.

## Optional

- `replication.md:76`: "The package makes the tables reproducible" — only Table 8 was run; say "Table 8" unless the full exhibit suite is tested.
- `replication.md:41,72`: "Both reproduce exactly" / "the exact match confirms it" — "to the paper's two-decimal precision" and "supports" are slightly more precise, since the README quote is the primary provenance evidence.
- `docs/LITERATURE-WORKFLOW.md:86` and `internal review notes:95`: "ships 42 derived portfolio series" — the package lists all 26 vintages per family across layers plus more; 42 is the downloaded subset.

## Main-session response (11:55)

Both must-fix items are applied:

1. **Table numbering:** `replication.md` now states that the package script is `table08_decile_portfolios.py` (Table 8 in the JFE version) and the pinned arXiv v3 labels it **Table 7**; the other files use "Table 8 (Table 7 in arXiv v3)" or "headline table" where space is tight.
2. **Input set:** added `replication-inputs.csv` with all 42 filenames, bytes, SHA-256, a `used_by_table8` flag, and the reason; **40 are read** (2007–2023 vintages plus six benchmarks), and the two 2024 vintages are marked unused. `replication.md` and `SOURCES.md` point to it.

Optional items applied: "reproduce at the paper's two-decimal precision" instead of "exactly"; "supports" instead of "confirms"; "Table 8 reproducible" not "the tables"; and the workflow/REVIEW no longer say the package "ships 42" series (42 is the downloaded subset). No score changed.

Post-review: a Table 9 p-value note was briefly added and then removed. The package's `SR_diff_pvalue_matrix.csv` is two-sided; `table09_sr_difference.py` says the published table is one-sided. Reporting 0.108 as the paper's p-value would be wrong. This has no effect on the Table 8/7 replication.
