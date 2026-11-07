# MV21 staged registry: public signatures (design only, no source written)

Owner: Claude 85437152 (MV21: `src/trader/sys/venues/registry.py`, `start.py`, `tests/unit/sys/venues`).
Requested by Root/UID, HANDOFF row "E17 actual staged registry producer API", 2026-11-07, including
Root's construction/failure condition of 09:24. Implementation branch: `claude/p5-mv21-staged` from
`origin/claude/train-20261107b` (9b2e9134d, train 6c carrier with PR145 MV21 and PR147 seed store).

Inputs this design was written against (all re-hashed 2026-11-07):

| Input | sha256 |
|---|---|
| `src/trader/sys/venues/registry.py` at 9b2e9134d | `073149d32e9747a544ca4fff5be9c21db65512eaee897db793ef4431003f319e` (= UID pin) |
| `src/trader/sys/venues/start.py` at 9b2e9134d | `560d01cc8ddf5353b7302b1b01ddadb2cdf754b6a38219126968b39255ac7ff1` (= UID pin) |
| UID `ACTUAL_CTOR_CALL_ORDER_MAP.json` (head 5a70478e4) | `0fde87364914cb6c8aa08310ad1a27f11572d4cd8686d5f9984902e7886b1a8f` |
| `.cache/mv-design/PLAN.md` | `c3cc2d539ea348e4609eec26bca2d2456b88f57e715566206673696d74024619` (= UID pin) |
| `.cache/p5-design/PLAN.md` | `a370c67987028d9a8b2e08a17c580e2bc5d9d95d45710ef2bfa88b895616f85d` (= UID pin) |

Authority: MV PLAN task MV21 (lines 1632-1657), rule MV-0 (lines 351-354), section 4.6 (line 489);
P5 PLAN 7.6 (lines 891-912), AMENDMENT 4 E13 (line 2114). Consumer facts read from UID source
5a70478e4 `src/trader/sys/service/runtime_inputs.py`: `type(registry) is VenueRegistry`,
`registry.is_connected(venue)`, `ports.account is registry.account_port(venue)` (lines 1016, 1058-1062),
`startup._registry is registry` (1049-1053), `_start_execution` iterates `registry.bundles()` lanes
(1259-1290), `non_flat` iterates `registry.bundles()` (1343-1356).

## 0a. Root/UID decisions of 2026-11-07 12:51 on PR151 5267b46ee (binding)

1. Option (a) stays: per-row and overall HALTED plus RECOVERY_HALTED are truthful diagnostics; no consumer may stop
   independent healthy venues because of that aggregate label or notice. The per-book+venue startup/admission gates
   stay authoritative.
2. Unseeded rule ACCEPTED (fail closed): a FAILED venue with an unseeded declared book makes that book's aggregate
   UNKNOWN and refuses ALL aggregate increases in that book, healthy venues included; protective/reducing checks and
   unrelated known books are kept. None is never zero exposure or flat. (`VenueFailure.unseeded` is the producer fact;
   the consumer enforces the refusal.)
3. No exception-attached results API: the consumer's closure-owned resource ledger captures each allocation before a
   finisher can raise (BaseException included), drains physical cleanup, then rethrows the same interrupt; startup
   never continues with a FINALIZING registry and never disposes borrowed/shared objects.
4. Declared books come from `AccountSeedStore.books` only when they equal the complete venue scope, otherwise the full
   scope is passed; real async preparation is awaited before the synchronous finishers; no retry or
   finalize-after-failure.
5. UID owns D1-D4 and D6 (runtime_inputs.py, execution_bootstrap.py and the two consumer tests); D7 container
   identity only; no D5 API (P6's account/source reader identity suffices). Sealed Engine/AsyncOms bind BEFORE finalize,
   then source.start/VenueStart; all primitive Guards genuine; every connected venue/source accounted.
Status: ABI and consumer disposition only; PR151 source and its 3070-per-leg receipts are next qualified by Root.

## 0. The problem in one line, and the shape of the answer

`build_registry` calls `spec.lanes(parts)` and `spec.guard(parts)` before `VenueRegistry.__init__`
creates the account ports, but the genuine Guard/desk needs the Engine, and the Engine needs
`RuntimeInputs`, whose `VenueSources.account` must be that exact `registry.account_port(venue)`.

Answer: the SAME `VenueRegistry` object (the exact type the consumer checks) gets two phases.
`stage_registry(...)` makes every connected venue's parts, seeded account reader, account port and
`RegistryAccounts` and returns the registry in phase STAGED (no lanes, no Guard, no bundles). The
service builds RuntimeInputs and the Engine against those ports, then calls `registry.finalize(...)`
ONCE with one finisher per venue; the registry calls each finisher with its OWN `VenueParts` and
installs the genuine lanes and Guard it returns. A venue whose finisher is missing, raises or returns
something the registry refuses stays connected, keeps its parts, reader, seed and port, and is
UNKNOWN for this process (state FAILED). No port, reader or parts object is ever created again.
`build_registry` and `VenueRegistry(bundles, locks=...)` keep their exact behaviour.

## 1. Public signatures (all in `trader.sys.venues.registry`, added to `__all__`)

```python
class RegistryPhase(StrEnum):
    STAGED = "STAGED"          # parts, readers, ports made; no lanes/Guard; bundles refused
    FINALIZING = "FINALIZING"  # inside finalize(); bundles still refused; reentry refused
    FINALIZED = "FINALIZED"    # one-time finalize done (or legacy construction)

class VenueBuildState(StrEnum):
    STAGED = "STAGED"  # registry not finalized yet
    READY = "READY"    # genuine VenueBundle installed
    FAILED = "FAILED"  # no genuine lanes/Guard; UNKNOWN for the process lifetime (section 3)

class FinalizeFault(StrEnum):
    NO_FINISHER = "NO_FINISHER"        # no finisher was given for this staged venue
    FINISH_RAISED = "FINISH_RAISED"    # the finisher raised an Exception
    FINISH_REFUSED = "FINISH_REFUSED"  # it returned something that is not exactly VenueFinished
    LANES_REFUSED = "LANES_REFUSED"    # lanes not a mapping, empty, non-RiskBook key, not a
                                       # StartLane, lane.book is not its key, lane.venue_id is
                                       # not this venue (another venue's plans substituted)
    BOOKS_CHANGED = "BOOKS_CHANGED"    # lane books != the books declared at stage
    GUARD_REFUSED = "GUARD_REFUSED"    # guard is not a GuardJobs (None, a placeholder of no shape)
    SHARED_PART = "SHARED_PART"        # the same guard object returned for two venues (both fail)
    BUNDLE_REFUSED = "BUNDLE_REFUSED"  # any other VenueBundle refusal (unreachable by design;
                                       # kept so no refusal is ever silently mapped to READY)

@dataclass(frozen=True, slots=True, kw_only=True)
class VenueStageSpec:
    """One CONNECTED venue before its lanes and Guard exist (VenueSpec minus lanes/guard,
    plus the books the venue holds)."""
    venue: VenueId
    books: frozenset[RiskBook]          # nonempty; E17 passes AccountSeedStore.books
    rate_policy: VenueRatePolicy
    budget_factory: WeightBudgetFactory
    time_source: AsyncTimeSource
    stream: VenueStream
    clock_alarm_ms: int | None = None
    trip_count: int = UNKNOWN_TRIP_COUNT
    trip_window_s: int = UNKNOWN_TRIP_WINDOW_S
    seed: Mapping[RiskBook, AccountState] = field(default_factory=dict)   # AccountSeedStore.load
    persist: Callable[[RiskBook, AccountState], None] | None = None       # AccountSeedStore.persist

@dataclass(frozen=True, slots=True, kw_only=True)
class VenueFinished:
    """What one venue's finisher built from the registry's own VenueParts (a plain carrier;
    finalize validates it, so a bad value is that venue's fault, not a raise)."""
    lanes: Mapping[RiskBook, StartLane]
    guard: GuardJobs

type VenueFinisher = Callable[[VenueParts], VenueFinished]

@dataclass(frozen=True, slots=True, kw_only=True)
class VenueFailure:
    venue: VenueId
    fault: FinalizeFault
    error: str                       # FINISH_RAISED: type(error).__name__ only (never the message);
                                     # refusals: the refusal code (table in section 2);
                                     # NO_FINISHER: "VENUE_FINALIZE_NO_FINISHER"
    returned: VenueFinished | None   # what the finisher returned and the registry refused, kept so
                                     # its owner can dispose of it; never started, never in a bundle;
                                     # None when nothing was returned

@dataclass(frozen=True, slots=True, kw_only=True)
class RegistryFinalization:
    ready: tuple[VenueId, ...]                 # VenueId order
    failed: Mapping[VenueId, VenueFailure]     # MappingProxyType, VenueId order
    # ready and failed partition registry.venues exactly (no venue in neither, none in both)

def stage_registry(
    specs: Iterable[VenueStageSpec],
    *,
    clock: Clock,
    account_max_age_ms: int = DEFAULT_MAX_AGE_MS,
) -> VenueRegistry:
    """Every connected venue's parts, seeded RetainedAccountReader, VenueAccountPort and the
    RegistryAccounts, made once; phase STAGED."""

class VenueRegistry:
    # UNCHANGED signature and behaviour; the result is phase FINALIZED, every venue READY.
    def __init__(self, bundles: tuple[VenueBundle, ...], *, locks: VenueLocks) -> None: ...

    # UNCHANGED, valid in EVERY phase (connected = staged, READY or FAILED):
    @property
    def venues(self) -> tuple[VenueId, ...]: ...          # every connected venue, VenueId order
    @property
    def locks(self) -> VenueLocks: ...
    @property
    def accounts(self) -> RegistryAccounts: ...           # same object in every phase
    @property
    def unknown(self) -> frozenset[VenueId]: ...
    def is_connected(self, venue: VenueId) -> bool: ...
    def account_port(self, venue: VenueId) -> VenueAccountPort: ...   # same object in every phase
    def mark_unknown(self, venue: VenueId) -> None: ...   # validates "connected", not "bundle"
    def clear_unknown(self, venue: VenueId) -> None: ...  # refused for a FAILED venue (section 2)
    def is_unknown(self, venue: VenueId) -> bool: ...
    def wall_step(self) -> None: ...                      # every connected venue's clock gate
    def close(self) -> None: ...                          # every connected venue's VenueIo; idempotent

    # UNCHANGED results once FINALIZED; refused before (section 2):
    def bundles(self) -> tuple[VenueBundle, ...]: ...     # READY venues only, VenueId order
    def bundle(self, venue: VenueId) -> VenueBundle: ...

    # NEW, valid in every phase:
    @property
    def phase(self) -> RegistryPhase: ...
    @property
    def closed(self) -> bool: ...
    @property
    def finalization(self) -> RegistryFinalization | None: ...   # None until FINALIZED
    def parts(self, venue: VenueId) -> VenueParts: ...           # the object handed to the finisher
    def books(self, venue: VenueId) -> tuple[RiskBook, ...]: ... # RiskBook order; declared books
                                                                 # (staged) or bundle.books (legacy)
    def build_state(self, venue: VenueId) -> VenueBuildState: ...

    # NEW, the one-time finalization:
    def finalize(self, finishers: Mapping[VenueId, VenueFinisher]) -> RegistryFinalization: ...
```

`trader.sys.venues.start` keeps every signature; `VenueStart.__init__` gains two refusals and `run`
gains the FAILED-venue records (section 3.3). `ReconStartLane` is unchanged (its `executor=None`
escape hatch is neither used nor extended: the genuine executor is built inside the finisher, after
the Engine exists).

Private helpers (same module, not API): `_governors` and `_clock_policy` take
`VenueSpec | VenueStageSpec` (their bodies byte-identical, so mutation M21-2's anchor and the K3 alarms
stay one code path for both builders); new `_make_parts(spec, *, governor, clock, account_max_age_ms,
locks) -> VenueParts` holds the parts construction both builders call in the same position.

## 2. States, refusals and error codes

### 2.1 Registry phase machine

```
stage_registry() ──> STAGED ──finalize() accepted──> FINALIZING ──commit──> FINALIZED
VenueRegistry(bundles, locks=...) (legacy, build_registry) ───────────────> FINALIZED
```

* `finalize` checks, in this order, and refuses WITHOUT calling any finisher and WITHOUT changing
  anything (the registry stays in its phase; a corrected call may follow):

| Condition | Raises |
|---|---|
| `close()` was called | `RuntimeError("VENUE_REGISTRY_CLOSED")` |
| phase FINALIZED (second finalize; any legacy registry) | `RuntimeError("VENUE_REGISTRY_ALREADY_FINALIZED")` |
| phase FINALIZING (reentry from a finisher; or a prior BaseException, 2.5) | `RuntimeError("VENUE_REGISTRY_FINALIZING")` |
| `finishers` not a `collections.abc.Mapping`, a key not exactly `VenueId`, a value not callable | `ValueError("VENUE_FINALIZE_REFUSED")` |
| a key that is not a venue of THIS registry (a foreign venue's finisher) | `ValueError("VENUE_FINALIZE_VENUE_NOT_STAGED")` |

* Accepted: phase := FINALIZING; `finishers` is copied once (`dict(finishers)`); every staged venue
  is visited in `VenueId` order, its finisher (if any) called exactly once with `self.parts(venue)`;
  the result validated (2.2); then the cross-venue shared-guard check; then ONE commit: bundles of
  READY venues, failures, `unknown |= failed`, `finalization`, phase := FINALIZED. Nothing is
  observable on the registry before the commit except phase FINALIZING.
* After FINALIZED nothing ever moves a venue between READY and FAILED. There is no re-finalize, no
  "retry this venue", no later lane or Guard binding: a FAILED venue needs a new process start.

### 2.2 Per-venue outcome inside one accepted finalize (recorded, never raised)

Order of judgement for one venue (first match wins):

| # | Condition | Fault | `error` |
|---|---|---|---|
| 1 | no finisher for this venue | NO_FINISHER | `VENUE_FINALIZE_NO_FINISHER` |
| 2 | finisher raised `Exception` | FINISH_RAISED | `type(error).__name__` |
| 3 | `type(result) is not VenueFinished` | FINISH_REFUSED | `VENUE_FINALIZE_FINISH_REFUSED` |
| 4 | `dict(result.lanes)` fails (not a mapping) | LANES_REFUSED | `VENUE_FINALIZE_LANES_REFUSED` |
| 5 | `VenueBundle(...)` raises `VENUE_BUNDLE_REFUSED` (only the guard can cause it: every other part is the registry's own and the stream was checked at stage) | GUARD_REFUSED | `VENUE_BUNDLE_REFUSED` |
| 6 | `VenueBundle(...)` raises `VENUE_BUNDLE_LANE_REFUSED` | LANES_REFUSED | `VENUE_BUNDLE_LANE_REFUSED` |
| 7 | `VenueBundle(...)` raises any other ValueError | BUNDLE_REFUSED | that code |
| 8 | `frozenset(lanes) != declared books` | BOOKS_CHANGED | `VENUE_FINALIZE_BOOKS_CHANGED` |
| 9 | after all venues: the same guard object in two candidate bundles | SHARED_PART (every venue holding it) | `VENUE_REGISTRY_SHARED_PART` |
| - | otherwise | READY | - |

The bundle is the existing `VenueBundle` with `governor/clock/accounts/breaker/io` taken from
`self.parts(venue)` and `stream` from the stage spec; its `__post_init__` is the single lane/guard
validator (no second copy of those rules). For rows 3-9, `returned` keeps what was returned.
The registry never builds, wraps, defaults or substitutes a lane or Guard: a FAILED venue has none.

### 2.3 Calls refused by phase or venue state

| Call | Refusal |
|---|---|
| `bundles()`, `bundle(v)` while STAGED or FINALIZING (lanes/Guard used before finalize) | `RuntimeError("VENUE_REGISTRY_NOT_FINALIZED")` |
| `bundle(v)`, `v` not connected | `ValueError("VENUE_NOT_CONNECTED")` (unchanged) |
| `bundle(v)`, `v` FAILED | `ValueError("VENUE_BUNDLE_FAILED")` |
| `clear_unknown(v)`, `v` FAILED | `RuntimeError("VENUE_REGISTRY_VENUE_FAILED")` |
| `parts/books/build_state/account_port/mark_unknown/clear_unknown(v)`, `v` not connected | `ValueError("VENUE_NOT_CONNECTED")` |
| `VenueStart(registry, ports)`, `registry.phase is not FINALIZED` | `ValueError("VENUE_START_REGISTRY_NOT_FINALIZED")` |
| `VenueStart(registry, ports)`, `registry.closed` | `ValueError("VENUE_START_REGISTRY_CLOSED")` |

`account_port`, `accounts`, `parts`, `books`, `venues`, `is_connected`, `unknown`, `mark_unknown`,
`is_unknown`, `wall_step`, `close` are allowed in every phase (a finisher may read them during
FINALIZING; a STAGED registry that never finalizes is still closable).

### 2.4 Stage refusals (global: no registry exists, nothing to close; VenueIo is lazy)

| Condition | Raises |
|---|---|
| no specs, or any spec not exactly `VenueStageSpec` | `ValueError("VENUE_REGISTRY_SPECS_REFUSED")` |
| a venue not exactly `VenueId`, or two specs for one venue | `ValueError("VENUE_REGISTRY_DUPLICATE_VENUE")` |
| `books` not a frozenset, empty, or a member not exactly `RiskBook` | `ValueError("VENUE_STAGE_BOOKS_REFUSED")` |
| a `seed` book outside `books` (exposure without its declared reconciliation) | `ValueError("VENUE_STAGE_SEED_BOOK_REFUSED")` |
| `stream` not a `VenueStream` | `ValueError("VENUE_STAGE_STREAM_REFUSED")` |
| one stream object in two specs | `ValueError("VENUE_REGISTRY_SHARED_PART")` |
| existing part refusals, unchanged codes | `VENUE_CLOCK_ALARM_REFUSED`, `VENUE_CLOCK_REFUSED`, `VENUE_BREAKER_REFUSED`, `RECON_ACCOUNT_SCOPE_REFUSED`, `RECON_ACCOUNT_RETAIN_REFUSED`, RateGovernor's own |

A corrupt seed (`RECON_ACCOUNT_RETAIN_REFUSED`) stays a GLOBAL refusal, as in legacy: exposure that
cannot be counted correctly fails the start closed. Root's per-venue retention covers lanes and Guard,
which do not exist at stage.

### 2.5 BaseException and threads

A `BaseException` that is not an `Exception` (KeyboardInterrupt, SystemExit) escaping a finisher
propagates; nothing is committed and the phase stays FINALIZING for good: `bundles()` refused,
`finalize` refused, `VenueStart` refused, `close()` still works. `stage_registry` and `finalize` are
synchronous and are called from the service's one composition sequence; they are not safe against a
concurrent call from another thread (the ports and readers never change identity, so reads of
`account_port` are unaffected by the phase change).

## 3. Root's construction/failure condition (2026-11-07 09:24), exactly

### 3.1 What is retained for a FAILED venue

* It stays in `registry.venues`, `is_connected(v)` is True, `parts(v)` is the same `VenueParts`
  (same governor, clock gate, `RetainedAccountReader` with its seed and persist, breaker, VenueIo,
  locks), `books(v)` the declared books, `account_port(v)` and `registry.accounts` the same objects
  as at stage. Nothing is dropped, replaced or re-created.
* Finalize commits `v` into `registry.unknown` before it returns (not only when VenueStart runs).
  `clear_unknown(v)` is refused for the process lifetime; `mark_unknown(v)` is a no-op re-add.
* It has no bundle, no lane, no Guard: no dummy, no placeholder, no other venue's lanes (a
  Binance lane returned for OKX is LANES_REFUSED on OKX and never installed anywhere).

### 3.2 What `account_port(v)` serves for a FAILED venue

`VenueAccountPort.account(book, v)` is unchanged code: `v` is UNKNOWN, so it answers
`reader.last_reconciled(book)`, i.e. the SEED `AccountState` object loaded by
`AccountSeedStore.load` for that book (identity, not a copy); `None` only for a declared book that
had no seed (exactly today's UNKNOWN-without-seed answer). No Recon exists for `v`, so the reader is
never updated and `persist` is never called: the durable seed row is left as it was and the next
process loads the same seed. Under MV-0 the aggregate layer counts it stale (0 to E_agg) while its
exposure counts IN FULL at those last reconciled quantities and the freshest public mark; the venue
layer refuses entries on `v` (`VenueStart.entry_refusal` -> `VENUE_STATE_UNKNOWN`, from the
registry's own unknown set even before `run`). `RegistryAccounts.account(book, v)` answers the same.

### 3.3 How the start reports it (start.py)

* `VenueStart.__init__`: the two refusals of 2.3. The restore-coverage check is unchanged (it reads
  `bundles()`, so a FAILED venue needs no venue restore).
* `run()`, first, before S0, for each FAILED venue in VenueId order: `_mark_unknown(v,
  f"FINALIZE:{fault}")` (one `StartMark.UNKNOWN` record, reason `"<venue>:UNKNOWN:FINALIZE:<fault>"`
  in `report.reasons`), and `report.states[(book, v)] = StartState.HALTED` for each declared book
  (no reconciliation and no protection actor exists for it in this process). `_global_steps` sets
  `_active[v] = ()` for FAILED venues so `_settle_report` stays total over `registry.venues`.
* Every READY venue runs its own lane exactly as today (its own S0-S11, never waiting on a FAILED
  venue; aggregate restore receives `unknown` including the FAILED venues; aggregate entries open
  once every READY venue passed S9 or was marked UNKNOWN). `live_venues` excludes FAILED venues.
  The overall `report.state` is HALTED by the existing rule (any HALTED row), and
  `notify("RECOVERY_HALTED")` is sent; per-venue `entry_refusal` of READY venues is unchanged.
* What a FAILED venue does NOT have: an in-process protective actor. Its resting exchange-side
  protection stays as placed on the venue; the program places, verifies or closes nothing there until
  a restart with genuine parts. This is the explicit, reported consequence of "never a dummy Guard"
  (section 6, point 1).

## 4. account_port identity: stage -> RuntimeInputs/Engine -> finalize -> start

1. `stage_registry` creates, per venue, once: `parts.accounts = RetainedAccountReader(venue, clock,
   max_age_ms, seed, persist)`, `self._ports[v] = VenueAccountPort(parts.accounts, self.is_unknown)`,
   `self._accounts = RegistryAccounts(self._ports)`.
2. E17 builds `VenueSources(account=registry.account_port(v), ...)` for EVERY `v in registry.venues`
   and `RuntimeInputs(..., registry=registry, venues=...)`: the consumer's checks
   (`type(registry) is VenueRegistry`, `is_connected`, `ports.account is registry.account_port(v)`)
   all hold on the STAGED registry. RiskCollector captures those port objects; the Engine is built.
3. `finalize` never assigns `_parts`, `_ports`, `_accounts` or any reader; a READY bundle's
   `accounts` IS `parts(v).accounts`. So after finalize `registry.account_port(v)` is the object
   RiskCollector holds, and UID's `_start_execution` check `source._account is bundle.accounts`
   holds for a NativeLocalStateSource built in the finisher over `parts.accounts`.
4. `VenueStart(registry, ...)` and RuntimeInputs' `startup._registry is registry` refer to the same
   object as in step 2. FAILED venues keep their port; RiskCollector counts them per 3.2.

## 5. Matching UID's ACTUAL_CTOR_CALL_ORDER_MAP (sha 0fde8736..., head 5a70478e4)

| UID step | Owner in the map | MV21 call (exact) |
|---|---|---|
| 4 | AccountSeedStore load before registry | `seeds = await seed_store.load(venues, timeout_ms=...)`; per venue `VenueStageSpec(..., books=seed_store.books, seed=seeds[v], persist=seed_store.persist)` |
| 5 | Actual VenueParts and registry AccountPort | `registry = stage_registry(specs, clock=store.clock, account_max_age_ms=...)`: all connected venues staged together; per-venue lane/Guard trouble cannot fail this step (there are none yet) |
| 6 | RuntimeInputs/RiskCollector/RiskEngine/IntentIntake/admission | `VenueSources(account=registry.account_port(v))` for every `registry.venues`; `RuntimeInputs(registry=registry, venues=...)` with `startup` not yet available |
| 7 | NativeOrderRecords + Engine tuple | no registry call needed; engine ports from `registry.parts(v)` (governor, clock gate, breaker, io, locks: AR-R-01-ENG "from the registry only") |
| 8 | ProtectionDesk/RepairExecutor/Guard + NativeLocalStateSource/ReconStartLane | `result = registry.finalize({v: finisher_v for v in buildable})`; each `finisher_v(parts)` builds, in UID's order, desk -> RepairExecutor -> Guard -> NativeLocalStateSource(account=parts.accounts) -> Recon -> `ReconStartLane(recon, executor)` per declared book, and returns `VenueFinished(lanes=..., guard=...)`. One callable per venue, so the Guard-before-lane order and shared desks need no cross-factory stash |
| 9 | VenueStart | `VenueStart(registry, ports)` (FINALIZED required); RuntimeInputs binds this startup after its own construction (UID-owned, delta D2) |
| 10 | retained lifetime | lanes quiesce via VenueStart.close/join; owner disposes `result.failed[v].returned` objects; `registry.close()` closes every venue's VenueIo, FAILED ones included |

**Consumer order correction (UID and P6, ANSWER 2026-11-07 11:15; producer ABI unchanged).** Steps 7 and 8 above read as the producer's view; the consumer's actual order is:
- `finalize(...)` is NOT called inside `build_engine(native)`. `bind_native_repair_scopes` needs genuine AsyncOmsRuntime-bound SEALED Engines, so `registry.finalize(...)` runs once at the start of `RuntimeInputs._start_execution`, AFTER `ExecutionInputs.bind` has sealed the Engines and bound the actors, and BEFORE `source.start` / `VenueStart`.
- `RuntimeInputs.execution_inputs` may be constructed privately while the registry is STAGED, but `require_entry` still refuses while startup is absent; the startup is a once-only public bind of the same registry.
- `non_flat` iterates ALL `registry.venues` and their declared books: a FAILED or UNKNOWN venue, or a missing source, counts as unknown even with an empty seed; a known original seeded position may prove non-flat.
- No new `Recon.account_reader` is needed now: P6's current `NativeReconRuntime.account` / `source._account` already carry the actual reader identity.
- Consumer prerequisites, not producer changes: the ALL-full-scope primitive Guard group, and the physical retirement of partially built finisher objects and actors (no first-child shortcut, no dummy).

Map prohibitions, each answered: dummy Guard/Engine or SystemWriter facade -> none exists in MV21,
finalize only installs what the finisher genuinely built after the Engine; donated AccountState or
second seed bridge -> the seed enters only through `VenueStageSpec.seed` from `AccountSeedStore.load`
into the one reader; mutating private registry/account/collector fields -> replaced by the public
`finalize`; first venue only presented as full registry -> stage requires every connected venue at
once and finalize retains every venue (READY or FAILED); invented slot/PassedPhase/HUMAN -> none.

## 6. Points for explicit Root/UID/P6 agreement

1. FAILED rows are HALTED (overall start HALTED, `RECOVERY_HALTED` notified), not DEGRADED, because
   the venue has neither reconciliation nor a protective actor; other venues' entry gates are
   unaffected. If Root prefers DEGRADED, only the one `report.states` assignment changes.
2. `books` is declared at stage (`AccountSeedStore.books`), so a finisher that silently drops a book
   is BOOKS_CHANGED (fail closed) and `books(v)` is total for FAILED venues too.
3. Finishers are synchronous; anything async (plan loads, restores) is awaited before `finalize` and
   closed over.

## 7. Legacy `build_registry` mapping

* `build_registry(specs, *, clock, account_max_age_ms)`: signature, return type, exceptions and call
  order UNCHANGED (per spec in the given order: parts, `spec.lanes(parts)`, `spec.guard(parts)`,
  `VenueBundle`; then `VenueRegistry(tuple(bundles), locks=locks)`), the only edit being that the
  parts come from the shared `_make_parts` at the same position. Any factory or bundle failure still
  raises globally, with the same exception, and returns nothing.
* The legacy registry is FINALIZED at construction: `build_state(v) is READY` for all,
  `finalization == RegistryFinalization(ready=venues, failed={})`, `parts(v)` a `VenueParts` view whose
  fields are the bundle's own objects (the container is new, every part is identical), `books(v) ==
  bundle(v).books`, `finalize(...)` -> `VENUE_REGISTRY_ALREADY_FINALIZED`. Direct `VenueRegistry(bundles,
  locks=...)` behaves the same.
* Equivalence: for specs whose factories all succeed, `stage_registry` of the same fields (+ `books`
  = the lanes' books) followed by `finalize({v: lambda p, s=spec: VenueFinished(lanes=s.lanes(p),
  guard=s.guard(p))})` yields the same venues, alarms, part types, served seeds and the same lane and
  Guard objects. The deliberate differences: the staged path makes every venue's parts before the
  first finisher call, and it retains a failing venue as FAILED instead of raising. E17 uses the
  staged path; the legacy path stays for every existing caller and test.

## 8. Causal tests (new `tests/unit/sys/venues/test_staged.py` unless named; fakes from `mv21_support`)

Test doubles (FakeLane, FakeGuard, a test-local "engine" object holding a captured port) are test
code; the prohibition on dummies is about product code, checked by S17.

| # | Test (check_* when a mutation reuses it) | Proves |
|---|---|---|
| S1 | `test_stage_makes_every_part_reader_and_port_without_lanes_or_guard` | four venues staged; phase STAGED; `build_state` STAGED; seeds served by ports; no lane/guard factory exists to call |
| S2 | `check_lanes_and_guard_are_refused_before_finalize` | `bundles()`/`bundle(v)` raise NOT_FINALIZED; `VenueStart(staged)` raises VENUE_START_REGISTRY_NOT_FINALIZED; same during FINALIZING from inside a finisher |
| S3 | `check_account_port_identity_survives_finalize` | a test engine captures `account_port(v)` and `accounts` before finalize; its Guard is built from that engine in the finisher; after finalize the ports, `accounts`, `parts(v).accounts`, `bundle(v).accounts` are the identical objects, and a reader update is visible through the captured port |
| S4 | `test_each_finisher_gets_this_registrys_parts_once_in_venue_order` | the argument `is registry.parts(v)`; one call per venue; VenueId order |
| S5 | `check_finalize_runs_once` | second finalize raises ALREADY_FINALIZED and its finishers are never called; legacy registry refuses finalize |
| S6 | `test_reentrant_finalize_is_refused_and_fails_only_that_venue` | inner call raises FINALIZING; that venue FAILED/FINISH_RAISED(RuntimeError); others READY |
| S7 | `test_a_foreign_venue_finisher_is_refused_before_anything_runs` | registry staged with three venues, finisher keyed by the fourth -> VENUE_FINALIZE_VENUE_NOT_STAGED; no finisher called; still STAGED; a correct finalize then succeeds; same for a non-Mapping and a non-VenueId key |
| S8 | `check_failed_venues_keep_their_seed_exposure` (Root's condition) | KRAKEN finisher raises, OKX returns BINANCE's lanes, BYBIT has no finisher, BINANCE genuine: all four connected; `bundles() == (BINANCE,)`; the three are FAILED with FINISH_RAISED / LANES_REFUSED / NO_FINISHER and in `unknown` right after finalize; each port answers its seed object (identity) per book, None for an unseeded book; `RegistryAccounts` the same; persist never called; reader objects unchanged; `clear_unknown` refused; `finalization` partitions the venues |
| S9 | `check_a_failed_venue_does_not_stop_the_others` | VenueStart on S8's registry: BINANCE runs S0-S11 to RUNNING on its own lane; FAILED venues have a `FINALIZE:<fault>` UNKNOWN record before S0, HALTED rows, no lane task; `entry_refusal` VENUE_STATE_UNKNOWN for them; aggregate restore told `unknown` containing them; `live_venues == {BINANCE}`; overall HALTED |
| S10 | `check_a_guard_shared_by_two_venues_fails_both` | same guard object for OKX and BYBIT -> both SHARED_PART; BINANCE/KRAKEN READY |
| S11 | `test_lanes_must_cover_exactly_the_declared_books` | missing book and extra book -> BOOKS_CHANGED; stage refuses a seed book not declared |
| S12 | `test_no_placeholder_result_is_installed` | guard None -> GUARD_REFUSED; result not VenueFinished -> FINISH_REFUSED; lanes not a mapping -> LANES_REFUSED; empty lanes -> LANES_REFUSED; `returned` kept |
| S13 | `test_a_base_exception_leaves_the_registry_unfinalized_and_closable` | KeyboardInterrupt propagates; phase FINALIZING; bundles/finalize/VenueStart refused; close works |
| S14 | `test_close_and_wall_step_cover_staged_and_failed_venues` | wall_step invalidates every venue's estimator in STAGED and for FAILED venues; close closes every VenueIo; finalize after close and VenueStart on a closed registry refused |
| S15 | `test_stage_refusals_keep_their_codes` | every row of 2.4 |
| S16 | `test_legacy_build_registry_is_unchanged_and_equals_stage_then_finalize` (test_registry.py) | equivalence of section 7; legacy still raises the factory's own exception, VENUE_BUNDLE_LANE_REFUSED and VENUE_REGISTRY_SHARED_PART; all existing MV21 tests untouched |
| S17 | `test_the_registry_builds_no_lane_or_guard` | AST of registry.py: no class implementing `boot_read`/`run_due` other than the Protocols, no call of any name ending in `Lane` or `Guard`; `finalize` assigns none of `_parts/_ports/_accounts` |
| S18 | `check_failed_venue_seed_survives_kill` (test_seed_kill.py, child `mv21_seed_child.py` mode) | store-backed seeds; one venue FAILED; others persist newer accounts; SIGKILL; restart loads the FAILED venue's seed byte-identical and counts it in full |

Mutations (`test_mv21_mutations.py`, same `install`/`assert_bites` mechanism; existing anchors
`_governors` body, `return self._reader.last_reconciled(book)`, `self._lanes[venue] = lane`,
`keyless_only = await self._global_steps()` and `_signable`'s `return False` stay byte-identical):

| Mutation | Change | Killed by |
|---|---|---|
| M21-S1 | finalize re-creates the account ports at commit | S3 |
| M21-S2 | finalize drops a FAILED venue from the connected parts | S8 |
| M21-S3 | finalize does not add FAILED venues to `unknown` | S8 |
| M21-S4 | a raising finisher aborts the whole finalize (re-raise) | S8, S9 |
| M21-S5 | `bundles()` loses its phase check | S2 |
| M21-S6 | finalize loses its FINALIZED check | S5 |
| M21-S7 | the shared-guard check removed | S10 |
| M21-S8 | `VenueStart.run` skips the FAILED-venue records/`_active` rows | S9 |
| M21-3 (existing port mutant) | the UNKNOWN port answers None | S8 (FAILED exposure dropped) |

Checks for the implementation: ruff, ruff format --check, mypy --strict; Docker legs A and B via
`_wf/claude-85437152/run_with_receipt.py` on `tests/unit/sys/venues tests/architecture
tests/unit/boundary` (start only with <= 2 `trader-linux-slot` containers running). New public names
are not in `LATER_PHASE_CLASSES` (checked: no collision in src, tests or the two plans).

## 9. Consumer deltas (UID/Root-owned; copy into PROPOSED_DELTAS_FOR_ROOT.md at implementation)

* D1 `RuntimeInputs.non_flat` iterates `registry.bundles()`: a FAILED venue's positions would be
  invisible. Iterate `registry.venues` x `registry.books(v)` with `registry.parts(v).accounts`
  (a FAILED venue answers None fresh -> "unknown" unless another venue proves non-flat).
* D2 `RuntimeInputs` is built at step 6 against the STAGED registry with no startup; `VenueStart`
  exists only after finalize, so `startup` needs a UID-owned one-time later binding (it already checks
  `startup._registry is registry`; no registry API is needed).
* D3 `_start_execution` iterates `registry.bundles()` (READY only); FAILED venues have no source to
  bind and must be read from `registry.finalization.failed`, never treated as bound.
* D4 `VenueSources` for every `registry.venues`, FAILED included (their exposure counts, 3.2).
* D5 optional, E13 Recon owner: a public read-only `Recon.account_reader` would let finalize also
  refuse a `ReconStartLane` over another registry's reader (`VENUE_FINALIZE_FOREIGN_PARTS`); until then
  foreign VenueParts cannot be passed (finalize hands each finisher this registry's own parts) and the
  cross-registry reader identity stays UID's existing `source._account is bundle.accounts` check.

## 10. Implementation (2026-11-07): what the code changed in this design, and why

Implemented on `claude/p5-mv21-staged` commit 1b1b90771 (parent 9b2e9134d). New hashes:
`registry.py` sha256 `4fb3f39b6825aad5bffc82142dcc9dd10694c2f11d264eae5dac12b520081b59`,
`start.py` sha256 `397826a8a8fe3baacb07126f721367cb00cfe6905b9596d4be21671020bdbb46`.
Sections 1-9 hold, with these changes (each forced by the code or a fail-closed refinement):

1. `VenueFailure.returned` for FINISH_REFUSED (row 3) is None, not the returned object: the field
   is typed `VenueFinished | None` and the value is by definition not a `VenueFinished`. Rows 4-9
   keep the returned `VenueFinished` (identity), as designed.
2. SHARED_PART counts the guard identity over EVERY `VenueFinished` returned (READY candidates and
   venues already FAILED with a returned result), not only candidate bundles: a READY venue whose
   Guard object was also returned by a FAILED venue fails SHARED_PART, because the owner disposes
   `failed[v].returned` (section 5 step 10) and would otherwise dispose a READY venue's Guard. A
   FAILED venue keeps its first fault.
3. Rows 5-7: a `VenueBundle` refusal is mapped by its exact code (VENUE_BUNDLE_REFUSED ->
   GUARD_REFUSED, VENUE_BUNDLE_LANE_REFUSED -> LANES_REFUSED, VENUE_BUNDLE_GOVERNOR_SHARED ->
   BUNDLE_REFUSED); any other exception there (a lane property raising, an unknown ValueError) is
   BUNDLE_REFUSED with the exception TYPE name only, never its message. Row 4 also catches a
   mapping whose read raises.
4. Construction: `VenueRegistry._open` is the ONE place `_parts/_books/_streams/_ports/_accounts`
   are assigned (S17 checks it); `__init__` (legacy) and the private classmethod
   `VenueRegistry._staged` both call it. `stage_registry` calls `_staged` from the same module
   (one `noqa: SLF001`), so no field is mutated from outside the registry module. `__init__`'s
   signature, validation order and exceptions are unchanged; the legacy `parts(v)` view is a new
   `VenueParts` container over the bundle's own objects.
5. Refusal order details: `bundle(v)` checks the phase first (a STAGED registry answers
   NOT_FINALIZED even for an unconnected venue); `VenueStart` checks NOT_FINALIZED before CLOSED;
   `stage_registry` checks specs, venues, then each spec's books and seed books, then all streams
   (VENUE_STAGE_STREAM_REFUSED), then a shared stream, then the parts (their own codes).
6. Start: the FAILED records are one helper `VenueStart._record_failures()` called first in `run`
   (mutation M21-S8 removes that call); the empty `_active` rows of FAILED venues are set in
   `_global_steps` for every connected venue (so `_settle_report` stays total even under the
   mutant). Existing mutation anchors (`self._lanes[venue] = lane`, `keyless_only = await
   self._global_steps()`, `_signable`'s `return False`, `_governors` body,
   `return self._reader.last_reconciled(book)`) are byte-identical and still apply (checked).
7. Test placement: to keep EVERY existing MV21 test file byte-identical (`test_registry.py`,
   `test_start.py`, `test_mv21_mutations.py`, `test_seed_kill.py`, `test_start_kill.py` and both
   children are absent from the diff), S16 is in `test_staged.py` (split into two tests), the
   mutations are in the new `test_mv21_staged_mutations.py` (plus M21-2 against the staged path
   and an anchor-applies test), and S18 is the new `test_staged_seed_kill.py` with its own new
   child `mv21_staged_seed_child.py` (Bybit's finisher raises). `mv21_support.py` only gained
   imports and appended helpers (`stage_spec`, `staged_registry`, `fake_lanes`, `finisher`,
   `finishers`).
8. Mutation anchors used: M21-S1 `self._phase = RegistryPhase.FINALIZED` (ports re-created
   before it); M21-S2 `self._failed = failed` (FAILED dropped from `_parts`); M21-S3
   `self._unknown.update(failed)` -> pass; M21-S4 `_finish`'s `except Exception as error:` ->
   `except ArithmeticError as error:` (the finisher's error propagates); M21-S5 `bundles`'s
   `self._require_finalized()` -> pass; M21-S6 `raise RuntimeError("VENUE_REGISTRY_ALREADY_FINALIZED")`
   -> pass; M21-S7 `self._refuse_shared_guards(finished, bundles, failed)` -> pass; M21-S8
   `self._record_failures()` -> pass.

## 11. Review fixes (2026-11-07, review of 1b1b90771: ACCEPT_WITH_FIXES)

Sections 1-10 above are byte-identical to the design as first written (sha256
`e21823babb89f5550d0a5d3dfb8736b8e1a033443c04546d036e93c5fbac7c87`, worktree
project-status-remaining-dd262f). Fixes on `claude/p5-mv21-staged` commits 7a100570e and 5267b46ee (parent
1b1b90771): `registry.py` sha256 `7d3a495f1aa80e8e07b453ae4e199487d81ee0ecdb36ac4ea97a3f04d3177ab5`,
`start.py` sha256 `ad8c09e976fe12b4252df9b88a8db4618559b2d3c5148693a846cf2ae5e0abaf`. Where this
section and sections 1-10 differ, this section holds.

1. 2.1 order (finding 1, medium): the phase becomes FINALIZING right after the three phase checks
   and BEFORE the caller's `finishers` is first read (`VenueRegistry._chosen`: `dict(finishers)`
   runs the mapping's own code). Any exception from that read or from its two validations
   (`VENUE_FINALIZE_REFUSED`, `VENUE_FINALIZE_VENUE_NOT_STAGED`) restores STAGED and re-raises:
   no finisher ran, nothing changed. A finalize from inside the read is refused
   `VENUE_REGISTRY_FINALIZING`. At 1b1b90771 the read ran while STAGED: a Mapping whose
   `__iter__` called finalize completed an inner finalize and the outer call then ran every
   finisher a second time and replaced every bundle. Test S6b
   `check_finalize_is_one_time_while_it_reads_its_finishers` (swallowed and propagated inner
   refusal; every finisher exactly once; STAGED after a refused read and a correct finalize
   after it); mutation M21-S9 restores the old order (`self._phase = STAGED; chosen = ...;
   self._phase = FINALIZING`).
2. 2.2 row 9 (finding 2, medium): the identity pool is every returned guard AND every lane of a
   readable lanes mapping, either role (guard-versus-lane included), across all `VenueFinished`
   results (READY candidates and venues already FAILED with a returned result); `_refuse_shared_parts`
   replaces `_refuse_shared_guards`. The lanes are read ONCE (`_read_lanes`) and the same dict is
   used for the pool and the bundle. A non-mapping `lanes` is never opened (its contents are not
   pooled; D6 says so). Test S10b `check_a_lane_returned_for_two_venues_fails_the_ready_holder`
   (OKX returns Binance's lane objects: Binance SHARED_PART, OKX LANES_REFUSED; Kraken returns
   Bybit's lane as its guard: Bybit SHARED_PART, Kraken GUARD_REFUSED; no READY part in any
   `returned`, also asserted in S10); mutation M21-S10 pools the guards only; M21-S7 (whole check
   removed) now runs S10 and S10b.
3. 3.2 FAILED and unseeded (finding 3, medium): "counted in full" holds for the SEEDED books only.
   `VenueFailure.unseeded: tuple[RiskBook, ...]` (default `()`, filled at the commit) lists the
   declared books whose reader has no reconciled account; the port answers None for them for the
   process lifetime and `RiskCollector._accounts` drops None, so their exposure is not counted.
   `VenueStart` reason `FINALIZE:<fault>:UNSEEDED=<book,...>` (unchanged `FINALIZE:<fault>` when
   none). S8 asserts `unseeded == (PAPER,)` for the three FAILED venues, S9 the reason, S12 an
   all-unseeded registry. The consumer-side rule is agreement point 4 of the deltas.
4. 3.3 / section 6 point 1 (finding 4, medium): unchanged code (HALTED rows, overall HALTED,
   RECOVERY_HALTED); the deltas now state it as a real behavioural fork with options (a) and (b)
   that Root/UID/P6 must choose in writing before E17 wires the consumer.
5. 2.5 (finding 5, low): the results of finishers called before a BaseException are not reachable
   through the registry; MV21 assumes the process ends (finalize docstring, D6, agreement point 5).
   No code change.
6. Section 7 (finding 6, low): the legacy `parts(v)` container is new (stable per registry; every
   field identical); S16's docstring says so and asserts `legacy.parts(v) is legacy.parts(v)`;
   deltas D7.
7. Finding 7 (low): the original design and deltas were copied byte-identically to the canonical
   `C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/e17-producers-20261107/`; this updated design and
   the updated deltas were written in `.claude/worktrees/wf_4cd8999b-d4c-4/.cache/...` (the review
   agent's file tool is isolated from the shared checkout) and replace the canonical copies.
