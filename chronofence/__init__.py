"""Chronofence — a temporal fence for AI research.

The library has four jobs:

1. Store facts with both *event time* and *knowledge time* (when the world
   learned the fact), so an ``as_of`` snapshot can be reconstructed exactly.
2. Make the knowledge boundary executable: a strict snapshot cannot contain a
   record published after the decision time, and a leakage auditor reports
   anything that tries.
3. Run model calls deterministically: prompts are hashed, responses are cached,
   and every run carries a manifest that can be re-verified.
4. Score forecasts with the estimator finance research actually needs: rank IC,
   permutation nulls, and a minimum detectable effect, not just accuracy.

The public API is intentionally small. Start with :class:`Store`.
"""

from __future__ import annotations

__version__ = "0.1.2"

from .errors import (
    ChronofenceError,
    RecordConflict,
    SchemaError,
    TemporalLeakError,
)
from .schema import DecisionRecord, ForecastRecord, RunRecord, Snapshot, SourceRecord
from .store import Store
from .timeutil import iso, parse_datetime, utcnow

__all__ = [
    "ChronofenceError",
    "DecisionRecord",
    "ForecastRecord",
    "RecordConflict",
    "RunRecord",
    "SchemaError",
    "Snapshot",
    "SourceRecord",
    "Store",
    "TemporalLeakError",
    "__version__",
    "iso",
    "parse_datetime",
    "utcnow",
]
