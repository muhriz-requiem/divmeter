# Literature audit — reproduction notes

**What this reproduces:** the scores, the bands, the headline counts, the source hashes, and the link graph. **What it does not reproduce:** any paper's experiments, any licensed dataset, or a point-in-time rebuild.

## 1. Environment

- Python 3.12 (CI also runs 3.10–3.12).
- No network for the tests. `tests/test_literature_scores.py` reads local files only.
- No dependency on any MCP namespace; `tests/test_tooling_independence.py` enforces that.

## 2. Commands

```powershell
cd chronofence

# scores: totals, bands, locators, pinned D1–D7 profiles, headline counts
python -m pytest -q tests/test_literature_scores.py

# regenerate the heatmap
python audits/literature/render_scores_svg.py

# full suite (146 tests at this revision)
python -m pytest -q

# source hashes (compare with SOURCES.md)
python -c "import hashlib,pathlib; [print(p.name, hashlib.sha256(p.read_bytes()).hexdigest()) for p in map(pathlib.Path, ['p1.html','p2.html','p3.html','p4.html','p5.html','p1.txt','p2.txt','p3.txt','p4.txt','p5.txt'])]"
```

The SVG is generated from `scores.csv`; it is **not** auto-updated by the tests. Regenerate it after any score change, as was done when P1 moved from 9 to 10.

The HTML/text files are not in the repository. If they are absent, the hashes cannot be re-checked; the intakes' quotes and locators remain, but the byte-level provenance is lost. That is a real limit, not a formality.

## 3. What each artifact pins

| Artifact | Pins | Does not pin |
|---|---|---|
| `SOURCES.md` | arXiv version, retrieval date, licence, SHA-256 | The published PDF or any appendix not in the HTML |
| `scores.csv` | D1–D7, total, band, binding gap, boundary locator | The prose reasoning behind a cell |
| `boundary.md` | B1–B6 findings, rubric reasons, permitted/forbidden sentences | A rebuilt context |
| `intake.md` | Claims, quotes, locators, what is not stated | Anything the read text omits |
| `review.md` | Stage 6 answers and corrections | A human reader's judgment |
| `tests/test_literature_scores.py` | Arithmetic, bands, locators, exact profiles | Whether a score is *correct*, only that it is consistent |

## 4. Exact source extraction

The HTML was fetched with a `Chronofence/0.1` User-Agent and converted with the same parser the EDGAR connector uses:

```python
from pathlib import Path
from chronofence.connectors.edgar import html_to_text

raw = Path("p1.html").read_text(encoding="utf-8", errors="replace")
Path("p1.txt").write_text(html_to_text(raw), encoding="utf-8")
```

The parser drops table layout, equations, and figure captions. A `not-stated` cell means "not in the extracted text", not "not anywhere in the paper". This is why every intake says "read text".

## 5. What a third party cannot reproduce

- **Licensed inputs.** CRSP, Compustat, IBES, Refinitiv, Dow Jones Newswires, Zacks, and Financial Modeling Prep are not redistributable. P1, P3, and P4 depend on them.
- **The papers' own models.** GPT-4o, GPT-4V, GPT-4-Turbo, and Llama snapshots are not pinned in the read texts, so a replay would not be the same experiment.
- **P2's venue.** arXiv v2 says "under review at Financial Innovation"; an IEEE ICDMW DOI resolves separately. The version read is the arXiv v2.
- **The published appendices.** Only the arXiv HTML was read. A fee table or a decision timestamp in a published appendix would change a cell.

## 6. Drift

The tree moves. Cite the hashes in `SOURCES.md` and the boundary file, not a line number. If a score changes, `scores.csv`, the boundary, and `tests/test_literature_scores.py` must change together; the test fails otherwise.
