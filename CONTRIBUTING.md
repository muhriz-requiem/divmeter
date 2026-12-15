# Contributing

Chronofence is a small library with a strong invariant. Contributions are welcome if they make the boundary easier to trust.

## Setup

```powershell
pip install -e ".[dev]"
python -m pytest -q
python -m chronofence demo
```

## Principles

1. **The fence is default-on.** A leaky path must be named and marked.
2. **Time is a type.** No naive datetimes, no implicit timezone guesses.
3. **Every prompt is an artifact.** If it cannot be rebuilt and hashed, it is not evidence.
4. **No silent drops.** Excluded records are returned, logged, or reported.
5. **A null is a result.** Report the MDES beside it.
6. **One file.** Keep the store portable.

## A good pull request

- Adds a test that fails without the change.
- Documents the new behaviour in `README.md` or `docs/`.
- Does not add a runtime dependency to the core. Optional extras are fine.
- Does not weaken a strict default for convenience.

## Areas that need help

- Connectors with publication-time semantics (EDGAR, FRED/ALFRED, GDELT, prediction markets).
- Canary and recall-probe tooling.
- HTML audit reports.
- More estimators (calibration, portfolio sorts, factor regressions).
- Benchmarks that compare leaky and clean pipelines.

## Reporting a leakage bug

Open an issue with:

- the smallest record set that reproduces it,
- the `as_of` value,
- the expected and actual snapshot,
- the output of `chronofence verify`.

Please do not include confidential data.
