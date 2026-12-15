# Synthesis review — five-paper literature audit

**Status:** independent agent review, 2026-12-14. **This is not a human peer review.** I read `SYNTHESIS.md`, `scores.csv`, `claims.md`, `ACCESS.md`, `SENSITIVITY.md`, `METHODS-CRITIQUE.md`, `README.md`, `ADVERSARIAL-REVIEW.md`, all five `pN-*/boundary.md` and `review.md`, `p5-finben/provenance.md`, the pinned test `tests/test_literature_scores.py`, and `literature-audit-plan.md` §6 and §11. I changed no file but this one. No leakage finding is made or implied, and no author is named as careless.

| # | Check | Result | Locator | Note |
|---|---|---|---|---|
| 1 | Arithmetic: D1–D7 totals and bands vs `scores.csv` | **Pass** | `SYNTHESIS.md:18-22` | P1 2+2+0+1+2+1+1=9 (8–11); P2 5; P3 4; P4 4; P5 2. All bands match plan §6 and the pinned profile test. |
| 1b | Arithmetic: SENSITIVITY distances and scenarios | **Fail** | `SENSITIVITY.md:9-26` | P5 "gains 2" is 2→4, i.e. *partially auditable*, but the row keeps Clean 0 / RP 1 / Partial 3 / Unauditable 1; correct counts are 0/1/4/0. Each individual distance is a true distance, but the "To partial" column mixes targets (see optional). |
| 2 | Headline follows from the table | **Pass** | `SYNTHESIS.md:45` vs `:18-22` | Bands give exactly one rebuildable-partial, three partial, one unauditable, zero clean. The §8 sentence overclaims only in its "enough … to rebuild" wording (optional). |
| 3 | Four §4 claims supported by the five boundaries | **Pass (flag)** | `SYNTHESIS.md:49-73` | "5/5 lack a complete cost model" is consistent with P2 D3=1: the boundary calls it an all-in rate, not a full stack (`p2-marketsenseai/boundary.md:35`). "No date-clustered inference or MDES" is true of P1 as scored (`p1-chrono-llm/boundary.md:23,26`), but Ledoit–Wolf and Fama–MacBeth SEs deserve one clause so a reader does not hear "no inference"; §4.4 supplies it two sentences later. |
| 4 | Vocabulary: reported / accessible / rebuilt | **Flag** | `SYNTHESIS.md:10,31,38` | §3 defines the three words and disclaims the band label. But §1 says P1 "publishes enough temporal metadata to rebuild" and the headline/§8 reuse the rubric's "rebuildable-partial" without the shorthand in view. No claim that a rebuild happened. |
| 5 | Access map claims | **Flag** | `ACCESS.md:8-9` | "Historical index membership" is filed under licensed/keyed with no boundary support (P2 B3 only says membership is undescribed). "Price data in principle" (P2) and "expert commentary on the public web" (P3) are accessibility judgements the boundaries mark `U`, not `Public`. No claim of public paper prices. |
| 6 | Stale totals presented as current | **Fail (one)** | `p5-finben/boundary.md:31` | "D6=2 does not override the temporal gates" survives the D6 2→1 correction (lines 19, 29, 25) and now reads as current. P1's 10→9, P2's 6→5, P5's 3→2 are correctly labelled historical; the self-audit's 10/14 is a different artifact, not a stale P1. |
| 7 | Ethics and wording | **Flag** | `SYNTHESIS.md:91` | No boundary's forbidden sentence appears. But "The zero-leak result" asserts a leak count of zero, which §1, §3 and `METHODS-CRITIQUE.md:66-70` forbid; also §5 "It does not show leakage" is better as "makes no leakage finding". No accusation language found. |
| 8 | Consistency with the methods critique | **Pass (one gap)** | `METHODS-CRITIQUE.md:13-19`; `SYNTHESIS.md:14,18-22` | The critique's §3 vocabulary, §4 HTML, §5 conflict and §8 null are answered; §2's remedy (publish the profile) is met by the §2 table. Only §2's warning not to rank by total alone is unstated: the papers are listed in descending total with no caveat. |

## Must fix

1. **`SENSITIVITY.md:30` and `SYNTHESIS.md:45`:** "any single ±1 cell is absorbed by a band" is contradicted by the same table, where P3 and P4 sit at 4/14 and a −1 lands at 3/14 (unauditable) and changes the counts (`SENSITIVITY.md:13-14,23-24`). Qualify it: "except at a band edge (P3/P4 at 4/14)".
2. **`SENSITIVITY.md:26`:** the "P5 gains 2" row keeps P5 unauditable at 4/14. Either fix the counts to 0/1/4/0, which makes it a fifth headline-moving change and refutes "only four changes" (`:31`), or drop the row.
3. **`SYNTHESIS.md:91`:** "The zero-leak result" is a no-leakage claim, not an absence-of-finding claim, and conflicts with §1 and §3. Use "the absence of a leakage finding".
4. **`p5-finben/boundary.md:31`:** stale "D6=2" after the D6 2→1 correction; present tense, so it reads as the current cell.

## Optional

- **`SENSITIVITY.md:9-15`:** "To partial" means distance to 7 for P1 (−2), to 4 for P5 (+2), but to 8 for P2–P4. Split into "to partially auditable" and "to rebuildable-partial".
- **`SYNTHESIS.md:112`:** "published enough temporal metadata to rebuild" reads as sufficiency; `ACCESS.md:7` says P1 still needs two licences. Prefer "published the temporal metadata that would permit a partial-boundary rebuild, licence permitting".
- **`SYNTHESIS.md:14`:** "a score cannot drift silently" overstates a test that pins profiles and locator *existence*, not locator content.
- **`SYNTHESIS.md:71-73`:** define "date-clustered" once; Fama–MacBeth SEs are drawn from the time series of date-level estimates and a critic will ask why they do not count.

The headline is supported by the ledger. The two arithmetic defects are confined to SENSITIVITY and its echo in §3, and neither changes the five scores or the 1/3/1/0 counts.

## Main-session response (10:30)

All four must-fix items are applied:

1. `SENSITIVITY.md` now says a ±1 is absorbed **except at the 4/14 edge** (P3/P4), and the headline list is five changes, not four.
2. The P5 +2 row is corrected to **0/1/4/0** (P5 becomes partially auditable), and P5 +2 is listed as a headline-moving change.
3. `SYNTHESIS.md` §6.7 now says "the absence of a leakage finding", not "the zero-leak result"; §5 says "makes no leakage finding".
4. `p5-finben/boundary.md` now says "D6=1 does not override the temporal gates".

Optional items applied: the "To partial" column is split into next-band-up/down; §8 says "permit a partial-boundary rebuild, licence permitting"; the drift sentence says "must be deliberate"; §4.4 defines the Fama–MacBeth/Ledoit–Wolf position rather than implying no inference. The ACCESS flags are corrected: membership is "not described" rather than "licensed", and public-price/expert-commentary cells are marked as access judgments, not paper statements.

The five scores and the 1/3/1/0 headline are unchanged.
