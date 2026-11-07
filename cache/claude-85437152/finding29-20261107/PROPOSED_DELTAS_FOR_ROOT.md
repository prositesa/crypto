# Finding 29 (provider renewal busy isolation): deltas outside Claude's lease

Author: Claude 85437152 / win-naji, 2026-11-07. Branch `claude/p6-renewal-busy` (stacked on PR48
`claude/p6-attestd-runkinds` a5c2f3793; not PR48 itself; no PR opened). Intended canonical path:
`C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/finding29-20261107/PROPOSED_DELTAS_FOR_ROOT.md`
(the earlier copy in the temporary worktree wf_9d760673-d7e-1 is superseded by this file).

- RED commit c4c8dc65ea7eca05ccbd69210a04d6950b7a0db7 (tests only)
- FIX commit 3523229c58a8442f601c5c80f1fd8af1a7f21ade (coordinator + released pin chain)
- REVIEW-FIX commit 662da30e8 (full sha in `git log` of the branch): accept margin for retained
  rows, real anchored lease-parent chain in tests, FILE_CHANGED swap test, pin chain.

Changed bytes on the branch head (sha256; LF bytes as committed):

| file | before (PR48 a5c2f3793) | after (review fix) |
|---|---|---|
| deploy/router/brain_startup_coordinator.py | 1354689f8e0a3b00317fc172b6eb945da001b2ab5f5cd41afcd7492b8bc9041f | d911d5cceb44b3628ad9866683ecb379b65604926c37b94b4335639d60803240 |
| deploy/router/brain_clock_probe.py | 259b6ddff0f614e0e164498865614f6230748413c074484b558af55c678e9cf3 | bb56970b3adaaffae9bdf24d67bccc84cd2984644b32c1494a265e823c6ac060 |
| deploy/router/brain_root_policy.py | 4c8e992223b330f509f3fce6a710ca4d0d76fb93ce3b6932f8299513c08bed33 | fececfdcae4bc53a19c09a69158420c88e0a73942d2f9b2d4be93bfe8ac82e62 |
| tests/unit/deploy/test_brain_startup_coordinator.py | bd01e3acf6b58dfc8de1003440d291e448f824dbddf7ca9a280f8a8ae7f55e9d | new tests (see branch) |

The intermediate 3523229 values (coordinator 6b2128ba..., probe a741fb2b..., root_policy
8117190d...) are superseded; apply only the values above in the same parent merge that adopts
the branch head.

## 1. Pin deltas in files Claude does not hold (apply in the adopting parent merge)

1. `tests/unit/deploy/test_image_context.py:161` (Root took this whole file back under the 6-hour
   rule): `"brain_clock_probe.py": "259b6ddff0f614e0e164498865614f6230748413c074484b558af55c678e9cf3"`
   becomes `"bb56970b3adaaffae9bdf24d67bccc84cd2984644b32c1494a265e823c6ac060"`.
   Note: this test ALREADY FAILS at PR48 a5c2f3793 on the earlier `brain_account_operations.py`
   pin (expected f78985c0..., actual d9fb3477...; leg A f29-red-c4c8dc6-A). That failure hides the
   stale probe pin; once Root fixes the first assertion, the probe pin becomes a visible RED unless
   this delta is applied with it.
2. Native harness pins (standalone `__main__` fixtures; owners as recorded for those files):
   - `tests/unit/deploy/test_brain_clock_daemon_relay.py:49-57` `_PINS`
   - `tests/unit/deploy/test_brain_status_cancel_native.py:45-53` `_PINS`
   In both: `brain_startup_coordinator.py` -> `d911d5cc...3240`, `brain_clock_probe.py` ->
   `bb56970b...c060`, `brain_root_policy.py` -> `fececfdc...2e62`. Their `brain_root_policy.py`
   pin (0dd54309...) is ALREADY stale at PR48 a5c2f3793 (actual there 4c8e9922...), and their
   `brain_account_homes.py`/`brain_spawn_helper.py` pins should be rechecked by the owner too.
   These harnesses do not fail in the Docker pytest legs, so the legs do not show them.

## 2. Residuals the coordinator alone cannot close (files outside the lease)

a. Reverse collision (finding text): while a VERSION renewal probe holds
   `/run/brain/calls/<provider>.lock`, a concurrent attestd CALL for that provider is refused with
   "provider already active". Owner: helper/attestd (serialise VERSION renewal with attestd slot
   admission, or a typed busy refusal that attestd retries).
b. Check-then-probe window: the coordinator releases a free lease before the probe; a lease taken
   in between still fails the probe as an untyped `VERSION_MEDIATOR_FAILED`, which stays a global
   abort (the Kernel retries within version_frame_timeout_ms, and the next attempt sees the lease
   as busy). Closing it fully needs a closed busy code carried from brain_spawn_helper ->
   brain_startup -> supervisor_image (not leased).
c. Busy-row expiry edge (reworded after the review; the Kernel part is now handled in the lease).
   - Kernel/Root parent (handled by 662da30e8 for accepts within the margin): Root's own
     `read_installed_projection` (brain_startup_coordinator.py, STALE refusal when the row count
     drops) is called once by `supervisor_image.accept` and twice by
     `_recheck_account_operation_projection`; a refusal there raises
     `SupervisorError('IMAGE installation projection refused')`, `_installation_finish` sets
     `_installation_lease = None` (so `_require_installation` refuses every attestd/runner launch)
     and the just-published account-operation companion is retired. `coordinate_installed` now
     publishes a row it did not renew in this run only while
     `min(version_frame_timeout_ms, lead)` (5 s on the actual policy) is left; otherwise that
     provider is UNKNOWN (stricter than expiry; nothing extended or invented). Pinned by
     `test_busy_row_is_published_only_while_root_parent_accept_margin_remains`: the Root reader at
     published + margin accepts; one ns later it refuses STALE. Remaining bounded residual: a
     Kernel that accepts MORE than the margin after publication still meets the exact expiry once,
     and the next run (at most version_frame_timeout_ms later) drops the row. Root decides whether
     the Kernel should bound publish-to-accept explicitly.
   - Core consumer (`src/trader/sys/service/brain_installation.py`, row check near line 216): it
     refuses the WHOLE projection when any row is past the age. A busy row now leaves the
     published projection at the first run where less than the margin is left; Core can still
     see it expired between its actual expiry and that next publication (finish delay + Kernel
     retry <= version_frame_timeout_ms + run time, minus the margin). Options for the owners: Core
     drops only an expired provider instead of the whole projection, or the Kernel schedules the
     next operation at the earliest row expiry minus the margin. Pre-fix, the same CALL held ALL
     providers for the whole busy period, so this is a strict narrowing, not a new class.
d. The coordinator's own non-blocking LOCK_EX probe on a FREE lease is held for microseconds; an
   attestd resolve in exactly that window is refused once (same class as a).

## 3. Evidence (receipts with source identity before/after)

- leg A RED on c4c8dc6 (`.cache/integration/receipts/f29-red-c4c8dc6-A.json`,
  PROVEN_CLEAN_AND_UNCHANGED): 26 failed / 2958 passed = 14 new causal REDs + 12 pre-existing.
- leg A FIX on 3523229 (`f29-fix-3523229-A.json`) and leg B FIX on 3523229
  (`f29-fix-3523229-B.json`), both PROVEN_CLEAN_AND_UNCHANGED: 12 failed / 2972 passed; the 12
  are exactly the pre-existing PR48 a5c2f3793 failures (test_brain_root_policy x6,
  test_brain_spawn_helper x2, test_brain_version_startup legacy_model, test_image_context
  closed25, test_wrappers_static c3 doc, tests/architecture/test_status_current_scope).
- Review-fix legs on 662da30e8: section 4.

## 4. Review-fix legs on 662da30e8fbb087c43c66397a34541409201cf23

- leg A (`.cache/integration/receipts/f29-review-662da30-A.json`, PROVEN_CLEAN_AND_UNCHANGED):
  12 failed / 2975 passed (650 s). leg B (`f29-review-662da30-B.json`, PROVEN_CLEAN_AND_UNCHANGED):
  12 failed / 2975 passed (575 s). Scope tests/unit/deploy + tests/architecture. The 12 failures
  are exactly the pre-existing PR48 a5c2f3793 set listed in section 3; none is in
  test_brain_startup_coordinator.py. +3 passes against 3523229 = the three new tests (margin
  boundary x2, FILE_CHANGED swap x1).
- Static: ruff check, ruff format --check and mypy --strict clean on the four changed files.

Not claimed: router/ARM run, full gate, mutation, integrated review, PR48/phase acceptance.
