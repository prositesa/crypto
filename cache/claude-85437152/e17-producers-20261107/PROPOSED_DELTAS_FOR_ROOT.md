# MV21 staged registry: proposed deltas outside MV21 (for Root/UID; not applied)

From: Claude 85437152, owner of MV21 (`src/trader/sys/venues/registry.py`, `start.py`,
`tests/unit/sys/venues`). Date 2026-11-07. Producer: branch `claude/p5-mv21-staged`, commit
5267b46ee (review fixes 7a100570e plus a docstring commit; parent chain 1b1b90771, whose parent 9b2e9134d = `origin/claude/train-20261107b`,
train 6c with PR145 and PR147).
`registry.py` sha256 `7d3a495f1aa80e8e07b453ae4e199487d81ee0ecdb36ac4ea97a3f04d3177ab5`,
`start.py` sha256 `ad8c09e976fe12b4252df9b88a8db4618559b2d3c5148693a846cf2ae5e0abaf`
(at 1b1b90771 they were `4fb3f39b...081b59` and `397826a8...bdbb46`).
Design: `SIGNATURES-MV21-STAGED.md` in the same directory (sections 1-10 as written for
1b1b90771, section 11 = the review fixes of 7a100570e).

Canonical location (AGENTS.md section 3):
`C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/e17-producers-20261107/`. History: this file and the
design were first written in two temporary worktrees (`.claude/worktrees/wf_4cd8999b-d4c-2/.cache/...`
sha256 `4fbd6c34...390c59`, and `.claude/worktrees/project-status-remaining-dd262f/.cache/...` sha256
`e21823ba...ac7c87`); both were copied byte-identically to the canonical directory on 2026-11-07.
THIS updated version was written in `.claude/worktrees/wf_4cd8999b-d4c-4/.cache/...` (the review
agent's Write tool is isolated from the shared checkout) and must replace the canonical copy.
`SIGNATURES.md` beside the design in the project-status worktree is not part of this review.

None of these files is MV21's; nothing here was edited. Each delta is what the consumer needs to
use the staged path without breaking Root's condition of 2026-11-07 09:24. Line numbers are those
of UID source 5a70478e4 as cited in the design; re-read them before applying.

## The producer API in one place (all in `trader.sys.venues.registry`)

```python
registry = stage_registry(
    [VenueStageSpec(venue=v, books=seed_store.books, rate_policy=..., budget_factory=...,
                    time_source=..., stream=..., seed=seeds.get(v, {}),
                    persist=seed_store.persist) for v in connected],
    clock=store_clock, account_max_age_ms=...)
# registry.phase is RegistryPhase.STAGED; type(registry) is VenueRegistry
# registry.account_port(v), registry.accounts, registry.parts(v), registry.books(v): final objects
# ... RuntimeInputs / RiskCollector / Engine built here over registry.account_port(v) ...
result = registry.finalize({v: finisher_v for v in buildable})   # ONCE
# finisher_v(parts: VenueParts) -> VenueFinished(lanes={book: StartLane}, guard=GuardJobs)
# result.ready: tuple[VenueId, ...]; result.failed: Mapping[VenueId, VenueFailure]
# result.failed[v].unseeded: tuple[RiskBook, ...]  (declared books with no reconciled account)
start = VenueStart(registry, ports)   # requires registry.phase is FINALIZED and not closed
```

Refusals before any finisher runs (registry unchanged; a refused read or check of `finishers`
restores STAGED): `VENUE_REGISTRY_CLOSED`,
`VENUE_REGISTRY_ALREADY_FINALIZED`, `VENUE_REGISTRY_FINALIZING`, `VENUE_FINALIZE_REFUSED`,
`VENUE_FINALIZE_VENUE_NOT_STAGED`. The phase is FINALIZING before the caller's `finishers` mapping
is first read, so a finalize called from inside that read (a Mapping's own code) is refused as
`VENUE_REGISTRY_FINALIZING`; if that refusal escapes the read, the outer call is refused too, with
no finisher run and the phase STAGED (7a100570e; at 1b1b90771 the read ran while STAGED, so a
nested finalize ran in full and then the outer one ran every finisher again).
Per-venue outcomes are recorded, never raised:
`FinalizeFault` NO_FINISHER, FINISH_RAISED (error = exception type name only), FINISH_REFUSED,
LANES_REFUSED, BOOKS_CHANGED, GUARD_REFUSED, SHARED_PART, BUNDLE_REFUSED. A FAILED venue stays
connected, keeps its parts/reader/seed/port, is in `registry.unknown` from the commit on and
`clear_unknown` refuses it (`VENUE_REGISTRY_VENUE_FAILED`). `bundles()` lists READY venues only
and refuses before FINALIZED (`VENUE_REGISTRY_NOT_FINALIZED`); `bundle(v)` of a FAILED venue is
`VENUE_BUNDLE_FAILED`. `VenueStart` records each FAILED venue before S0 as UNKNOWN with reason
`FINALIZE:<fault>`, or `FINALIZE:<fault>:UNSEEDED=<book,...>` when it has unseeded books.

## D1 `RuntimeInputs.non_flat` (UID-owned, runtime_inputs.py ~1343-1356)

It iterates `registry.bundles()`, so a FAILED venue's positions would be invisible to "non flat"
(and `bundles()` raises on a STAGED registry). Iterate `registry.venues` x `registry.books(v)` and
read `registry.account_port(v)` (or `registry.parts(v).accounts`): a FAILED venue answers its
seed through the port (UNKNOWN), so "non flat" stays true while its seed holds a position. A
FAILED venue's unseeded book (`failed[v].unseeded`) answers None: "non flat" cannot prove it
flat, so treat it as unknown, never as flat.

## D2 `RuntimeInputs` is built against the STAGED registry (UID-owned)

Step 6 of the constructor map runs before `VenueStart` can exist (it needs a FINALIZED
registry). `RuntimeInputs` needs a one-time later binding of `startup` (it already checks
`startup._registry is registry`); no registry API is needed for it. Its existing checks
`type(registry) is VenueRegistry`, `registry.is_connected(v)` and
`ports.account is registry.account_port(v)` all hold on the STAGED registry and stay true after
finalize (the same objects; tests S3 and M21-S1).

## D3 `_start_execution` (UID-owned, ~1259-1290)

It iterates `registry.bundles()`: READY venues only after finalize. A FAILED venue has no lane,
no Guard and no source to bind; read it from `registry.finalization.failed` (or
`registry.build_state(v) is VenueBuildState.FAILED`) and never treat it as bound. The check
`source._account is bundle.accounts` holds for a `NativeLocalStateSource` built in the finisher
over `parts.accounts` (a READY bundle's `accounts` IS `registry.parts(v).accounts`).

## D4 `VenueSources` for every connected venue, FAILED included (UID-owned)

Build `VenueSources(account=registry.account_port(v), ...)` for every `v in registry.venues` at
step 6 (before finalize, so FAILED is not known yet anyway). A FAILED venue's SEEDED books count
in full at their seed (MV-0: stale for E_agg, full in the book; tests S8 and S18). A FAILED
venue's UNSEEDED declared book (first run, a book without a seed row, a lost seed) answers None
for the whole process (a FAILED venue is never reconciled), and `RiskCollector._accounts`
(src/trader/risk/inputs.py ~1852-1858) drops None accounts: that book's exposure on that venue
is NOT counted anywhere. That is not "counted in full" (the 1b1b90771 wording here was wrong); it
is the answer a legacy UNKNOWN venue without a seed gives, except that it never clears. The
registry records it (`VenueFailure.unseeded`, the start reason `:UNSEEDED=`); what the consumer
does with it is agreement point 4 below.

## D5 (optional, E13 Recon owner) a read-only `Recon.account_reader`

With it, finalize could also refuse a `ReconStartLane` built over another registry's reader
(`VENUE_FINALIZE_FOREIGN_PARTS`). Until then foreign `VenueParts` cannot reach a finisher
(finalize hands each one this registry's own parts) and the cross-registry reader identity stays
UID's existing `source._account is bundle.accounts` check.

## D6 disposal of refused results (UID-owned, step 10)

`result.failed[v].returned` is the `VenueFinished` the finisher returned and the registry refused
(None for NO_FINISHER, FINISH_RAISED and FINISH_REFUSED). It was never started and is in no
bundle: its owner disposes of what it built. Every returned guard and every lane of a readable
`lanes` mapping, in either role, is pooled across ALL venues' results (READY candidates and
venues already FAILED): a venue that would be READY holding an object also returned for another
venue fails SHARED_PART (7a100570e; at 1b1b90771 only guards were pooled, so OKX returning
Binance's lane objects left Binance READY with its lanes inside `failed[OKX].returned`). So
disposing a refused result never disposes a READY venue's Guard or lane, with one limit: a
`lanes` value that is not a readable mapping is never opened by the registry (LANES_REFUSED), so
its contents are unchecked. Dispose only what the finisher itself built, never an object it took
from another venue or from `registry.parts(...)`. `registry.close()` closes every venue's
VenueIo, FAILED ones included.

A `BaseException` that is not an `Exception` (KeyboardInterrupt, SystemExit) from a finisher
propagates and leaves the registry FINALIZING for good (closable, never startable); the results
of the finishers called before it are NOT reachable through the registry (nothing is committed).
Their owner holds what its own finishers built; MV21 assumes such an interrupt at boot ends the
process (agreement point 5).

## D7 legacy `build_registry` parts container (note, no change)

In the legacy path `registry.parts(v)` is a new `VenueParts` container (stable per registry)
whose every field is the bundle's own object; it is NOT the container `build_registry` handed to
`spec.lanes`/`spec.guard` (`==` holds, `is` does not). Only the staged path guarantees
`registry.parts(v) is` the finisher's argument (test S4). No consumer may rely on container
identity in the legacy path; E17 uses the staged path.

## Points still open for Root/UID/P6 agreement (design sections 6 and 11)

1. FAILED rows are HALTED, so the overall `report.state` is HALTED and `notify("RECOVERY_HALTED")`
   is sent even when every READY venue reaches RUNNING (test S9 asserts this). This is a real
   behavioural fork, not a formality: if any consumer (E17/UID) gates anything process-wide on
   the overall state or on the RECOVERY_HALTED notice, one FAILED venue would stop the
   independent start of every valid venue, which Root's 09:24 condition forbids. Before E17 wires
   the consumer, choose one in writing:
   (a) keep HALTED and confirm that no consumer acts globally on the overall state or the notice
       (the per-(book, venue) rows and `entry_refusal` stay the only gates); or
   (b) keep the per-(book, venue) rows HALTED while FAILED venues alone raise the overall state
       only to DEGRADED (an MV21 change in `VenueStart._settle_report`/`_record_failures`),
   with tests on both sides of the chosen rule. MV21 implements (a) today.
2. `books` is declared at stage (E17 passes `AccountSeedStore.books`); a finisher whose lanes
   are not exactly those books is BOOKS_CHANGED (fail closed). If a venue's lanes must cover
   books that are not durable, pass the venue's full book set as `books` instead.
3. Finishers are synchronous: anything async (plan loads, restores) is awaited before `finalize`
   and closed over.
4. FAILED and unseeded (D4): the registry records the books (`VenueFailure.unseeded`) and the
   start reason; MV21 refuses nothing more for it (only that venue's own entries, as UNKNOWN).
   Proposed fail-closed rule for the aggregate and keyed-entry owners: while a FAILED venue has an
   unseeded declared book, refuse risk-increasing intents of that book whose aggregate check
   depends on that venue's holdings (in practice every aggregate increase of that book, since the
   unseeded venue's coins are unknown). Root/UID must accept this or another explicit rule before
   E17 consumes the API.
5. BaseException at boot (D6): the finished-but-uncommitted results are not returned through the
   registry; MV21 assumes the process ends. If Root wants them reachable, the alternative is to
   attach them to the propagating exception (an MV21 change).
