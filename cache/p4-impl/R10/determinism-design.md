# R10 determinism and replay design audit

Status: read-only design; no production changes or new tests executed. R9 source/tests
remain frozen for Docker and mutation run-0003. This note does not turn an R10 gap
into an R9 failure or claim any determinism gate has passed.

## Adopted scope

`.cache/p4-design/PLAN.md` R10, lines 1042–1110, requires D1–D7 and P7/P8:
equal verdict/record bytes; permutation invariance; PYTHONHASHSEED 0/1/4242 in
subprocesses without `-I`; hostile Decimal contexts; injected time only; one pinned
golden record; replay from stored DerivedInputs; benchmarks never influence risk.
R9 step 3 at PLAN:970 assumes R10 gates already open. Source/book isolation and
virtual own-latch gating remain R10/R11 work (PLAN:1653,1706,1763–1770).

This audit coordinates with the separate gates-map design owned by the verifier
helper, and with the quality P3/inverse-property/replay-fixture plan owned by the
boundary helper. No fourth Phase 4 property file is proposed.

## Current hash chain and concrete gaps

1. `canonical_json.canonical_bytes` is the correct ONE encoder: sorted object keys,
   canonical Decimal text, ASCII, no floats/nonfinite values. Arrays deliberately
   retain order. `risk_records.plain` also retains tuple/list order. Do not change
   either generic encoder to sort every array or introduce a second encoder.
2. `risk_evaluate._verdict` uses `content_hash(inputs)` for RI, and prior reuse
   compares that same raw-model hash. `risk_verify` independently compares the
   raw model dump. `RiskInputs` and `AccountState` enforce uniqueness but do not
   sort keyed tuples. Thus reversing distinct held positions/reservations or
   account/pool tuples can preserve economics while changing inputs_hash,
   verdict_hash, the check record, and the resulting approval seal. D2/P8 need
   typed collection normal forms, not merely a deterministic JSON encoder.
3. `DerivedInputs.derived_hash` already sorts instrument rows, matrix pairs/groups,
   stress maps; `ScenarioSet` requires sorted distinct coins/short-history and
   strictly rising days, and hashes its full aligned rectangle. Matrix maps and
   scenario sigma maps are normalized. Preserve these existing guarantees.
4. `EvaluationPolicy.policy_hash` already sorts funding and cluster memberships,
   and catalogue-orders gate codes. It hashes unnamed downward_multipliers in
   their supplied tuple order, although their current semantics are an exact
   Fraction product. It hashes guard/ceiling snapshots through their exact wire
   bytes. Those codecs sort mappings but preserve tuple fields.
5. `RiskVerdict.reason_codes` are catalogue ordered; current cap utilization is
   emitted in a stable producer order. Do not sort utilization by code alone:
   multiple distinct limits share a code, and the current LimitUse contract has
   no complete key/sector identity. Approvals also contain ordered TP legs and
   setting preconditions; those are executable plans, not arbitrary sets.
6. `RiskCheckRecord` carries intent+verdict; `RiskStateRecord` carries raw state;
   `ScenarioSetRecord` carries the scenario object. There is no standalone
   persisted EvaluationPolicy/DerivedInputs context contract yet, and verdicts
   do not identify the exact pre-decision RiskState directly. Stored statistics
   alone cannot replay a decision dependent on old Kelly, working limits, NAV,
   daily state, resume counters or authority facts. R11 must link those exact
   originals; never replay against the latest store state.
7. R8 `_consume_outcomes` uses `(closed_utc_ns, trade_ref)`; R9 `reentry_clip` and
   the independent verifier currently sort only `closed_utc_ns`. Two same-key
   outcomes at the same close time, one loss and one breakeven, are currently
   order-sensitive: loss then breakeven clears re-entry; reverse order retains
   the loss. This is a computation-order gap, so normalizing only a hash would
   incorrectly merge executions that still behave differently.

## Exact collection normalization

Use explicit, pure, typed normalizers or payload builders, owned by the relevant
L0 contract. Names below are proposed APIs, not existing implementations:
`normalize_risk_inputs`, `risk_inputs_payload`, `risk_state_payload`,
`policy_payload`, `derived_payload`. All serialize through existing
`risk_records.content_hash` / `canonical_json.canonical_bytes`.

Validate first, then normalize. Reject duplicate semantic identities; never
silently turn two conflicting rows into one, and never use first/last-wins to
resolve them. Use explicit string enum values in sort keys, not object repr,
enum hash, Python set order, caller insertion order or numeric float coercion.

| Collection | Canonical key / treatment |
|---|---|
| RiskInputs.accounts | venue_id.value |
| AccountState.pools | (listing segment.value, asset) |
| AccountState.positions | (listing segment.value, symbol); already unique per account |
| AccountState.working_entries | (listing segment.value, symbol, client_order_id) |
| RiskInputs.venue_operating / venue_authorizations | venue_id.value |
| instruments / markets / fees / policy funding / derived instruments | (listing segment.value, symbol) |
| RiskInputs.brackets | (listing segment.value, symbol, source.value); preserve tiers inside each table |
| RiskInputs.reservations | reservation_id; include all row fields unchanged, including intent/trade/key/dispatched/expiry |
| RiskInputs.outcomes | (closed_utc_ns, trade_ref); validate book/key/time and use this same total order in computation |
| Spec underlying_sub_types | sorted labels after duplicate validation; they are sector memberships |
| unknown_position_symbols | sorted symbols after duplicate validation |
| SymbolQuality/GlobalQuality ntc_codes | existing canonical NTC catalogue order, unique as reason codes |
| BookTerms.clusters | sorted members inside each validated disjoint cluster; groups sorted lexicographically |
| stress, correlation, sigma and named gate maps | existing canonical object keys; tuple-key maps become sorted explicit key/value rows |
| policy.downward_multipliers | numeric ascending multiset of finite Decimal factors; preserve duplicates (two .5 factors multiply twice) |
| state.kelly | strategy_version_id, after adding uniqueness validation (current next() lookup is first-wins on a forged duplicate) |
| state.last_losses | full InstrumentKey, after uniqueness validation |
| state.outcomes_seen / incident_ids | existing sorted membership-ID form; reject duplicate forged rows |
| other state ID collections | sort only where contract proves membership-set semantics and no retention/order effects; document R11 before broadening |

Reservation order is never a FIFO priority in R9: caps intersect the complete
snapshot, while dispatch ordering is an R11 execution concern. Preserve duplicate
published/own relationships and their identity fields; normalization is not an
alternative to the existing working-entry/reservation deduplication rules.

The normalized object must be what evaluation and the verifier consume as well
as what hashing names. A hash-only sort with order-sensitive computation is not
acceptable. Keep original captured bytes separately when an adapter needs a raw
source receipt; do not pretend normalized semantic data are the original wire.

### Ordered sequences: never generic sorting

Preserve and validate:

- Candle bars, their timestamps and timeframe alignment; no sorting can conceal
  duplicate/gapped/backward/forming bars from the statistics/quality gates.
- Scenario days and matching moves rows; coin columns may only be permuted with
  the entire matrix consistently at construction, and the existing constructor
  already requires canonical sorted columns. Do not reorder rows independently.
- Bracket tiers (contiguous floor/cap intervals and monotone maintenance/leverage).
- Depth price levels (bid descending, ask ascending), schedules with temporal
  start/end semantics, and paired metadata. Reordering is malformed, not an
  equivalent snapshot to repair silently.
- TP/trailing execution plans and setting preconditions; evidence references
  until their producer explicitly declares set semantics.
- Fault/response/outcome chronology, NAV/equity points, trip creation sequence,
  guard-disagreement windows and event/hash chains. At equal outcome time use
  the already adopted trade_ref tiebreaker, rather than arrival order.

## Guard and authority wire boundary

`guard_wire.encode` is canonical for a typed wire value, not for semantic sets
inside tuples. Raw snapshot SHA fields in ApprovalProvenance must continue to
name the actual accepted typed wire bytes. Do not hash a consumer-reordered
GuardFacts object and claim it was the signed/cited original snapshot.

For full semantic permutation invariance of guard collections, coordinate a
shared producer/wire normal-form contract before changing consumers:

- Venue maps remain maps. Position facts are unique and sorted by symbol within
  each venue. Registered authority symbol/family/exclusion/venue/side memberships
  are unique and sorted by the appropriate string enum value or symbol.
- HumanResume.scope is a sorted venue membership list. HumanResume events keep
  their chronological `(at_ns, resume_id)` order; conflicting duplicate IDs fail.
- Ceiling allowed_families is a sorted unique membership list. Its SHA is a
  human-authorized content reference: a global reorder/hash change requires a
  version/migration review, never a compatibility fallback accepting either hash.
- Live source and explicit virtual-book source must remain distinct. The new
  GatePolicy/source/canary metadata proposed in the gates map must also be bound
  by policy/context hashes and normalized by declared collection semantics.

Minimal R10 D2 can permute core input positions/reservations/maps while holding
the authentic cited guard receipt fixed. If the broader test also permutes guard
tuples, its producer must emit/validate the new wire normal form first. A second
semantic guard hash is possible only as an explicitly versioned separate field;
it must not replace or mislabel the required raw provenance hash.

IntentKey has no unordered collection: existing trade_intent_id v2 golden bytes
stay unchanged. AuthorityScope memberships are semantic sets, but full intent
bytes appear in RiskCheckRecord. Normalize them at the authority/intent producer
contract or in an explicitly versioned decision payload. Preserve TP/evidence
ordering; do not rewrite arbitrary historical intent records after sealing.

RiskLimitSet.families already has fixed ContractFamily order. allowed_families
and allowed_margin_types have set-like membership semantics but participate in
human-bound limit hashes; any change to their normal form needs an explicit
limit schema/version migration, not a silent rewrite of prior authorizations.

## D1–D7 / P7 / P8 test design

| Requirement | Exact R10 proof |
|---|---|
| D1 | Same intent, validated normalized inputs, state, limits, policy and stored derived object; freeze now/reservation_id/at_utc_ns/prev_hash. Compare complete verdict, approval payload and canonical check-record bytes/hash. Different record timestamps or prev_hash intentionally produce different records. |
| D2/P8 | At least two accounts, pools, held instruments and own reservations, including same bare symbol on different segments. Independently permute each proven set-like tuple and mapping insertion order, then compare full payload/record bytes. Validate duplicates/conflicts still fail closed. Do not shuffle bars or event chronology as if equivalent. |
| D3 | Fresh subprocess for each PYTHONHASHSEED=0,1,4242, without -I as explicitly required; controlled repository imports and a fixed stored fixture. Compare emitted canonical bytes/SHA and child module paths. No sorting by repr/hash. |
| D4 | Construct/validate and evaluate fixtures under low precision, hostile rounding, Emin/Emax and enabled traps in localcontext; restore the ambient context afterward. Include high-price inverse arithmetic, small grids and multiple TP fractions. Existing Fraction/fixed-Context kernels are reused, not retested indiscriminately. |
| D5 | Existing architecture no-I/O/clock/random scanners plus replayed fixed now_utc_ns and IDs; no generated UUID/random/reservation ID inside L0. Parent/process clocks and hash seed may affect the test harness, never the evaluation payload. |
| D6 | Pin one full standalone canonical RiskCheckRecord text and independently precomputed SHA, with literal timestamp/prev_hash/context versions. Existing R2 legacy wire/hash goldens remain unchanged. Never derive the expected golden by calling the production hash in the same assertion. |
| D7 | Serialize/deserialize exact stored quantized instruments, full ScenarioSet, matrix, declared RiskMethod fields, stress moves, limits, normalized inputs, pre-decision state and policy/source snapshots. Replay does not call derive_inputs, pull current bars, use latest state or refetch a live guard. Assert identical complete record bytes. |
| P7 | Change dashboard benchmark/display-only daily-PnL context at fixed actual risk context: no additional risk input field and identical output/hash. Do not substitute a different real loss history or change equity/margin/Kelly evidence and call that a display-only change. |

Potential D4 gap to exercise: ProtectionSpec and approved TP validation currently
sum Decimal quantities/fractions directly using the ambient context. A test that
builds its fixture before entering the hostile context would miss constructor
context dependence. Audit those validators as part of D4, while keeping the
global numeric encoder unchanged.

The P7 wording needs this precise distinction: the actual TradeOutcome.pnl_net
is presently part of the fully hashed input snapshot, even though R9 sizing
reads its R/risk/quantity/time fields. Never remove actual historical PnL from
provenance just to make a benchmark test pass. If the intended P7 test varies
that field rather than display context, specify a versioned semantic decision
projection versus a separately retained raw evidence hash before implementation.
Existing action target_ref is an execution identifier, not a monetary target.

## Replay payload and compatibility requirements

- Proposed payloads carry an explicit schema version. Share their exact typed
  definitions between production and verifier; share encoding/validation, not
  the independent gate or sizing arithmetic implementation.
- Reconstruct RiskMethod's derived binary ewma_lambda from its bound explicit
  half-life using the existing validated method factory. Keep that binary float
  out of canonical JSON; never permit floats or stringify repr(float) in hashes.
- Store all DerivedInputs fields needed to reconstruct the typed object. If R10
  gates begin consuming volatility readings/floored or ATR bars, extend the
  bound derived payload; the current hash explicitly lists only qualities,
  sigmas, ATR values, method/scenario/matrix/stress.
- Record or content-address the exact pre-decision RiskState, EvaluationPolicy,
  normalized RiskInputs and declared derived payload. A direct context hash or
  an explicit verified prior-state record-chain link is required; merely using
  a same-time/latest state lookup is not replay proof. R11 owns persistence.
- New R10 approvals/prior reuse require the exact current versioned semantic
  inputs/policy/derived hashes and fresh recomputed gates. No dual-hash fallback
  accepts a bad current hash. Legacy R2 record/approval readers retain their
  established optional-field omission rules; sealed old records are not mutated.

## Structural-invalid mutations versus legitimate forged gate reports

Pydantic model_copy(update=...) bypasses validation. It can manufacture duplicate
positions/reservations, mismatched venue/book/symbol parts, None for required
facts, NaN/Infinity, a broken bracket rectangle or unpaired timestamps. Gate
tests must identify whether a case is intentionally structural-invalid or a
schema-valid forged report. gate_open=True on STALE/UNKNOWN is deliberately
representable by SymbolQuality, and R10 must recompute the raw state predicate.
Revalidating alone does not solve the P3 forged-gate requirement.

Any full structural validation/canonical projection is ENTRY-ONLY and follows
the protective branch. Reductions must still avoid entry market/stat/policy
reads and succeed with poisoned entry-only facts. The reduction-specific hash
projection already supports that boundary; do not replace it with a hash or
revalidation of all RiskInputs.

For an invalid nonfinite RI snapshot, error reporting itself cannot blindly
call content_hash on the same noncanonical value. Define the malformed-input
receipt/rejection contract with the composition root, using actual captured
bytes/reference when available. Never invent a zero SHA, default prices, or a
synthetic valid snapshot. This is an R10 input/error-contract gap to resolve,
not a reason to relax canonical JSON or the protective-action invariant.

## Implementation order after R9 acceptance

1. Reconcile this note with gates-map and quality/replay plans; decide the
   versioned context payload and raw-versus-semantic guard/benchmark boundary.
2. Add typed input/state/policy/derived normal forms, duplicate validation and
   consistent outcome tie ordering; keep meaningful ordered sequences intact.
3. Implement R10 gates over raw current facts, including book/source admission
   and virtual OWN latches. Recompute them before prior reuse and independently
   verify them; an empty R9 gate_codes tuple cannot attest a current open gate.
4. Add deterministic/golden/replay unit fixtures plus P3/P7/P8 in the designated
   third property file, reusing completed R3–R9 evidence where unchanged.
5. Add the R10 mutation catalogue (especially M30–M37,M43,M90–M93 and all-symbol
   checks) and run its authoritative phase gate. This note claims no completion.
