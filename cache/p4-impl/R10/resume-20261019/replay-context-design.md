# R10 D7 pure stored decision context, version 1

Same existing R10 claim. New files only: src/trader_domain/risk_replay.py and
tests/unit/risk/test_r10_replay_context.py. No changes to evaluator/verifier,
legacy R2 records, approval seals, source adapters, storage ports or router.

## API and exact hash meaning

DecisionContext.capture(intent, inputs, limits, pre_state, derived, policy,
record_prev_hash=..., record_at_utc_ns=...) validates a complete fresh-decision
context. It does not evaluate a decision or compute statistics. The initial API
requires those six typed dependencies; it does not claim a minimal protective
action context with absent entry dependencies, or serialization/reuse of a prior
answer. Existing evaluate protective-action semantics are unchanged.

DecisionContext.to_bytes() revalidates the complete envelope and writes it through
the existing canonical encoder. DecisionContext.from_bytes(data,
expected_context_hash=...) uses the strict existing reader, typed schemas and
canonical-byte equality. The external context reference is required. Duplicate
JSON keys, fractions/exponents/nonfinite JSON numbers, unknown or missing fields,
wrong version/type, mismatched hash and noncanonical bytes fail closed.

context_hash is SHA-256 of the complete canonical PAYLOAD, including version=1,
all six dependencies and the fixed audit timestamp/previous-record hash. It is
not SHA-256 of the envelope file, which also contains context_hash. It is a NEW
content reference, not a replacement for inputs_hash, policy_hash, derived_hash,
scenario_set_hash, guard wire SHA or the legacy record hash. In particular, it
binds exact pre-state and VolEstimate.readings/floored and AtrEstimate.bars that
the legacy derived hash does not currently enumerate. Different audit coordinates
intentionally produce a different context reference.

DecisionContext.replay() revalidates stored originals, reconstructs explicit
typed dependencies and invokes the existing pure evaluate function without a
prior. ReplayedDecision carries context_hash, the complete GateAnswer and the
existing sealed RiskCheckRecord. The check record itself is unchanged; the new
wrapper associates it with this exact context. R11 must persist that association
before action and retain the cited context reference independently. Neither this
hash nor GuardOrigin is a source-authentication mechanism.

## Typed reconstruction and provenance

- Intent, normalized RiskInputs, complete RiskLimitSet and exact pre-decision
  RiskState use their existing Pydantic validators. State is stored in full,
  including Kelly/loss/day/NAV/working/resume/authority-related fields; no latest
  state lookup exists.
- Policy, BookTerms, GatePolicy, instrument statistics, scenarios, correlation
  pairs and stress pairs have explicit stored schemas and constructors. Tuple-map
  duplicate keys are rejected before dictionary reconstruction. No generic
  dataclass reflection/casting, pickle, dynamic import or I/O is used in L0.
- The declared RiskMethod registry namespace is a float-free JsonObject with
  exactly METHOD_KEYS, validated by the existing typed RiskMethod.from_values
  factory. Source method validation runs before omitting ewma_lambda, so a forged
  derived float is rejected rather than repaired silently. Decode reconstructs
  EWMA from the explicit half-life with the same factory. Policy and CVaR method
  are stored independently rather than assuming they are interchangeable.
- Full ScenarioSet preserves ordered days and aligned move rows; full matrix,
  group labels, short-history membership, sigmas, stress maps, VolEstimate fields
  and ATR fields are retained. Existing constructors validate chronology,
  rectangles, quality/presence and the cited scenario hash. No fresh bars enter.
- CeilingView and GuardFacts are their existing exact canonical ASCII wire
  records, decoded with guard_wire.decode. Tuple ordering and source snapshot
  hash semantics stay intact. GuardOrigin, leverage bracket reference and canary
  source remain explicit policy facts. Unknown facts remain None and replay the
  same refusal instead of being replaced with a synthetic passing producer.
- Frozen outer models do not make nested dictionaries immutable. Therefore both
  to_bytes and replay revalidate and recheck the stored hash; nested mutation
  cannot silently reuse the sealed reference.

Schema additions/semantic changes require an explicit context-version review.
This module does not load historical Python code dynamically. Cross-release
replay must compare the retained original complete record/hash under the proper
engine release; the stored engine_version remains a caller-supplied bound fact.

## Focused proof and limits

The tests deserialize actual context bytes and compare the complete original
GateAnswer, approval/verdict and RiskCheckRecord, with derive_inputs and all
imported Stage A derivation functions patched to raise. A fresh isolated Python
child consumes only stored bytes plus the external hash/import-root arguments;
it imports no fixture/case objects, asserts original repository module paths,
bombs Stage A and common host-time access, then emits complete canonical outputs
for exact parent comparison. Linux-focused receipts pin the actual file hashes.

Other controls cover all four additional families (inverse perpetual, linear and
inverse delivery, TradFi), exact old versus later resume state (quantity1 versus
.8), metadata omitted by the legacy derived hash, policy/limits/intent/clock/audit
binding, missing producers, malformed/rehashed schemas, duplicate pair keys,
scenario chronology/hash, original wire bytes and nested mutation. The first
Windows run had30PASS/1invalid test-limit mutation; that attempted tighter global
leverage contradicted family ceilings and was corrected to a valid tighter volume
limit. That earlier failure receipt stays unchanged.

This supplies the pure R10 D7 replay contract. R11 persistence/audit linkage,
atomic reservations/dispatch, full D6 pinned golden and the whole authoritative
R10 Linux gate/mutation acceptance remain separate work. No broader phase gate
is claimed by the focused receipts.
