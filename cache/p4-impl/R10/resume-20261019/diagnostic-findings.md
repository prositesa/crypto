# R10 first unfinished baseline diagnostic, 2026-10-19

Read-only delegated diagnosis of the SAME original main/chunk-B continuation. No source,
docs, memory, branch or router edits; no sync/commit and no R8/R9 tests. Only the first
unfinished entry positive control and the existing independent-verifier `_case` constructor
were executed. `test_verify_gates.py` imports `_case` from test_verify_independence.py;
it does not define a separate constructor.

Command (local Python3.14.6, requested existing .venv, isolated and no bytecode writes):

```powershell
.venv/Scripts/python.exe -I -B .cache/p4-impl/R10/resume-20261019/baseline_diagnostic.py
```

Structured output and before/after SHA256s of10 relevant source/fixture files are in
`baseline-diagnostic.json`. All10 hashes remained unchanged and all checkpoint-listed
R10 code/fixture hashes still match the paused checkpoint. Runtime function wrappers
only recorded failed require calls / returned gate reports; they returned the original
values unchanged and were restored before process exit. No fact, policy or gate was
repaired inside the diagnostic.

## Executed result

- `entry_case`: raw gates OPEN, codes=[], APPROVED quantity0.001, approval present and
  independent verify_approval=True. The latest positive fixture upgrade WORKS.
- Existing verifier `_case`: raw gate codes=[RISK.CALC_FAILURE]. The only failed
  `_GateRun.require` was instrument freshness, risk_evaluate.py825. Its instrument
  age is61,000,000,000ns but its explicit synthetic instrument_max_age_ns is10,000,000,000.
  All other recorded raw require calls passed. Constructing an APPROVED RiskVerdict
  with that CLOSED report correctly raises ValidationError. This reproduces the
  paused58-failure root cause; it is a stale positive test-policy fixture, not evidence
  that the production gate should change.

Minimal next root edit: in test_verify_independence._case, align the instrument age
setting with the existing explicit test policy used by entry_case (120,000,000,000ns).
Keep original source fact timestamps. Either reuse the synthetic test_gate_policy helper
or change only this fixture field; no production-policy relaxation, gate bypass or stamped
open report is warranted. First recheck `_case` construction/verify after that changed
fixture, then run the focused new gate/verifier tests with a new JUnit receipt. Reusing
the entry positive baseline above avoids an unchanged routine rerun.

## Additional source-inspection finding (not executed)

family_case creates make_market rows with sessions=None and sessions_as_of_utc_ns=None
even for TRADIFI_PERPETUAL. New test_engine_family_gates TradFi cases call approved_case
on that baseline BEFORE replacing the schedule, so they necessarily close SESSION_CLOSED
at `_GateRun.sessions`918-926. This is another missing positive fixture fact.

Minimal fixture change: supply a clearly synthetic REGULAR SessionSegment for the matching
spec.session_group spanning the injected now far past the preclose horizon (for example
now±one day), with an explicit fresh sessions_as_of_utc_ns, for TradFi positive family_case
only. Preserve the actual captured Saturday schedule in the subsequent negative test
unchanged; that real closure must remain a refusal. No family suite was run yet, so this
does not claim the rest of family sizing/verifier behavior is green.

The paused verifier global-P5 withdrawal and continuous TradFi-horizon mismatches remain
open implementation debts. Retimed replay, metadata/held-quality/source controls,
normalization/determinism, mutations and full Docker gate are still unfinished. This
diagnostic does not grant R10 acceptance or replace any required gate.
