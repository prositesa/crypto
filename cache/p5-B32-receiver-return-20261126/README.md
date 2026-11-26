# B32 receiver/return candidate — source-only, not qualifying

Claim: `75df2556d44a9ff30c742061435d83bcc34b2d13`; sole extra caller authorization:
`422443d189c4239e71973704902cb12b300eb238`.

The actual B32 result remains **2115 PASS / 7 FAIL / 2485.9s**; archive
`cd8c86e017547c97432afc94fbce9d61c155d77b46d362e0030cdb3385fd4446`.
Original evidence is retained at the immutable source paths and hash-listed in `manifest.json`.
No product runtime, Linux check, router/SSH operation, new acceptance case or tracked source edit
was performed by this helper. The original native 5s result remains RED independently.

## Changes and custody

1. **RC20 primary-effect debt READ:** actual B32 returned `PAPER_PRIMARY_EFFECT_RETURN_CHANGED`
   after the physical read. This compound message does not identify its failed operand;
   none is guessed or removed. Source previously captured financial Root/machine before an
   awaited Writer read without admission. Candidate takes the existing PAPER admission
   inside the original once-captured read timeout, captures Root/machine while admitted,
   performs exactly one original Writer read, then retains all original source/actor/task,
   financial Root, machine and deadline checks before releasing admission. This prevents
   legitimate financial publication from interleaving with that coherent read. Source-owned
   admission requires removing the one existing external admitted debt read in
   `test_default_paper_full_path._actual_ioc_terminal`; its runtime check, original outer
   timeout/deadline and every terminal/debt assertion remain. An AST call-site inventory
   plus caller inspection found no other enclosing admission. Source APIs/signatures stay.

2. **Captured RC20 peer failure:** B32 stderr proves the optional all-symbol public
   `/fapi/v1/ticker/24hr` query `{}` reached a fixture that asserted BTC-only query.
   The fixture still strictly accepts only `{}` or `{"symbol":"BTCUSDT"}` and GET. Its
   existing single-symbol five-field response is unchanged. The optional all-symbol route
   now returns an array for the fixture's declared USD-M universe, including every field
   required by the actual `_trade_ticker24h` parser. It adds no request or retry and preserves
   exact prior-route restoration. Actual malformed/unknown queries still fail.

3. **Completion first refusal:** physical `_primary_effect_completions` resolves a row's
   referenced publication to a genuine debt before the shared completion checker; a
   completion pointing at a non-debt publication is therefore `...ORPHANED` on both enum
   and write paths. Only that exact hostile-row oracle changes from `...UNVERIFIED`.
   Physical malformed row mutations/refusals and the remaining product refusal assertions
   remain intact. No production completion behavior changes.

4. **Deliberate clock invalidation/recollection:** actual case5 has two original `_decide`
   entries and `STALE_MARKET_DATA` notes naming PAPER guard facts. The direct intake fixture
   omitted the existing production `retry_observation` financial MARKET observation.
   Candidate installs that existing observation with one functional deadline, at the
   engine's existing bounded Stale boundary, outside admission after the first Work retires.
   The stream remains live, current cached public refresh remains the collector's job,
   freshness limits stay, and the original first-Stale/new-FULL/retirement oracles stay.

5. **Genuine post-FULL source failure:** actual dispatch catches the native source exception
   and classifies the uncertain write INDETERMINATE; subsequent settlement correctly refuses
   the closed runtime with `PAPER_RUNTIME_LIFETIME_CHANGED`. The test now expects this exact
   public refusal and separately proves the original `_PostFullSourceError` object's custody
   in BOTH `runtime._failure` and `economic.failures`. It passes that original object to the
   existing physical-account/retire verifier, which also records `case.close_error`, so
   teardown does not replace the expected outer debt with another lifetime refusal. The
   committed SENT/ACKED/zero-quantity state, physical Work account/retire count, retained
   operation/issued/result/cursor and outer `PAPER_ECONOMIC_UNRETIRED_OPERATION_DEBT` assertions
   remain. No failure, operation or retained physical debt is cleared or called successful.

## Static evidence

`static/report.json`: AST, Ruff formatter and Ruff lint GREEN for all five candidate files;
fresh strict shadow Mypy GREEN, **5 source files**, no incremental cache (`os.devnull`).
Original tracked source SHA was unchanged before/after each static check. Initial direct
tool invocations hit host ctypes DLL/cache-directory ACL failures; the existing stdin Ruff
and null-cache strict Mypy recipe resolved these without tooling/source changes.

`candidate.patch` is the full five-file patch. `manifest.json` records before/candidate
SHA-256, blob identities, patch SHA and forward/reverse preimage checks. Parent owns
adoption, one integrated independent source review, meaningful Linux failed-case checks,
qualifying whole gates and native acceptance. Static GREEN is not phase acceptance.

Suggested measured lesson for adoption: an enumerator that joins physical debt with the
current machine must own its publication admission for the whole once-deadlined read;
moving this ownership into Source also requires removing the one caller-held instance.
Tests must assert the real first physical refusal and preserve original failure custody
separately from public dispatch classification. Keep approved retry observation at the
actual Stale boundary instead of widening market freshness.
