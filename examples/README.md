# Examples

- `quickstart.py` — build a tiny store, run a toy model, score it.
- `records.csv` — a four-row ingest example with a restatement
  (`AAA-2025-Q1`, version 2, published 2026-02-14).

```powershell
python examples/quickstart.py
python -m chronofence ingest --db demo.sqlite3 --csv examples/records.csv
python -m chronofence runs --db demo.sqlite3
```

The quickstart model is deliberately handed the signal. A "detected" report there is a plumbing check, not a research result.
