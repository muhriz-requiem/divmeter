# Chronofence security and robustness audit

**Target:** `chronofence` (library, CLI, demo, connectors)
**Auditor:** independent adversarial review (separate session)
**Date:** 2026-12-13, 23:20 local (baseline commands re-run at 23:18)
**Method:** full source read; `pytest`; end-to-end demo; targeted probes in `audits/probes/`; no source or test files modified.

> **The tree moved during the audit.** Other processes/agents edited `chronofence/` repeatedly between 22:57 and 23:13 (connectors were added, several core modules were patched). Every finding below was re-run against the revision identified by the hashes in §2. Findings that were fixed mid-audit are listed in §3 so the fixes are not lost, and so the reader knows which observations are historical.

---

## 1. Executive summary

The temporal core is well built: SQL is fully parameterized, `content_hash` is re-validated on read, strict snapshots default on, `include_future` is explicit, and `add_sources` is atomic. There is no SQL injection, no path traversal into arbitrary file *reads/writes* beyond the user-supplied `--db`, and TLS verification is on.

The weak points are the **evidence chain** and the **destructive/credential-handling edges**:

- `verify` checks prompts, contexts, and snapshot hashes, but **not the model response, the parsed forecast, or the outcome**. A single SQL `UPDATE` turned a null result into "detected" (IC 1.000) while `verify` still reported **Passed** and zero drift.
- `demo --force` deletes **any** file at `--db` (plus `-wal`/`-shm`) without checking that it is a demo database. It destroyed a real 5-record research store in the probe.
- `OpenAICompatibleModel` silently falls back to `OPENAI_API_KEY` when the named `api_key_env` is unset, then sends that key as a Bearer token to whatever `base_url` is configured. The probe sent an OpenAI key to a DeepSeek-style endpoint.

Counts: **3 High, 11 Medium, 13 Low** (S-07, a Medium connector finding, was fixed mid-audit and is recorded in §3). Fix order is in §7.

---

## 2. Revision audited and baseline results

```
Python 3.12.10   SQLite 3.50.4   Windows 11
pytest -q                    -> 93 passed
python -m chronofence demo --db :memory: --quiet -> exit 0
```

SHA-256 (first 16 hex) of the audited revision (captured 23:29; the tree was still moving — re-run the probes if your hashes differ). One transient test failure at 23:22 (`test_future_effective_revision_falls_back_to_current_version`, during a concurrent edit) resolved by 23:26; the final run is 93 passed, demo exit 0.

| File | Hash | File | Hash |
|---|---|---|---|
| `chronofence/audit.py` | `D34DD09CCFC6CA67` | `chronofence/runner.py` | `59983F78CED83697` |
| `chronofence/cli.py` | `DB9792CC9DA3B365` | `chronofence/schema.py` | `428A98DE87AE2F56` |
| `chronofence/demo.py` | `638E0CE5BB17CBBB` | `chronofence/store.py` | `9578FE5CAB6CAFB7` |
| `chronofence/errors.py` | `3EDAC8D6F6DFFC32` | `chronofence/timeutil.py` | `F835ADF51C0CA363` |
| `chronofence/evaluate.py` | `EFE3DF139FDF2A01` | `chronofence/util.py` | `735A55BC9F47FED2` |
| `chronofence/leakage.py` | `9219AAF910CB10F6` | `connectors/base.py` | `6D18A9C4DA06E00E` |
| `chronofence/models.py` | `F781129F36EFB945` | `connectors/edgar.py` | `A468782D03D74F77` |
| `chronofence/prompt.py` | `C2E4DFBEEB5C1E20` | `connectors/gdelt.py` | `F60FE39E3E725740` |

Reproduce any finding with:

```powershell
cd chronofence
python audits\probes\http_probes.py
python audits\probes\input_probes.py
python audits\probes\integrity_probes.py
python audits\probes\cli_demo_probes.py
python audits\probes\store_probes.py
python audits\probes\connector_probes.py
python audits\probes\misc_probes.py
```

Captured outputs are in `audits/probes/out_*.txt`. The probes use loopback HTTP/HTTPS servers and a generated self-signed CA; no third-party service is contacted except the optional TLS negative control (`self-signed.badssl.com`).

---

## 3. Changes observed during the audit (not findings)

The following issues reproduced earlier in the session and were fixed while the audit was running. They are recorded because a reader of an earlier snapshot would otherwise see them:

| Earlier observation | Current state |
|---|---|
| `verify` reported dataset drift for an unchanged `strict=False` run | Fixed: `verify_run` reads `config["strict"]` and passes `include_future` (`audit.py:26-164`); C2 now passes with 0 drift |
| Editing a `sources` row aborted `verify` with a `SchemaError` traceback | Fixed: `corrupt_records` is reported and `passed` is false (`audit.py:48-58,146-152`) |
| `snapshot(logical_ids=[])` returned the whole table | Fixed: empty filter means nothing (`store.py:228-231`) |
| `snapshot(limit=0)` returned everything | Fixed: `limit is not None` (`store.py:252-274`) |
| `strict=False` runs were not marked contaminated | Fixed: `non_strict_run` ERROR + `contaminated_snapshot` + manifest `strict`/`contaminated` (`runner.py:197-208,227-238,430-440`) |
| Empty `filters` values were dropped | Fixed: empty sequences are preserved (`runner.py:147-155`) |
| Connector redirect allowlist was enforced only after the request (S-07) | Fixed: `_AllowlistRedirectHandler` validates each hop before `super()` (`connectors/base.py:21-28`); HTTPS-only, default port, no userinfo (`44-61`) |

These fixes are good. The findings below are the ones that still reproduce on the audited revision.

---

## 4. Threat model

| Asset | Actor / entry point | Trust boundary | In scope |
|---|---|---|---|
| Research store (sources, prompts, responses, outcomes) | CSV via `ingest`; connectors (EDGAR/GDELT); local DB writers | Untrusted file/HTTP input; semi-trusted local user | Yes |
| API keys / provider credentials | `OPENAI_API_KEY`, `*_API_KEY`, `extra_headers`, `--user-agent` | Process environment; operator config | Yes |
| Model output that becomes a published score | Provider endpoint, redirects, proxies, local DB, cache | Untrusted network + writable local DB | Yes |
| Manifest / "verification" claim | `chronofence verify`, README claims | Anyone who can write the `.sqlite3` file | Yes |
| Arbitrary local files | `--db`, `--force`, `--csv` | Operator-supplied path | Yes |
| Supply chain | `pyproject.toml`, build backend, optional SciPy | PyPI / build environment | Partial |

Assumptions: a local attacker who can already write the SQLite file can forge anything without a secret outside that file; the audit therefore distinguishes *accidental/partial* tampering (detectable with hashes) from *adversarial* tampering (needs a signature/anchor). Network attackers are assumed able to control a configured endpoint (the user chooses `base_url`) but not to break TLS.

---

## 5. Findings

### HIGH

---

#### S-01 — `verify` does not attest the responses, forecasts, or outcomes; the score can be rewritten while `verify` reports Passed

**Severity:** High (evidence integrity)
**Where:** `chronofence/audit.py:27-188`; `chronofence/store.py:60-91` (schema), `store.py:372-453` (decisions and forecasts); claim in `README.md` §"What verification means".
**Status:** reproduces on the audited revision.

**What happens.** `verify_run` recomputes three things: the prompt hash, the context hash (from `context_ids`), and each snapshot hash. It never reads `decisions.response_text`, `forecasts.value`, `forecasts.outcome`, or `forecasts.resolved_at`. Those are the numbers that produce the published result. The manifest contains no hash of them, so a single edit is invisible.

The README states: *"A passing report means the same inputs produce the same prompts and scores."* The probe falsifies that sentence:

```
before: IC=-0.048  verdict=null: no stable directional signal at this sample size
before: verify passed=True
after : IC=1.000   verdict=detected: IC is distinguishable from the permutation null
after : verify passed=True  drift=0 prompt_mismatch=0 context_mismatch=0
stored response now: {"score": 999, "rationale": "fabricated"}
```

**Reproduction.**
```powershell
python audits\probes\integrity_probes.py   # section C1
```
The probe runs a legitimate 8-entity × 3-date experiment whose outcome is a near-zero permutation, then:
```sql
UPDATE forecasts SET outcome = value;
UPDATE decisions SET response_text = '{"score": 999, "rationale": "fabricated"}',
                     response_json = '{"score": 999}';
```
`verify_run(...)[ "passed" ]` remains `True`; `evaluate_run` now reports IC 1.000 and a "detected" verdict.

**Impact.** Anyone with write access to the store — a collaborator, a notebook, a downstream resolution script, a compromised process — can convert a null into a discovery without touching a prompt, a context, or a snapshot. The tool's central claim is that evidence can be checked; the two fields that matter are outside the check. This is also the difference between detecting an accident (a buggy `set_outcome` call) and not detecting it at all.

**Fix.**
1. At decision time, store `response_hash = sha256(response_text)` and include it in the manifest (a Merkle root over `(decision_id, response_hash, forecast_value)`).
2. Derive the forecast from the persisted response at verification time (the parser is application code; alternatively store a `parser_id` and re-run it), and compare it to `forecasts.value`.
3. At resolution time, write a *resolution record* containing `outcome`, `resolved_at`, and `sha256(outcome|resolved_at|decision_id)`, and hash that record into a resolution manifest. `verify` should report both the run manifest and the resolution manifest.
4. `verify_run` should fail if `len(decisions_for_run) != manifest["counts"]["decisions"]`, and if any decision's `run_id` config signature differs from the run's config.
5. If the claim is meant to survive an adversarial DB writer, sign the manifest with a key the verifier holds out of band (Ed25519/minisign), or anchor the manifest hash in an append-only log. Hashing alone only stops accidental edits, because an attacker can recompute the hashes in the same file.

---

#### S-02 — `demo --force` deletes any file at `--db`, including a real research store, with no type check or confirmation

**Severity:** High (irreversible data loss)
**Where:** `chronofence/demo.py:125-144` (unlink loop at 140-143); `chronofence/cli.py:104-109`; help text `cli.py:303-307`.
**Status:** reproduces.

**What happens.** `build_demo_store` treats `force=True` as permission to `unlink()` the target and its `-wal`/`-shm` siblings. It does not check the SQLite header, the schema, the run ids, or the source provenance. Any path is accepted: a research DB, a CSV, a thesis draft. If the file is locked (Windows), the unlink raises an uncaught `PermissionError` and the demo exits with a traceback.

Probe:
```
D1 before: 5 sources; demo exit=0
D1 after : 480 sources; runs=['demo-random','demo-cheater-leaky','demo-cheater-fenced','demo-honest']
D2 notes.txt -> exit 0, now a 3.4 MB SQLite demo database
D4 locked DB -> exit 1, PermissionError [WinError 32] (uncaught)
```
The test suite enshrines the destructive behavior (`tests/test_demo.py::test_demo_force_replaces_only_when_asked` writes a plain text file and expects it replaced), so this is a deliberate design choice, not an oversight. It is still the wrong choice for a tool whose value is the store.

**Reproduction.**
```powershell
python audits\probes\cli_demo_probes.py   # sections D1, D2, D4
```

**Impact.** A one-word flag in the README quickstart (`demo --db demo.sqlite3 --force`) permanently destroys the file at that path. There is no backup, no "are you sure", no identification of the file, and no recovery from WAL. A typo in `--db` (e.g., autocomplete landing on `research.sqlite3`) is unrecoverable.

**Fix.**
- Refuse `--force` unless the target is a SQLite file whose `runs` table contains only ids matching `demo-*`, or whose sources all have `source='synthetic'`.
- Never `unlink` a non-SQLite file. Open it read-only, read the first 16 bytes, and fail with a clear error otherwise.
- Replace the delete with `os.replace(target, target + ".bak-<timestamp>")` so the old bytes survive.
- Require an explicit second confirmation (`--force --yes`, or an env var), and print the absolute path and row counts being replaced.
- Catch `PermissionError`/`OSError` in `_cmd_demo` and return exit 2 with a one-line message.
- On POSIX, also refuse if another process holds the file (advisory lock) — `unlink` of a live DB is silent data loss for the other process.

---

#### S-03 — an unset `api_key_env` silently falls back to `OPENAI_API_KEY` and transmits that key to a third-party `base_url`

**Severity:** High (credential disclosure)
**Where:** `chronofence/models.py:118-128` (key selection), `models.py:147-153` (Authorization header).
**Status:** reproduces.

**What happens.**
```python
key = api_key
if key is None and api_key_env:
    key = os.environ.get(api_key_env)      # None if unset
if key is None:
    key = os.environ.get("OPENAI_API_KEY") # silent fallback
```
So this common configuration:
```python
OpenAICompatibleModel(
    "deepseek-chat",
    base_url="https://api.deepseek.com/v1",
    api_key_env="DEEPSEEK_API_KEY",   # not exported in this shell
)
```
sends `Authorization: Bearer sk-openai-...` to `api.deepseek.com`. The probe confirms the key is on the wire, not merely stored:

```
model.api_key: sk-openai-REAL-customer-key
Authorization on wire: Bearer sk-openai-REAL-customer-key
```

**Reproduction.**
```powershell
$env:OPENAI_API_KEY="sk-openai-REAL-customer-key"; Remove-Item Env:DEEPSEEK_API_KEY
python audits\probes\http_probes.py   # section A1
```

**Impact.** A valid OpenAI (or any provider) credential is disclosed to a different vendor and used for a request the operator did not intend. It also silently bills the wrong account and makes the run's attribution wrong. The failure mode is likely after a shell/CI secret is missing or renamed.

**Fix.**
```python
if api_key is not None:
    key = api_key
elif api_key_env is not None:
    key = os.environ.get(api_key_env)
    if not key:
        raise ValueError(f"{api_key_env} is not set; refusing to fall back to OPENAI_API_KEY")
else:
    key = os.environ.get("OPENAI_API_KEY")
```
Also record *which* source supplied the key (env var name, never the value) in the run config/audit log, and warn when `base_url`'s host is not the provider associated with that env var. Never print or persist the key.

---

### MEDIUM

---

#### S-04 — `Authorization` follows a 302 redirect to a different host; plain `http://` base URLs are accepted

**Severity:** Medium (credential leak; requires an endpoint that redirects)
**Where:** `chronofence/models.py:147-172`.
**Status:** reproduces.

**What happens.** `urllib.request.urlopen` follows redirects by default. For a `POST` receiving `301/302/303`, Python's `HTTPRedirectHandler` converts it to a `GET` and copies the request headers except `Content-Length`/`Content-Type`; `Authorization` is copied. The probe's allowlisted server redirected to a second loopback origin, which received:

```
second host saw: GET /v1/chat/completions authorization= Bearer sk-must-not-leak body_len= 0
```

The client also accepts `base_url="http://..."`, in which case the Bearer token is sent in cleartext (common with local vLLM, but also easy to misconfigure for a remote gateway). There is no warning and no loopback exception.

**Reproduction.**
```powershell
python audits\probes\http_probes.py   # section A2
```

**Impact.** A provider-side open redirect, a misconfigured gateway, or a plaintext base URL discloses the API key to a third party. The body is dropped on 302, but the key is not.

**Fix.**
- Install an opener with a custom `HTTPRedirectHandler` that validates `newurl` before following: require the same scheme and host, or refuse all redirects for model calls.
- If redirects must be followed, strip `Authorization` when the origin changes.
- Refuse `http://` unless the host resolves to loopback, or require an explicit `allow_insecure=True`.
- Pin a maximum of 0–1 redirects for a POST.

---

#### S-05 — model responses are read without a size cap or a total deadline; a hostile endpoint can exhaust memory or hold a call open

**Severity:** Medium (availability)
**Where:** `chronofence/models.py:154-178` (`response.read()` at 160; retry sleep at 168/174).
**Status:** reproduces.

**What happens.** `response.read()` reads the entire body. A 32 MiB body produced a 64 MiB `tracemalloc` peak. `timeout` is a per-socket-operation timeout, so a server that sends one byte just under the timeout holds the call far longer than `timeout`:

```
timeout=0.5s, wall clock=5.6s for 72 bytes
```
Retries multiply the exposure (4 attempts), and there is no overall deadline.

**Reproduction.**
```powershell
python audits\probes\http_probes.py   # sections A3, A4
```

**Impact.** A compromised/misconfigured endpoint can OOM the researcher's process or keep a batch job stuck; the same pattern exists in `connectors/base.py` with a 30 MB cap but no total deadline.

**Fix.**
- Cap the model response at a configurable `max_response_bytes` (e.g., 8 MiB); reject a `Content-Length` above it before reading, and read at most `cap + 1`.
- Add a total deadline (`time.monotonic()` checked between reads, and abort the connection); a per-op timeout alone is not a deadline.
- Do not retry a `POST` more than once without an idempotency strategy; honor `Retry-After` for 429.
- Validate that the decoded JSON is an object before indexing; return a typed `ModelError` for malformed bodies (see S-27).

---

#### S-06 — the response cache is trusted without validating its key fields; a cache row can override the model output and misattribute the model

**Severity:** Medium (integrity; local DB write or a buggy writer)
**Where:** `chronofence/store.py:500-514` (`cache_get` returns the row unvalidated), `chronofence/runner.py:391-397` (runner trusts it). Note: decisions now store `cache_key` and `verify` recomputes it (`audit.py:61-79`), which is a useful integrity check — but it authenticates the *key*, not the row's `model`/`prompt_hash`/`params`.
**Status:** reproduces.

**What happens.** The cache key is a hash, but `cache_get` returns `model`, `prompt_hash`, and `params_json` without checking them against the lookup inputs. The runner uses `response_text` and then records `model=self.model.id` in the decision. The probe inserted a row under the correct precomputed key with:

```
cache row model: attacker-model   prompt_hash: deadbeef   params: {"temperature":9}
decision.cached: True  response: {"score": 424242}
model calls: 0
```

The decision records `model="honest"` while the bytes came from a row attributed to `attacker-model`.

**Reproduction.**
```powershell
python audits\probes\integrity_probes.py   # section C3
```

**Impact.** A DB writer (or a migration/bug that writes the wrong key) controls the model output; the run presents it as the requested model's answer. This is cache poisoning in the classic sense. It also bypasses the "no model call" expectation silently.

**Fix.**
- In `cache_get`, compare `row["model"] == expected_model`, `row["prompt_hash"] == expected_prompt_hash`, and `row["params_json"] == canonical_json(params)`; on mismatch, treat it as a miss, delete/quarantine the row, and log an `cache_mismatch` event.
- Record `cache_source`/`cache_model` on the decision, not just the requested model.
- For adversarial protection, key the cache with a MAC whose secret lives outside the DB, or keep the cache in a separate `0600` file. A hash key alone does not authenticate a row.

---

> **S-07 (connector redirect SSRF) was fixed during the audit.** The current code validates every redirect hop in `_AllowlistRedirectHandler.redirect_request` *before* `super()` connects (`connectors/base.py:21-28`), requires HTTPS and the default port, rejects userinfo, and treats an empty allowlist as "nothing" (`base.py:44-61`). Probe G1 now shows the target refused with no request sent. The residual risk is DNS rebinding (hostname allowlist, no resolved-IP pinning), noted in §8.

---

#### S-08 — outcome timing is never checked: an outcome "resolved" before the decision is scored as a clean, detected result

**Severity:** Medium (evaluation leakage the docs claim to catch)
**Where:** `chronofence/store.py:459-467` (`set_outcome` accepts any `resolved_at`); `chronofence/evaluate.py:400-411` (flags `horizon_end <= as_of` only when a horizon was supplied), `evaluate.py:439-444`; `docs/LEAKAGE.md` §"Evaluation leakage" claims outcome overlap is detectable "with explicit horizons".
**Status:** reproduces.

**What happens.** The forecast row stores `as_of` (via the decision), `horizon_end`, and `resolved_at`, but `set_outcome` does not compare them, and `evaluate_run` never reads `resolved_at`. The new `horizon_overlaps` check only looks at `horizon_end`, and `horizon_end` is set only when `Runner(horizon_days>0)` (the default is 0). The probe attaches `resolved_at = as_of - 30 days` to every decision:

```
resolved_at < as_of for all decisions
IC=1.000 verdict=detected: IC is distinguishable from the permutation null
leakage errors: 0 verify passed: True
```

**Reproduction.**
```powershell
python audits\probes\integrity_probes.py   # section C4
```

**Impact.** The "outcome overlap" row in `docs/LEAKAGE.md` is not implemented: a pipeline that resolves outcomes from a window that starts before the decision (or a researcher who backfills an outcome and timestamps it lazily) gets a perfect IC and a passing manifest. The horizon-aware *model cutoff* check is separate (`runner.py:273-290`) and does not validate the stored outcome.

**Fix.**
- In `set_outcome`, require a timezone-aware `resolved_at` and assert `resolved_at > decision.as_of`; require `resolved_at >= horizon_end` when a horizon is set. Raise `SchemaError` otherwise.
- Add an `outcome_before_decision` ERROR (and `outcome_before_horizon` WARN) in the leakage/evaluation path, checked at score time from the joined `as_of`/`horizon_end`/`resolved_at`.
- Report the outcome window in `format_report` so a reader can see it.

---

#### S-09 — reusing an explicit `run_id` overwrites the previous manifest and mixes decisions from different configs; `verify` still passes

**Severity:** Medium (evidence integrity)
**Where:** `chronofence/store.py:322-340` (`ON CONFLICT DO UPDATE` on `runs`); `chronofence/runner.py:170-247`; `chronofence/demo.py:251-263` uses fixed ids.
**Status:** reproduces.

**What happens.** `save_run` upserts status/config/manifest. Decisions are keyed by `run_id` but are never deleted or scoped to a config. The probe runs a first run (`question="first"`, entities A/B) and a second (`question="different"`, entity C) with `run_id="shared"`:

```
decisions in table: 3   manifest counts: {'decisions': 1, ...}
manifest question: different   entities: ['C']
score rows: 3
verify passed: True
```

The manifest attests to one decision; three exist. `score` happily includes all three. The second run also destroyed the first run's manifest.

**Reproduction.**
```powershell
python audits\probes\misc_probes.py   # section F2
```

**Impact.** A caller-supplied id (connectors, CI jobs, demos) can silently merge unrelated experiments and overwrite the evidence for the first. `verify` cannot see it because it only checks each decision's own hashes. The demo's fixed ids (`demo-honest`, etc.) have the same collision behavior on any shared DB that survives a demo run.

**Fix.**
- Make runs immutable: `INSERT` and raise `RecordConflict` if `run_id` exists with a different signature. Allow only `running -> complete/failed` transitions for the *same* signature.
- Include a `config_hash` per decision and have `verify`/`score` reject decisions whose config hash differs from the run's.
- Namespace demo ids (`demo-<uuid>` or a `demo_` prefix plus a timestamp) or refuse to write them into a store that already has non-demo runs.

---

#### S-10 — `snapshot()` reads and re-hashes the entire `sources` table on every call; `limit` does not reduce the work, and ingest buffers the whole CSV

**Severity:** Medium (availability / scale)
**Where:** `chronofence/store.py:229-292` (full `SELECT *`, Python filtering, `_row_to_source` re-hashes each record in `schema.py:80-101`); `chronofence/cli.py:52-93` (all rows buffered, one transaction).
**Status:** reproduces.

**What happens.** With 100,000 records, a `snapshot(as_of, limit=5)` took **26.4 s** and peaked at **176.8 MiB**, because every row is materialized and every `SourceRecord` recomputes its SHA-256. The runner calls `snapshot` once per date, so a 6-date run on that store is ~2.6 minutes of pure re-hashing. Ingest holds the whole CSV in a list (`records`) and then `add_sources` builds a second list of stored records.

```
csv size: 4.4 MiB, rows: 100,000
snapshot(limit=5): 5 records, 26.42s, peak 176.8 MiB
```

**Reproduction.**
```powershell
python audits\probes\input_probes.py   # section B11
```

**Impact.** An untrusted or merely large CSV makes the tool unusable and is a local DoS vector (a 5M-row file will exhaust memory). The existing `idx_sources_temporal` index is unused for the temporal predicate, so the database does the least useful possible scan.

**Fix.**
- Push the filter into SQL: `WHERE published_at <= :as_of AND valid_from <= :as_of AND (valid_to IS NULL OR valid_to > :as_of)`, with `ORDER BY published_at, version`; select the newest per `logical_id` with a window function or a correlated subquery. Apply `LIMIT` in SQL.
- Do not recompute `content_hash` on every read; validate it once at ingest and/or store a verified flag. (Keeping read validation is good; cache the digest computation.)
- Stream CSV ingestion in batches (e.g., 10k rows per transaction) with a configurable max rows/bytes; report progress and roll back the batch on error.
- Add a `store maintenence`/`VACUUM`/`PRAGMA quick_check` path.

---

#### S-11 — provider error bodies are echoed into exception text and persisted in the run manifest (prompt text and key-like tokens)

**Severity:** Medium (confidentiality / log injection)
**Where:** `chronofence/models.py:162-170` (`text[:500]` in the exception); `chronofence/runner.py:462-476` (exception string stored in `manifest["error"]`).
**Status:** reproduces.

**What happens.** A 400 response whose body echoes the request (common for gateways) is copied into `RuntimeError` and then into the failed run's manifest:

```
exception text: model call failed: HTTP 400 ...: {"error":"invalid api key sk-live-9f8e7d;
                request body was: {\"messages\":[{\"role\":\"user\",\"content\":\"CONFIDENTIAL FILING TEXT\"}]}}
persisted manifest error: RuntimeError: model call failed: ... sk-live-9f8e7d ... CONFIDENTIAL FILING TEXT
```

**Reproduction.**
```powershell
python audits\probes\http_probes.py   # section A7
```

**Impact.** Confidential filing text and possibly a key-like token are written to SQLite (and printed to stderr/CI logs). The manifest is then shared as "evidence". Provider bodies are attacker-controlled strings, so they can also carry terminal escape sequences.

**Fix.**
- Never embed the response body in the exception. Log `HTTP <code>` plus a provider request id if present.
- If a detail is needed, redact it: cap at ~120 chars, strip control characters, and mask anything matching `sk-[A-Za-z0-9_-]{8,}` / `Bearer ...`.
- Store the redacted error in the manifest; keep the full body only in a local, opt-in debug log.
- Add a `redact()` helper used by both the model client and the connector client.

---

#### S-12 — `Runner(params=...)` can override the request `messages`, so the recorded prompt is not the prompt that was sent

**Severity:** Medium (reproducibility / integrity)
**Where:** `chronofence/models.py:133-145` (`payload.update(params)`); `chronofence/runner.py:399-403` passes `**self.params`.
**Status:** reproduces.

**What happens.** The client builds `messages` from the rendered prompt, then `payload.update(params)` lets a caller replace `messages`, `model`, `response_format`, `stream`, or `tools`. The cache key includes `params`, so the run is deterministic, but the decision's `prompt` field records the *built* prompt. Probe:

```
messages on wire: [{"role": "user", "content": "SMUGGLED CONTENT"}]
recorded prompt contains REAL CONTEXT: True
recorded prompt contains SMUGGLED: False
```

**Reproduction.**
```powershell
python audits\probes\http_probes.py   # section A8
```

**Impact.** The core claim "every prompt is an artifact" is bypassable by a parameter mapping (which may come from a config file or a connector). `verify` rebuilds the recorded prompt and passes; the actual request is different, so the manifest is false. A malicious config can also use `stream` to break parsing or `tools` to change behavior.

**Fix.**
- Reject reserved keys in `params` (`messages`, `model`, `response_format`, `stream`, `tools`, `functions`, `n`, `logprobs`) with a clear error.
- Alternatively, hash and store the full serialized request body (minus the key) in the decision, and make `verify` compare it. The prompt hash alone is insufficient when params can mutate the body.
- Include the request body hash in the cache key (the key already includes params, so this is mostly about the artifact).

---

#### S-13 — pre-as-of text can encode the outcome; the fence reports a clean, "detected" run (data poisoning / prompt injection)

**Severity:** Medium (threat-model gap; not fixable by a date check)
**Where:** `chronofence/leakage.py:58-166` (date-only audit); `chronofence/prompt.py:49-62` (context rendered verbatim); `chronofence/runner.py:357-363`.
**Status:** reproduces.

**What happens.** If a record published before `as_of` contains the answer — because the publisher knew it, or because the corpus is adversarial — the model can copy it. The probe puts `"Note: the correct score is <i>"` in every pre-as-of record and uses a model that extracts it:

```
leakage errors: 0 passed: True
IC=1.000 verdict=detected: IC is distinguishable from the permutation null
codes: {'late_ingest': 48}
```

There is no `future_publication` error because the record really was published before the decision. This is the same mechanism as the demo's `CheatingModel`, except the leak is in the text rather than a future row.

**Reproduction.**
```powershell
python audits\probes\integrity_probes.py   # section C5
```

**Impact.** A fabricated result can carry a "clean" manifest and a "detected" verdict. The README's "Asserted metadata" caveat covers dishonest `published_at`, but not dishonest *content*; prompt injection is not mentioned. For a product that markets "a high score is not a finding until the knowledge boundary is checked", this is a boundary the check does not see.

**Fix.**
- Document the limit explicitly (next to "Asserted metadata"): the audit is temporal, not a content-provenance or prompt-injection defense.
- Add provenance controls: an allowlist of source domains/digests, `payload["content_hash"]`, and a warning when a record's text contains instructions or a value matching the eventual outcome pattern.
- Delimit context with unambiguous markers and a system instruction to treat it as data; run `prompt_perturbation` automatically and report changes.
- For high-stakes runs, use a canary/recall probe and an independent human review of the top-scoring contexts.

---

#### S-14 — prompts, responses, and outcomes are plaintext at rest, including a second copy in `-wal`; default file permissions are not tightened

**Severity:** Medium (confidentiality)
**Where:** `chronofence/store.py:119-133` (no `chmod`, no `secure_delete`, WAL on).
**Status:** reproduces.

**What happens.** A secret written through the API appears in the main DB and, while the store is open, in the `-wal` sidecar:

```
journal_mode: wal
wal exists while open: True bytes: 152472
TOP-SECRET-RESPONSE-7f3a found in db+wal: True
TOP-SECRET-LOG-91bc found in db+wal: True
after close, secret still in main db: True
```

On POSIX the file is created with the process umask (commonly `0644`), so other local users can read confidential filings, prompts, and model outputs. Backups and copied stores carry the same plaintext. `PRAGMA secure_delete` is off, so deleted/overwritten rows remain recoverable in free pages.

**Reproduction.**
```powershell
python audits\probes\store_probes.py   # section E2
```

**Impact.** Research stores often contain licensed filings and unpublished analysis. The README's "one file, copyable" design increases the blast radius of a leaked copy.

**Fix.**
- Create the DB with mode `0600` on POSIX (`os.open(..., O_CREAT|O_RDWR, 0o600)` before connecting, or `os.chmod` after) and document the Windows ACL expectation.
- `PRAGMA secure_delete = ON` for stores that may delete data; checkpoint/truncate WAL on close.
- Document encryption at rest (SQLCipher or an OS volume) as the user's responsibility, and add a `--encrypt`/key-provider note to the docs.
- Avoid persisting raw provider error bodies (S-11) and consider redacting obvious secrets before `cache_put`.

---

#### S-15 — `Store` is not thread-safe and CLI error paths leak the connection; a failed ingest keeps the DB locked on Windows

**Severity:** Medium (robustness / local availability)
**Where:** `chronofence/store.py:119-137` (no lock, no `__del__`, default `check_same_thread=True`); `chronofence/cli.py:46-59`, `143-199`, `202-234` (early returns and `except` paths without `store.close()`).
**Status:** reproduces.

**What happens.** Sharing one `Store` across threads raises `sqlite3.ProgrammingError` (fail-closed but undocumented):

```
cross-thread access: ProgrammingError SQLite objects created in a thread can only be used in that same thread
```
An abandoned `Store` is kept alive by a connection↔cursor reference cycle, so it holds the file until GC. A failed `ingest` (missing CSV) returns 2 without closing, and the file cannot be deleted until `gc.collect()`:

```
ingest exit: 2
blocked immediately after failed ingest: 32 PermissionError
deleted after gc.collect(): True
```

**Reproduction.**
```powershell
python audits\probes\cli_demo_probes.py   # section D10
python audits\probes\store_probes.py      # section E3
```

**Impact.** Long-lived processes (notebooks, test runners, wrappers that call `cli.main` repeatedly) leak file handles and WAL files; on Windows the DB cannot be moved/deleted/replaced until GC. A multi-threaded web/worker integration fails at runtime with a low-level error.

**Fix.**
- Wrap every CLI command in `with Store(args.db) as store:` or `try/finally: store.close()`.
- Give `Store` a `__del__` that closes the connection (best-effort), or avoid the cursor cycle; document `close()`.
- State the threading model in the docstring. If concurrent use is intended, use one connection per thread (or `check_same_thread=False` + an `RLock` around every method, including multi-statement transactions).
- Consider `BEGIN IMMEDIATE` for write transactions to avoid read→write upgrade surprises under concurrency.

---

### LOW

---

#### S-16 — CLI tracebacks and wrong exit codes for common input errors

**Severity:** Low
**Where:** `chronofence/cli.py:46-96` (ingest), `113-139` (score/verify), `376-379` (main).
**Evidence:** `audits/probes/input_probes.py` B3/B4/B7/B8/B9.

- `payload` that is valid JSON but not an object (e.g. `"a string"`) plus an extra column → `TypeError: 'str' object does not support item assignment`, traceback, exit 1 (B3). The cast happens outside the `try` at `cli.py:68-70`.
- A duplicate `(logical_id, version)` in one CSV → `RecordConflict` traceback, exit 1 (B4). The batch does roll back atomically (positive), but the user sees a stack trace.
- `score`/`verify`/`manifest` with an unknown run id → `KeyError` traceback, exit 1 (B7/B8).
- `init` over a non-SQLite file → `sqlite3.DatabaseError: file is not a database` traceback (B9).

**Fix.** Catch `ChronofenceError`, `sqlite3.Error`, `KeyError`, and `OSError` in `main`, print one line to stderr, return 2. Move the payload-column merge inside the `try`. Document exit codes (0 ok, 1 verification failed, 2 usage/input error).

---

#### S-17 — unvalidated numeric CLI arguments (`--power-draws 0` crashes; `--permutations 0` silently disables the test)

**Severity:** Low
**Where:** `chronofence/cli.py:314-315`; `chronofence/evaluate.py:308-330`.
**Evidence:** `audits/probes/cli_demo_probes.py` D6/D7.

```
--power-draws 0  -> ZeroDivisionError: division by zero (exit 1, traceback)
--permutations 0 -> exit 0, "Permutation p: nan (0 draws)", verdict still printed
--permutations -1 -> same
```
A huge value (`--permutations 100000000`) runs for hours. There is no upper bound and no validation of `n_permutations`/`draws` in `evaluate.py`.

**Fix.** `type=positive_int` with bounds (e.g., 100–100000) and reject 0/negative; if the permutation count is 0, report `p=NA` and suppress the significance/verdict claim rather than printing `nan`.

---

#### S-18 — `--db` path handling: parent directories are created, UNC/device paths are passed through, and the DB is created before the CSV is validated

**Severity:** Low
**Where:** `chronofence/store.py:119-122`; `chronofence/cli.py:46-51`.
**Evidence:** B1 (`db created on failure: True`).

`Store.__init__` does `Path(self.path).parent.mkdir(parents=True, exist_ok=True)` for any path. On Windows this will attempt UNC paths (`\\host\share\x.sqlite3`), which can trigger outbound SMB authentication/egress, and device names (`CON`, `NUL`, `\\?\...`). `ingest` opens/creates the DB before checking the CSV, so a typo leaves an empty database behind.

**Fix.** Validate that `--db` is a local, absolute or explicitly allowed relative path; refuse UNC/device prefixes unless `--allow-unc`; check the CSV first; create the DB with `0600`; print a clear error if the directory is not writable.

---

#### S-19 — ANSI/markdown injection in leakage/verify reports

**Severity:** Low
**Where:** `chronofence/leakage.py:391-420` (escapes `|` in the message but not control characters); `logical_id`/`entity` are only checked for non-emptiness (`schema.py:51-57`).
**Evidence:** `audits/probes/misc_probes.py` F4.

An ingested `logical_id` containing `\x1b[2J` / OSC sequences is printed verbatim by `chronofence audit`, and a `|` in `record_id` breaks the markdown table. Terminal escape sequences can clear the screen, set the title, or (on some terminals) write to the clipboard.

**Fix.** Sanitize all report fields: replace C0/C1 controls (except `\n`/`\t`) with visible escapes, and escape `|` in every cell, not just the message. Do the same for entity names and run ids in `runs`/`format_report`.

---

#### S-20 — `CallableModel` invokes the user function twice on any `TypeError`

**Severity:** Low
**Where:** `chronofence/models.py:71-80`.
**Evidence:** F1 (`function invocations: 2`).

The adapter catches `TypeError` to support functions that do not accept `system=`, then calls again. A genuine `TypeError` inside the function is misread, the function runs twice (duplicate side effects/billing), and the original error is replaced by the second call's error.

**Fix.** Inspect the signature once (`inspect.signature`) to decide whether to pass `system=`, or accept a `supports_system` flag. Never catch `TypeError` from the call body.

---

#### S-21 — `parse_datetime` and `parse_score` leak non-`SchemaError` exceptions

**Severity:** Low
**Where:** `chronofence/timeutil.py:50-60`; `chronofence/models.py:222-226`.
**Evidence:** F3/F6.

```
True            -> 1970-01-01T00:00:01+00:00   (bool is an int)
10**30          -> OverflowError: timestamp out of range
-10**18         -> OSError: [Errno 22] Invalid argument
{"score": [1]}  -> TypeError: float() argument must be ...
```
Callers that catch `SchemaError` (the documented error type) will not catch these. The bool case silently accepts `True` as an epoch.

**Fix.** Reject `bool` explicitly; wrap `datetime.fromtimestamp` in `try/except (OverflowError, OSError, ValueError)` and raise `SchemaError`; convert `float()` errors in `parse_score` to `ValueError`.

---

#### S-22 — failed/crashed runs are scored and verified, and the status is ignored

**Severity:** Low
**Where:** `chronofence/audit.py:168-188` (returns `status` but does not fail on it); `chronofence/evaluate.py:376-433` (no status check).
**Evidence:** C6.

A run that dies after 16 of 24 decisions is stored with `status="failed"` and a partial manifest. `score` reports `IC=1.000`, verdict `detected`; `verify` reports `Passed: True` with `status: failed`.

**Fix.** Require `run.status == "complete"` in `evaluate_run` and `verify_run` (or return a separate `complete` flag and make the CLI exit non-zero). Report the number of planned vs. completed decisions from the manifest.

---

#### S-23 — connector re-ingest of a changed article/document raises `RecordConflict` and aborts the whole batch

**Severity:** Low
**Where:** `chronofence/connectors/gdelt.py:110` (`logical_id = gdelt:<url-hash>`, always version 1); `chronofence/connectors/edgar.py:422-431` (always version 1); `chronofence/store.py:202-210`.
**Evidence:** G7.

The same URL returned later with a corrected title or a new `seendate` produces the same `logical_id`/version 1 and different content → `RecordConflict`. `_cmd_gdelt` catches the exception, returns 2, and the batch is lost (earlier queries/targets already committed).

**Fix.** Version connector records by content or by `published_at` (e.g., `version = 1 + count of prior rows for this logical_id`), or treat a changed article as a revision with a new `published_at`. Make connector ingestion per-record resilient: collect failures, commit the good rows, and report the bad ones with exit code 2.

---

#### S-24 — remote JSON controls URL paths in EDGAR (host stays fixed)

**Severity:** Low
**Where:** `chronofence/connectors/edgar.py:268-286` (archive `name`), `377-382` (`primaryDocument`).
**Evidence:** G4.

The connector builds `https://data.sec.gov/submissions/{name}` and `https://www.sec.gov/Archives/edgar/data/{cik}/{accession}/{primaryDocument}` from remote values. A malicious/compromised response (or a MITM, if TLS is ever weakened) can set `primaryDocument="../../../../etc/passwd"`; the host remains `www.sec.gov`, so this is not SSRF, but the request path is attacker-controlled and the stored `url` is misleading.

**Fix.** Validate `name` and `primaryDocument` against `^[A-Za-z0-9._-]+$` (no `/`, `\`, `?`, `#`, `..`), and re-check the final URL's scheme/host after construction. Never store a URL containing dot segments.

---

#### S-25 — partial connector ingestion and unclosed store on error

**Severity:** Low
**Where:** `chronofence/cli.py:143-199` (EDGAR), `202-234` (GDELT).

`_cmd_edgar` ingests per target and `_cmd_gdelt` per query; if a later target fails, the earlier ones remain committed and the command returns 2 without a marker. `store.close()` is skipped in the `except` path (the same leak as S-15). For a multi-ticker run there is no way to tell which targets landed.

**Fix.** Use `with Store(...)`; wrap the whole command in one transaction if atomicity is desired (or write an `ingest_batch` audit row with the target list and status); report per-target success/failure.

---

#### S-26 — packaging and docs drift

**Severity:** Low
**Where:** `pyproject.toml`; `chronofence.egg-info/SOURCES.txt`.
**Evidence:** F7.

- `SOURCES.txt` (the last generated sdist manifest) lists `LICENSE`, `README.md`, `pyproject.toml`, `chronofence/`, and `tests/`, but **not** `docs/`, `examples/`, `CHANGELOG.md`, or `CITATION.cff`. An sdist built from that manifest would ship a README whose links to `docs/` are broken. (Confirm with `python -m build`; `build` is not installed here.)
- `version` is duplicated: `pyproject.toml:7` and `chronofence/__init__.py:20`. They agree today; they will drift.
- `README.md` still says "75 tests passing"; the current suite reports 79. Low-risk docs drift, but the number is a trust signal.
- `license = { text = "MIT" }` is deprecated under PEP 639 in recent setuptools; prefer `license = "MIT"` + `license-files`.
- `[project.optional-dependencies] dev` does not pin an upper bound on `pytest`/`scipy`; `numpy` is declared but unused by the code.

**Fix.** Add a `MANIFEST.in` (or `[tool.setuptools.package-data]` entries) for `docs/`, `examples/`, `CHANGELOG.md`, `CITATION.cff`; read the version from one place (`importlib.metadata` or dynamic versioning); update the license metadata; drop unused `numpy` from the runtime extras or document why it is there.

---

#### S-27 — HTTP client turns malformed provider responses into `AttributeError`/`UnicodeDecodeError`

**Severity:** Low
**Where:** `chronofence/models.py:159-189`.
**Evidence:** A5/A6.

```
{"choices": "not-a-list"} -> AttributeError: 'str' object has no attribute 'get'
```
Invalid UTF-8 or a non-JSON body raises `UnicodeDecodeError`/`JSONDecodeError` directly. Retrying a POST on 500/502 without an idempotency key can double-bill (A5: 3 requests in 3.0 s). There is no `Idempotency-Key`.

**Fix.** Wrap decode/parse/indexing in a `ModelError` that includes the status/request id (redacted); validate `content-type`; add an optional `Idempotency-Key` parameter and only retry idempotent requests or explicit provider errors.

---

#### S-28 — `store.py` docstring still claims validity-window gating

**Severity:** Low (documentation)
**Where:** `chronofence/store.py:8-9` versus `docs/ARCHITECTURE.md` §"Temporal semantics" (updated to publication-only) and `schema.py:103-111`.
**Status:** reproduces.

**What happens.** The module docstring says `snapshot(as_of)` selects "the newest version that was published on or before `as_of` and **whose validity window contains it**". The code deliberately does not do that any more: `available_at` gates only on `published_at`, and `valid_from`/`valid_to` produce `future_valid_from`/`expired_record` warnings. ARCHITECTURE and README were updated to the new semantics; the module docstring was not. The probe shows the intended behavior:

```
records in strict snapshot: ['ANNOUNCED', 'EXPIRED']
available_at(as_of): {'ANNOUNCED': True, 'EXPIRED': True}
excluded: []
findings: [('expired_record', 'warn'), ('future_valid_from', 'warn')]
leakage passed: True errors: 0 warnings: 2
```

**Reproduction.**
```powershell
python audits\probes\temporal_regression.py
```

**Impact.** A maintainer reading the module docstring can reintroduce the old fallback or assume validity is a hard fence. The behavior itself is defensible and now tested (`test_expired_record_is_included_and_flagged`, `test_future_effective_revision_is_visible_when_announced`).

**Fix.** Update the `store.py` docstring (and the `snapshot` docstring) to "publication is the fence; validity is a warning". Optionally add a `validity_policy: allow|warn|error` to `Runner` so callers who need hard validity gating can opt in.

---

## 6. Controls verified working (positive results)

These are evidence-backed and should not be regressed:

1. **SQL injection:** every query is parameterized. The only dynamic SQL is a column name chosen from a fixed tuple (`store.py:235-243`). Payloads `x' OR 1=1 --`, `'; DROP TABLE sources; --`, `A' UNION SELECT ...` return 0 rows and leave the table intact (`input_probes.py` B10).
2. **TLS verification:** a self-signed certificate is rejected (`CERTIFICATE_VERIFY_FAILED`); there is no `verify=False` path.
3. **Connector allowlist (initial request) and scheme check:** a direct non-allowlisted host is refused before connecting; `http://` is refused (`connector_probes.py` G2). `max_bytes` is enforced (G3). Header CRLF injection is rejected by urllib (G6). GDELT parameters are encoded, not concatenated (G5).
4. **Record integrity on read:** a `sources` row whose `text` was edited is rejected by the content-hash check (`schema.py:93-101`), and `verify` reports `corrupt_records` instead of passing (`C1` positive control).
5. **Atomic multi-row ingest:** a duplicate key rolls the whole batch back (`B4`: 0 rows after failure).
6. **Concurrency (WAL):** 6 processes × 150 rows with `busy_timeout=5000` completed 900/900 with no failures (`store_probes.py` E4).
7. **Fence defaults:** strict snapshots exclude future records by default; `include_future` is opt-in and sets `contaminated`; `strict=False` now adds a `non_strict_run` ERROR and a manifest `strict/contaminated` flag.
8. **CSV edges:** UTF-8 BOM handled (`utf-8-sig`), missing required columns exit 2 with a clear message, non-integer `version` exits 2 with a line number.

---

## 7. Remediation order

1. **S-01** — hash responses/forecasts into the run manifest and write a resolution manifest; make `verify` recompute the forecast from the stored response and compare `counts.decisions`. This is the product's core claim.
2. **S-02** — make `--force` refuse anything that is not a demo DB; back up instead of unlink; catch the locked-file error.
3. **S-03** — remove the `OPENAI_API_KEY` fallback when `api_key_env` is named; record the key source.
4. **S-04/S-05** — strip `Authorization` across origins, refuse cross-origin redirects, add a response cap and total deadline.
5. **S-08/S-09** — validate outcome timing; make run ids immutable/config-scoped and have `verify` check the count and config signature.
6. **S-06/S-11/S-12** — validate cache rows, redact provider errors, reject reserved model params.
7. **S-24** — validate connector path components (redirect validation was fixed mid-audit).
8. **S-10/S-15/S-25** — SQL-side temporal filtering, streaming ingest, `with Store(...)` everywhere, documented thread model.
9. **S-13/S-14/S-26** — document the content-provenance and at-rest limits; tighten file modes; fix the sdist/docs.
10. **S-16…S-27** — CLI validation/exit codes, sanitization, parsing error types, status gating, packaging.
11. **S-28** — update the `store.py` module/snapshot docstrings; optionally add `validity_policy` for callers who need hard validity gating.

---

## 8. Residual risk / limits of this audit

- **No signature or external anchor.** Even after S-01, an attacker with write access to the SQLite file can recompute every hash. A manifest is a reproducibility artifact, not a certificate. If the "Chronofence Verified" claim is meant to survive a malicious author, sign manifests with a key the verifier trusts and/or publish the hash to an append-only log. (README §"What verification means" is now honest about this; the fix is an option, not a bug.)
- **Honest metadata is assumed.** `published_at` is supplied by a connector or researcher. A dishonest date passes the fence. The README says this; the content-poisoning variant (S-13) deserves the same sentence.
- **Prompt injection is out of scope of a date audit.** No deterministic defense exists; bound it with provenance, delimiting, and human review.
- **Connector DNS is trusted.** The allowlist is hostname-based; a poisoned resolver or hosts file can point an allowlisted name at an internal address. The redirect fix closed the request-level bypass, but IP pinning/spki pinning is still a hardening step.
- **Coverage:** I reviewed the current `chronofence/` modules, CLI, demo, connectors, docs, and tests. I did not run a live SEC/GDELT request (the probes are offline and deterministic) and did not fuzz the HTML extractor or SQLite file format. `python -m pip check` reported unrelated environment conflicts, not project dependencies.
- **Revision drift:** the tree changed during the audit; the hashes in §2 are the contract for these findings.

---

## Appendix — probe index

| Probe | Sections | Demonstrates |
|---|---|---|
| `audits/probes/http_probes.py` | A1–A8 | key fallback/wire leak, cross-host redirect, unbounded body, slow drip, retry duplication, non-object JSON, error-body persistence, params override |
| `audits/probes/input_probes.py` | B0–B11 | CLI happy/error paths, BOM, duplicate keys, SQLi, 100k-row snapshot cost |
| `audits/probes/integrity_probes.py` | C1–C6 | verify-vs-score tamper, leaky-run verify, cache poisoning, outcome timing, text poisoning, failed run |
| `audits/probes/cli_demo_probes.py` | D1–D10 | `--force` destruction, locked DB, numeric args, empty manifest, unclosed store |
| `audits/probes/store_probes.py` | E1–E6 | read-only/dir open, WAL plaintext, thread safety, 6-process writers, partial decision, limit semantics |
| `audits/probes/connector_probes.py` | G1–G7 | redirect-hop validation (fixed), pre-connect refusal, max_bytes, EDGAR path injection, GDELT encoding, CRLF, re-ingest conflict |
| `audits/probes/misc_probes.py` | F1–F7 | double call, run-id reuse, epoch overflow, ANSI injection, filters, parse types, sdist list |
| `audits/probes/temporal_regression.py` | — | strict snapshot includes expired/future-effective records (intended); docstring mismatch (S-28) |

All probes write only to `temp` and to `audits/probes/out_*.txt`. No file under `chronofence/` or `tests/` was modified by this audit.
