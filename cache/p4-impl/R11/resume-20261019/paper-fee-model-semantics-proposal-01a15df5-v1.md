# Native PAPER configured-model fees: minimal source/API proposal

Status: CACHE ONLY, UNADOPTED, NOT IMPLEMENTED OR TESTED. This is a concrete
engineering contract for root/peer review after the separately scoped dry-run
component. It adds no threshold, user confirmation, LIVE permission or source
completion flag. Existing fee custody evidence and all original failures remain.

## Specification basis and limits

`docs/spec/master-prompt.md` M10/M25 keeps deterministic risk authority and human
hard limits; M55 closes missing/corrupt critical data; M73 forbids invented
exchange facts. M75 explicitly names fee/execution assumptions in backtesting;
M76 requires PAPER to resemble real execution, including fees, as closely as
practical. Neither section supplies a numeric lifetime for an unchanged locally
configured fee model. `RULES-PRECEDENCE.md` remains controlling; later real-money
launch amendments do not turn PAPER rates into a LIVE account tier.

The adopted Phase4 defaults in `readme-answers.md`133 and original P4 PLAN1333-1334
provide `paper.fee.maker_rate=0.0002`, `paper.fee.taker_rate=0.0005`, explicitly
example model rates; the actual tier comes from `commissionRate` in Phase5.
The native loader already holds any legally selected replacements and complete
origin history. The user's net-cost requirement in readme138 still requires
real account-tier costs for LIVE. This proposal makes no tier-accuracy claim.

Proposed interpretation for ROOT ADOPTION: an unchanged, actually selected
PAPER/SIMULATION fee MODEL remains that local model until its native config is
closed/superseded. Its validity is conditional on the real configuration
association; it is not an aging exchange observation. That is a source semantics
choice inside existing model assumptions, not a new numerical risk policy.
The specification permits this interpretation but does not itself prescribe its
API or prove current source ownership. Until root adopts and implements it,
current native FeeSource remains unavailable and the old fee gate stays closed.

Initial implemented scope would be PAPER and SIMULATION only, on the existing
native Binance composition. BACKTEST/LIVE and other venue producers are not
silently granted this source. This is a finite implementation boundary, not a
new product restriction on those modes.

## Reuse existing records; leave FeeRates unchanged

Do not add a second fee/configuration DTO and do not add source flags or new
fields to `risk_inputs.FeeRates` or `RiskInputs`. Their old fields, defaults,
serialization, graph shapes and hashes remain exactly unchanged.

Reuse existing `PaperFeeSelection` (both actual rates and their complete
`PaperConfigKeyOrigin` histories). Keep actual `PaperConfigActivation`, its
native registration/load and original private references in the existing owner.
Only the actual owner can bind these to a source. An equal public activation,
selection or hash remains historical/inspection data.

Append two OPTIONAL trailing fields to existing `risk_evaluate.EvaluationPolicy`
after the existing optional fields; do not change any old constructor argument:

```python
paper_fee_selection: PaperFeeSelection | None = None
paper_fee_effective_at_utc_ns: int | None = None
```

Both absent selects the unchanged legacy age-based fee branch. Exactly one
present is invalid, never a favorable default. Both present declares the local
configured-model branch. `PaperFeeSelection.source_kind` is already the exact
literal `PAPER_CONFIGURED_MODEL`; no `active`, `complete`, `fresh`, `trusted` or
`current` Boolean is added.

Keep `GatePolicy` and `GatePolicy.canonical()` unchanged. `fee_max_age_ns=None`
continues to mean unavailable age policy for legacy/observed rates, never
unlimited. For the INITIAL model branch, propose requiring that field to remain
None: a supplied numeric age and a configured-model declaration together are
rejected as mixed semantics, rather than silently ignoring a caller setting.
This shape choice needs root disposition before implementation. No numeric age
is invented by it; the model declaration is a separate explicit operand.

`FeeRates.as_of_utc_ns` in the model branch equals the ORIGINAL activation
`activation.final_time.activation_utc_ns`. It means LOCAL_CONFIG_EFFECT only in
that explicitly recorded branch. It is never now, a row-authorship timestamp or
an exchange response timestamp. The existing rate fields are direct copies of
the genuine selected maker/taker values, without discount/rebate/clamping.

## Exact finite record codec and old hash preservation

Do not attempt `content_hash(PaperConfigActivation)` or generic dataclass dumps.
`risk_records.plain` handles models/maps, not these dataclasses. Full activation
also duplicates the heavy clock/genesis/risk graph and includes RiskMethod's
derived float, deliberately excluded from existing canonical method records.
Importing activation into `risk_inputs` would also introduce the existing
`paper_config -> virtual_account -> risk_inputs` cycle.

In existing `trader_domain/paper_config.py`, add only finite functions over the
EXISTING records, with no registry/configuration/I/O import:

```python
paper_fee_selection_record(selection: PaperFeeSelection) -> JsonObject
paper_fee_selection_from_record(record: Mapping[str, object]) -> PaperFeeSelection
```

These are codecs, not another DTO or source factory. The writer first uses the
existing strict selection/origin copiers off-lock, then explicitly enumerates
the seven selection members and all existing origin/history/actor members.
It uses the one existing canonical Decimal/text/integer serialization. The
reader requires exact known members, exact existing enums/literals/native
integer semantics and Decimal text, constructs the existing records and runs
their existing strict copiers. No `**unknown`, coercion of floats/ints to rates,
missing metadata defaults, historical JSON repair or registry fallback.

All original `value_json`/rationale/evidence strings and supplied history order
are preserved literally; old malformed-but-legally-retained value_json is not
reparsed. Selected numeric Decimal text uses the existing canonical encoder,
which intentionally removes insignificant zeros. Original Decimal encodings
remain in the actual native retained graph; do not claim their numeric wire
text is an additional exact-byte archive.

In the ACTUAL existing replay class `risk_replay._Policy` (there is no class
named PolicySnapshot in current source), append ONE optional field:

```python
paper_fee_model: JsonObject | None = Field(
    default=None, exclude_if=lambda value: value is None
)
```

Its present object has exactly:

```json
{
  "basis": "LOCAL_CONFIG_EFFECT",
  "selection": "the exact finite PaperFeeSelection record object",
  "effective_at_utc_ns": "the original typed activation integer"
}
```

`_Policy.of` supplies that object only when BOTH domain operands are present.
`_Policy.restore` validates the exact three-member shape/basis/time and restores
the existing selection plus T; absent field restores both None. It must not
infer a model because rates happen to equal defaults. Explicit null is omitted
by this NEW field only. Do not turn on global exclude_none/exclude_defaults:
old explicit null members must stay in old graphs.

`EvaluationPolicy.policy_hash` first builds the EXACT old mapping. Only for the
present valid pair does it add `paper_fee_model` with the SAME canonical object
used by `_Policy`. With pair absent, no key is added: all old policy hashes,
v1/v2 context bytes/hashes and old FeeRates/RiskInputs graphs stay exact.
`_Gates`, context version constants, old row serializers and old record seals
remain unchanged. New model contexts have a deliberately different policy hash;
old releases can reject their extra field rather than misinterpret it. This is
not a promise that old binaries can read a new semantic branch.

Both fields/payload must be validated before use. Keep public constructors
historical only: decoding this record does not prove a real loader invocation,
actor authentication, an ACTIVE configuration or currentness at publication.

## Pure historical eligibility and independent verification

The exact proposal is one configured model for the WHOLE fee table in this
collected PAPER/SIMULATION decision. Mixed observed/model rows are unsupported
in this initial branch. That avoids introducing per-row source DTOs/markers.
Required instruments and all retained obligations remain covered through the
existing collector/kernel rules; a missing row never gets a synthesized fee.

Legacy branch (both operands absent): keep every existing age-based test and
boundary unchanged: `fee present AND 0 <= now-as_of <= explicit_max`; None max
still fails. Old negative rebates retain their existing meaning and bounds.

Configured-model branch (both operands present):

1. Exact PAPER/SIMULATION book matches intent, inputs and selection. Exact
   `PAPER_CONFIGURED_MODEL` source kind and valid original selection structure.
2. T is an existing FeeRates/TimeNs-representable native integer, not bool; no
   future activation: `inputs.now_utc_ns >= T`.
3. Every supplied fee row has maker/taker numerically equal to the declared
   selected pair and `as_of_utc_ns == T`. Rows retain exact InstrumentKey
   identity; no missing-key or cross-book filling and no mixed time bases.
4. Existing FeeRates rate bounds still apply. Notably current configured keys
   allow inclusive rate1 while FeeRates requires rate<1. Keep the valid config
   and its custody/history; a rate1 model cannot create usable FeeRates and must
   become unavailable/CALC_FAILURE. Do not change the registry or clamp it.
5. Proposed shape restriction: `gate_policy.fee_max_age_ns is None` for this
   distinct model branch; None alone never selects or opens the branch.

These are historical mathematical-consistency checks. They do NOT prove the
model's configuration was still active at the evaluation/publication moment.
No public flag is allowed to donate that fact.

Implement the evaluator branch in existing risk_evaluate fee gating. Implement
the verifier's matching book/source/T/nonfuture/rates/table checks independently
in risk_verify using its own Fraction/scalar comparisons; do not call the
evaluator's eligibility helper, sizing or source-custody code. Shared finite
canonical serialization is permitted; a copied validator result is not the
independent fee check. Existing approval policy_hash comparison binds the new
declaration through the verdict seal/context.

All fee consumers retain the same actual cost arithmetic, maker/taker role,
rebate handling and cash-reserve rules. They read the same FeeRates values;
this proposal changes source interpretation, not economic formulas.

Domain replay can therefore prove: which declared local model and original T
were used; rate equality/nonfuture/book consistency; all unchanged kernel
economics and independent arithmetic; integrity of policy/context/verdict
binding. It cannot prove native producer truth, current ACTIVE status, loader
completion, continuous freshness, exchange-tier accuracy or dispatch authority.

## Existing owner read and native SAME-root custody

Extend the existing fixed `PaperConfigurationOwner`, rather than construct a
second owner or caller Settings wrapper. Its public `fee_rates(key)` may satisfy
the existing FeeSource protocol for its fixed actual book. Use the original
native source composition and actual registered root state only.

For each read, capture the actual SAME repository root and find its actual
book's `_OwnedVirtual` and `_ConfigActive`. Require that existing fixed owner's
registration/native load and activation association, supported book/key segment
and exact original selection. Copy selection and construct keyed FeeRates/T
outside the publication lock. No clock/loader/validator/network refresh occurs.
The genuine native invocation is already ended: do not replay it to manufacture
new completion. A copied public activation is not a permissible source input.

UNAVAILABLE/CLOSED/unregistered/unsupported configuration or unrepresentable
rates returns None; malformed internal source association fails unavailable.
The historical `capture()` behavior stays unchanged and still retains the old
activation after close. Only the fee accessor refuses it as current source.
Closure remains sticky and reload remains unsupported.

A native collector MUST capture one actual root and retain the private actual
config/load/activation references while deriving BOTH policy operands and the
complete FeeRates table. Do not compose independently captured public rates and
public selection graphs and call them native. A private helper can reuse the
existing owner state with the collector's held native operation; it accepts no
public completion token or donated successful terminal. Exact operation identity
and the actual repository/owner association must be retained as in current
native source contracts.

Any rate/config loss/change/retirement must close the original source through
the same governing root BEFORE another applied model can be used. This slice
adds no reload, repair or second activation. A source-only close may leave the
financial stamp equal; actual root/config-leaf identity is what invalidates
preparation. The returned public FeeRates remains historical inspection data,
even when originally produced by the genuine owner.

## Mandatory novel-positive repository boundary

A domain/policy-only implementation is insufficient: current raw
PreparedDecision/DecisionContextV2 can otherwise donate a model declaration.
Claim `src/trader/risk/memory_store.py` together with the fee source slice.

Preserve duplicate-first: an exact committed retry returns its ORIGINAL receipt
before any source/clock reads, including after config closure. It is historical
and gets no renewed time, rate, expiry or dispatch permission.

For a NOVEL executable risk-increasing model-based candidate, including widening
protection, require after ordinary context validation:

- actual captured baseRoot/book/native owner is registered and its exact private
  state is `_ConfigActive`; generic repository/foreign book/public activation
  graphs are insufficient;
- context's canonical model selection and T equal the actual owned activation's
  selected model and original final activation T, and its FeeRates table has the
  exact model values/T for the actual keyed coverage;
- retain the actual private load/config/activation association through off-lock
  copies/replay/allocation; final EXISTING whole-root CAS must still use that
  same predecessor and cannot rebase around a config close or A-B-A;
- build no second root/lock/commit route, no optional source-aware flag and no
  native permission from equality/hash alone. Source validation/copy stays
  outside the tiny publication lock; its final check is bounded actual identity
  plus the existing CAS.

This is a fee-only cutset, not completion of mandatory full69/18P temporal
admission. The current final-clock/compiler/full-native collector obligations
remain. Keep any unsupported final source boundary explicitly closed. Valid
minimal reductions, rejected audit records and non-executable previews do not
need positive model source evidence. Do not make fee insufficiency block safety
reductions or make a rejected audit manufacture positive fee custody.

Historical replay after closure may still reproduce the old declared math.
Only exact receipt recovery is duplicate authority; another novel commit cannot
reuse that old model declaration to reopen the source. Dispatch still needs the
real recheck; the approval response may already be late.

## Temporal and unresolved boundaries

Original temporal inventory fee predicate is T09. Legacy branch retains its
original finite freshness interval. The model declaration adds only T>=original
activation T as its UTC lower bound; actual ACTIVE-config membership/closure is
a governing-source obligation, not an invented numeric upper age. A future
compiler must represent BOTH that actual source association and all other
consumed intervals. `[T,infinity)` for this scalar is not a currentness or ENTRY
certificate. Source closure has a real root coordinate; do not invent a UTC for
an old closure that never recorded one.

Issues requiring explicit root/peer disposition before a claim:

1. Adopt/reject local model validity conditional on actual ACTIVE config, and the
   proposed no-mixed-table/no-supplied-numeric-age initial shape.
2. Confirm the optional pair/one optional replay object placement preserves all
   old graphs, including v1/v2 explicit nulls, and whether older binaries rejecting
   new contexts is acceptable under current compatibility policy.
3. Historical selection copier validates original metadata/history structure;
   genuine selected CONFIG_ROW value-to-rate association was proved by the
   original whole loader. The L0 model must not claim it reran/authenticated that
   loader. If additional independent selected-row parsing is desired, specify
   the ORIGINAL latest-value grammar separately and never parse/repair older
   legal malformed history. Do not silently add a new history validity rule.
4. Confirm exact fixed-owner/helper operation guards and mandatory memory-store
   association sites, including widening protection and duplicate-first, before
   code. A new public constructor taking an activation/selection is not a fix.
5. Full18P/working-state observation/common nonflat ledger/real fee tiers and
   final current admission remain missing; this source must not claim them or
   widen the separate preview provider into native authority.

## Proposed claim and meaningful later evidence

Production paths needing claim after disposition: existing
`src/trader_domain/paper_config.py` (finite codec only),
`src/trader_domain/risk_evaluate.py`, `src/trader_domain/risk_verify.py`,
`src/trader_domain/risk_replay.py`, `src/trader/risk/paper_config.py`,
`src/trader/risk/memory_store.py`. Review existing
`src/trader/admin/ctl/virtual_account.py` operation guards before deciding if
that genuine composition needs a narrowly claimed edit. FeeRates/risk_inputs
and the separate engine.py preview source are reuse-only, unless a concrete
finding expands scope. No new DTO or generic source module is necessary.

Tests would extend existing paper config source/native wiring, engine gates,
independent verify gates, replay contexts and memory repository modules. Prove:
old canonical graph/bytes/hash exact with pair absent; real loader defaults and
supplied multiversion rates/origins; legacy missing age stays closed; model T
is never refreshed; actual new model branch and independent disagreement
negatives; rate1 unavailability; model/observed mixing refusal; public/foreign
activation donation refusal; real config close and same-stamp root changes
before final CAS retain the winner; exact duplicate after close remains original;
current source insufficiency never affects authentic minimal reductions.

All tests, runtime imports, numerical benchmarking and actual code changes are
NOT RUN/NOT MADE by this proposal. Existing bounded dry-run Windows/Linux
prototype results are separate evidence and do not exercise this new branch.
