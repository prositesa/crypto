# MV21 staged registry: proposed deltas outside MV21 (for Root/UID; not applied)

From: Claude 85437152, owner of MV21 (`src/trader/sys/venues/registry.py`, `start.py`,
`tests/unit/sys/venues`). Date 2026-11-07. Producer: branch `claude/p5-mv21-staged`, commit
1b1b90771 (parent 9b2e9134d = `origin/claude/train-20261107b`, train 6c with PR145 and PR147).
`registry.py` sha256 `4fb3f39b6825aad5bffc82142dcc9dd10694c2f11d264eae5dac12b520081b59`,
`start.py` sha256 `397826a8a8fe3baacb07126f721367cb00cfe6905b9596d4be21671020bdbb46`.
Design: `SIGNATURES-MV21-STAGED.md` (sections 1-9 plus section 10, implementation notes), kept at
`C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f/.cache/claude-85437152/e17-producers-20261107/`.
Intended canonical location of this file:
`C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/e17-producers-20261107/PROPOSED_DELTAS_FOR_ROOT.md`
(written here, in the implementing worktree's ignored `.cache`, because that agent was isolated
from the shared checkout).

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
start = VenueStart(registry, ports)   # requires registry.phase is FINALIZED and not closed
```

Refusals before any finisher runs (registry unchanged): `VENUE_REGISTRY_CLOSED`,
`VENUE_REGISTRY_ALREADY_FINALIZED`, `VENUE_REGISTRY_FINALIZING`, `VENUE_FINALIZE_REFUSED`,
`VENUE_FINALIZE_VENUE_NOT_STAGED`. Per-venue outcomes are recorded, never raised:
`FinalizeFault` NO_FINISHER, FINISH_RAISED (error = exception type name only), FINISH_REFUSED,
LANES_REFUSED, BOOKS_CHANGED, GUARD_REFUSED, SHARED_PART, BUNDLE_REFUSED. A FAILED venue stays
connected, keeps its parts/reader/seed/port, is in `registry.unknown` from the commit on and
`clear_unknown` refuses it (`VENUE_REGISTRY_VENUE_FAILED`). `bundles()` lists READY venues only
and refuses before FINALIZED (`VENUE_REGISTRY_NOT_FINALIZED`); `bundle(v)` of a FAILED venue is
`VENUE_BUNDLE_FAILED`.

## D1 `RuntimeInputs.non_flat` (UID-owned, runtime_inputs.py ~1343-1356)

It iterates `registry.bundles()`, so a FAILED venue's positions would be invisible to "non flat"
(and `bundles()` raises on a STAGED registry). Iterate `registry.venues` x `registry.books(v)` and
read `registry.account_port(v)` (or `registry.parts(v).accounts`): a FAILED venue answers its
seed through the port (UNKNOWN), so "non flat" stays true while its seed holds a position.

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
step 6 (before finalize, so FAILED is not known yet anyway). A FAILED venue's exposure counts in
full at its seed (MV-0: stale for E_agg, full in the book; tests S8 and S18).

## D5 (optional, E13 Recon owner) a read-only `Recon.account_reader`

With it, finalize could also refuse a `ReconStartLane` built over another registry's reader
(`VENUE_FINALIZE_FOREIGN_PARTS`). Until then foreign `VenueParts` cannot reach a finisher
(finalize hands each one this registry's own parts) and the cross-registry reader identity stays
UID's existing `source._account is bundle.accounts` check.

## D6 disposal of refused results (UID-owned, step 10)

`result.failed[v].returned` is the `VenueFinished` the finisher returned and the registry refused
(None for NO_FINISHER, FINISH_RAISED and FINISH_REFUSED). It was never started and is in no
bundle: its owner disposes of what it built. A guard object returned for two venues makes every
venue that would have been READY with it fail SHARED_PART, so disposing a refused result never
disposes a READY venue's Guard. `registry.close()` closes every venue's VenueIo, FAILED ones
included; a registry left FINALIZING by a BaseException (KeyboardInterrupt, SystemExit) is
closable and never startable.

## Points still open for Root/UID/P6 agreement (design section 6)

1. FAILED rows are HALTED (overall start HALTED, `notify("RECOVERY_HALTED")`), not DEGRADED:
   the venue has neither reconciliation nor an in-process protective actor. Changing it is the
   one `report.states` assignment in `VenueStart._record_failures`.
2. `books` is declared at stage (E17 passes `AccountSeedStore.books`); a finisher whose lanes
   are not exactly those books is BOOKS_CHANGED (fail closed). If a venue's lanes must cover
   books that are not durable, pass the venue's full book set as `books` instead.
3. Finishers are synchronous: anything async (plan loads, restores) is awaited before `finalize`
   and closed over.
