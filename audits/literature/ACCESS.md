# Access map — why no Stage 3 rebuild

**Purpose:** the synthesis distinguishes **reported**, **accessible**, and **rebuilt**. This table makes the middle column concrete: what a third party would need to obtain lawfully to rebuild each paper's decision context, and whether that is possible without a licence or a private key. Public/private is an **access judgment**; a `U` in a boundary means the paper did not state it, not that it is inaccessible. Code and artifact paths are in [`REPOS.md`](REPOS.md). No leakage finding.

| Paper | Decision inputs | Public | Licensed, keyed, or private | Stage 3 possible? |
|---|---|---|---|---|
| P1 Chrono LLMs | Dow Jones Newswires, CRSP close-to-close returns, model checkpoints | Replication package (code, derived series, synthetic stand-ins); checkpoints (HuggingFace); methodology; GLUE data | Raw Dow Jones Newswires; raw CRSP | **Partial.** Tables and figures reproduce from the shipped derived series; a full raw-data decision context still needs two licences. |
| P2 MarketSenseAI | S&P 100/500 membership, prices, EDGAR filings, news, transcripts, macro reports | EDGAR; macro reports; prices in principle | Historical index membership is not described in the paper; a licensed or constructed membership history would be needed. Transcripts (Seeking Alpha/MarketBeat) are keyed; vendor news is not pinned. | **Boundary only.** Membership history and the exact decision day are missing; a current-membership rebuild imports survivorship. |
| P3 FinAgent | FMP daily OHLCV and news, expert guidance, Kline charts | Expert commentary on the public web (exact snapshot `U`); chart construction is described | FMP API key; exact news snapshot | **No.** The fill rule and a cost rate are missing, and the FMP snapshot is not pinned. |
| P4 FinCon | Yahoo daily bars, Refinitiv news, EDGAR filings, Zacks, ECC audio | EDGAR; Yahoo bars | Refinitiv Real-Time News (private); Zacks; ECC audio | **No.** The news and audio are licensed; the 42-stock pool is not listed. |
| P5 FinBen / FinTrade | 10-stock prices, news, sentiment | Code; a fake sample; some other FinBen task datasets | Refinitiv news; SEC API; Alpaca | **Dataset-level only.** The actual panel is not public; see [`p5-finben/provenance.md`](p5-finben/provenance.md). |

## What this changes

- **P1 is reported and partially accessible.** Its replication package reproduces the paper's tables and figures from derived series and synthetic stand-ins, but the raw newswire/CRSP context still needs two licences. That is why the synthesis uses "reported-status rate", not "rebuildable rate" without qualification.
- **P2 has the most public inputs** (EDGAR, macro, prices), but its missing metadata (decision day, membership history) blocks a faithful rebuild even if the keyed transcripts and vendor news were obtained.
- **P3/P4/P5** each have at least one private or keyed input at the core of the decision, not at the margin.

## What would make a Stage 3 possible

1. A licence for the newswire/CRSP (P1) or Refinitiv/Zacks (P4), plus the paper's exact snapshot.
2. A public historical index-membership file and the exact decision day (P2).
3. A pinned FMP snapshot plus a fill rule and cost rate (P3).
4. A public FinTrade panel with dates (P5).

Until one of these exists, the audit's product is the boundary, and the word "leak" is not available.
