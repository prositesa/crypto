# Finite first clock-bundle tests — read-only plan

Full API v2 `b3ffb7a1` / `aa6cae26` is coherent for the chosen additive prerequisite. There is no further finite test/API blocker from this read. Root adoption and the next synchronized claim must precede source/test work.

The exact scope is two NEW sources, `trader_domain/clock_service.py` and `trader/admin/ctl/clock_service.py`, plus NEW `tests/unit/ctl/test_clock_service.py`. No existing writer constructor or old helper changes now. L0 exposes neutral status/report/protocol types; admin composes the actual risk owner, unsigned raw client, native market client, one RTT window and one MeteredRest. This resolves the concrete import and unsigned/signed bootstrap seams without weakening architecture rules. A distinct explicit signer-equipped ReadClient is constructed only after the readonly owner facade exists; the raw client is never mutated into it.

The companion JSON defines twelve finite control groups CB01–CB12. First tests will use actual scripted transport responses and existing native `_TimeProbe`/`RestTimeSource`, real controller probes/CAS and genuine financial units. They will not patch financial answers, fabricate round results or donate an external estimator/controller/metered client. Explicit empty financial tuples are honest clock-only diagnostics, not a fake risk account.

The most important preservation cases are:

- Constructor and thin factory require all native inputs, perform no clock/HTTP/session calls, detach original settings/policy before repair, preserve actual budget objects and expose only a complete ready bundle. Early use/rebind/second init fails explicitly. Borrowed transport is never closed by a synchronous constructor failure.
- Sync refresh stays cold/no-warm-up through one actual MeteredRest. Parsed physical success adds one RTT even if sample validation or whole-root CAS later rejects it; raw failure adds none. Calibration/warm-up is outside that quality RTT window. The optional kept-session path discards exactly one warm-up, spends its existing weight and closes only the actual session; plain transport has no warm-up.
- Preserve warm-up429/418, nonrate remembered error, later good/stale/all-failed distinctions. A genuine stale candidate counts as a candidate, so it cannot revive an unrelated prior warm-up error. Counts partition honestly. Failure/rejected/failure/rejected/failure stops after five attempts with three failed and two rejected; only an actual install resets that physical failure streak.
- Use actual tasks for parent/child ContextVar ownership and pre-lease nested refusal. No inherited child can borrow a session or cold-fallback, and same-task nested measurement must fail before self-deadlock. Invalidation bypasses the measurement lease. Cancellation/close failure resets context and never rolls back prior installs or genuine newer controls.
- An actual session close exception/cancellation must also release the measurement lease: prove a subsequent refresh succeeds through fixed sync, not merely that the root value survived. A setup/open-session exception before a context token exists closes no nonexistent session. Strict report cloning checks the complete original OffsetEstimate graph before any repair.
- A real measured literal at host U=10,500,001ns and serverTime10ms yields offset−1ns and uncertainty500,000ns. Corrected time is10,500,000ns, market sum-floor10ms, existing Hub split-floor9ms and signing10ms. No raw sample import or normalized-floor shortcut is needed. Trace actual mono→UTC projection and the later extra UTC read, not an anchored substitute.
- Actual factory resources and distinct signed client must share native budgets/transport/invalidation, without hidden credentials or resets. L0 reports remain detached diagnostic values with native counts/enum/partition checks; they grant no authority.

## Five selected architecture controls

Linux should run only the new module plus the three existing tripwires and the two selected real-tree import-contract nodes listed in JSON. The latter share module-scoped `real_tree_run`, so there is ONE linter subprocess, not the full per-contract synthetic fixture catalogue.

Actual `tests/architecture/rules/linter.py` calls `lint_imports(no_cache=True,no_logo=True)` under the same interpreter, with `PYTHONPATH=<project>/src`, explicit bytecode suppression and UTF8 output. The two selected nodes read the real tree and pyproject; they never invoke `build_fixture_project`. The existing pinned b04 runner's RO `/repo`, writable `/repo/.cache` tmpfs and `/tmp` therefore have no source-level cache/network blocker. Keep Hypothesis home scratch, pytest basetemp and owned outer timeout/cleanup. The inner subprocess does not inherit the outer `-X pycache_prefix`; its `PYTHONDONTWRITEBYTECODE=1` is the actual bytecode protection. Actual package availability/graph verdicts are still measured-run obligations, not claimed here.

The new private ContextVar/measurement lock should be created in native initialization, not a mutable import-time global. Actual graph must remain admin→risk/marketdata/adapters and L0→L0. Marketdata cannot import any other core package, including risk or admin, even under TYPE_CHECKING.

## Future constructor inventory stays deferred

`runtime-clock-constructor-inventory.json` (`76ca5782`) records the literal current sites:14BinanceAdapter,3ClockSync,4HubParts and9legacyExchangeNow-helper calls. It is a later migration list only. No old constructor or test change/run belongs in this additive slice. Existing real keep-alive, scheduling and helper arithmetic evidence is reused; the newly completed171Windows/175Linux owner proof is not repeated.

No product import, source/test edit or runtime occurred for this plan. It grants no full writer closure, current ENTRY, round-wide continuity, corrected quality UTC, complete69/prelude, dispatch, durability or shutdown authority.
