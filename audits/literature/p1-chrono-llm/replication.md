# P1 — Stage 4 replication of the headline decile table

**Status:** statistic re-run, 2026-12-14. This is a **Stage 4 replication**, not a Stage 3 context rebuild. It uses the authors' shipped derived series, not the raw Dow Jones/CRSP data, and it makes no leakage finding.

**Table numbering:** the package script is `table08_decile_portfolios.py` and the JFE version calls the table Table 8; the pinned arXiv v3 read text labels it **Table 7**. The numbers are the same; this note uses "Table 8" for the package and records the arXiv label where it matters.

## What was run

- Package: Mendeley `10.17632/s6yt64mrwb.2` (CC BY 4.0, version 2, 2026-09-01).
- Downloaded 42 derived portfolio series (`ret_ts_MODELNAME*_LAYERopt_TARGETret.pkl`, ~15.9 MB), `code/config.py`, `code/_exhibit_lib.py`, `code/table08_decile_portfolios.py`. The exact 42 files and hashes are in [`replication-inputs.csv`](replication-inputs.csv); **40 are read** (2007–2023 vintages for both families plus six benchmarks), and the two 2024 vintages are unused because `REALTIME_YEARS` stops at 2023.
- No licensed data were used; no raw newswire or CRSP file was downloaded.

## Environment

- Python 3.12; pandas 3.0.5; numpy 2.5.2.
- `CHRONO_MODE=pseudo` (the default); `load_all(derived=True)` reads `data/derived/port_ts`.

## Command

```powershell
# layout: code/{config.py,_exhibit_lib.py,table08_decile_portfolios.py}
#         data/derived/port_ts/ret_ts_*.pkl
python code/table08_decile_portfolios.py
```

## Output

The script prints the H-L Sharpe ratios for the ten models. Reproduced values:

| Model | H-L Sharpe |
|---|---:|
| ChronoBERT_{t−1} (real-time) | **4.80** |
| ChronoBERT_t (lookahead) | 4.64 |
| ChronoGPT_{t−1} (real-time) | **4.92** |
| ChronoGPT_t (lookahead) | 4.72 |
| Llama 3.1 | 4.90 |
| GPT-2 XL | 4.57 |
| ModernBERT | 4.60 |
| BERT | 4.18 |
| FinBERT | 3.86 |
| StoriesLM | 3.42 |

The paper reports **4.80** and **4.92** for the real-time ChronoBERT and ChronoGPT long-short deciles (Table 7 in arXiv v3; Table 8 in the package). Both reproduce to the paper's two-decimal precision. The lookahead counterparts are lower (4.64 and 4.72), which is consistent with the paper's "lookahead bias is modest" claim; it is not proof of no leakage.

## Cost sensitivity (audit calculation, not the paper's)

The paper states no cost model (D3 = 0). Using the same derived daily long-short series, subtract `c` bps per day and recompute the annualized Sharpe. This assumes **full daily turnover**, so each net Sharpe is a lower bound if actual turnover is below 100%.

| Cost (bps/day) | ChronoBERT_{t−1} | ChronoGPT_{t−1} |
|---|---:|---:|
| 0 (gross) | **4.80** | **4.92** |
| 10 | 2.81 | 2.95 |
| 16 | 1.63 | 1.77 |

- Gross mean: 24.21 / 24.96 bps/day; SD 80.15 / 80.52 bps/day.
- Breakeven (mean net = 0): **24.21 / 24.96 bps/day**.

This is not a replication of a paper number and not a net-of-cost claim about the paper. It quantifies the gap the paper leaves: at 10 bps/day the Sharpe falls by about 40%, and at 16 bps/day by about two-thirds, while staying positive. The paper's 4.80/4.92 are gross.

## Artifacts

| Item | SHA-256 |
|---|---|
| `table08_decile_portfolios.py` | `55720f902edb650192b9b6b8c10e918104e075579dbb64224fdbe8ca2b13d050` |
| `_exhibit_lib.py` | `a83bdf76f9c714a8bd4a62addd0b3e5959f7da9858ee64184fe5a3eae986d08d` |
| Output CSV `table08_decile_portfolios.csv` | `82390cd65be6233fa0dacf2f4782d1dec47c21c822d7f94ce5f5585e58fe91e9` |

The 42 files and hashes are in [`replication-inputs.csv`](replication-inputs.csv); they are not committed. A second run from a fresh copy of the code and data, with `output/` removed, reproduced the same values and the same output CSV hash; the result is deterministic in this environment.

## What this proves and what it does not

**Proves:** the headline decile statistic (Table 8 in the package; Table 7 in arXiv v3) is reproducible from the public derived series with the authors' code, on a clean Python environment. P1's D6 = 2 is validated by execution, not just by the presence of a package.

**Does not prove:** that the raw-data pipeline is point-in-time; that the newswire timestamps are true; that the returns are net of costs; that the result is free of pretraining contamination. The derived series are the authors' inputs, not an independent reconstruction. The package README states that `data/derived/` holds "strategy-level daily aggregates ... computed from the proprietary inputs," so these are the paper's series; the two-decimal match supports that, but it is still not an independent rebuild. No context was rebuilt and no `future_publication` test was run.

## Next

A Stage 3 rebuild would require the licensed Dow Jones/CRSP data and the exact per-checkpoint news window. The package makes Table 8 reproducible; it does not make the raw context available.
