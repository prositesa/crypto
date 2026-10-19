# Independent D7 read review

Reviewer: `/root/router_tests`, same canonical R10 claim. No production/test edits,
test reruns, router calls, mutation execution or whole-gate claim in this review.

Disposition: no blocking finding for the new pure, fresh-decision stored-context
contract at the exact bytes below. R11 durable storage and audit linkage remain
outside this disposition.

- `src/trader_domain/risk_replay.py`:
  `fc13032f0bfddbea567b208f9a35401020fd2de23390831e3af2a2c89f4641fb`.
- `tests/unit/risk/test_r10_replay_context.py`:
  `5cd1fec1b22447a9cb0c2c771d5b7cc60a6b4a85922442b6dcc3f241ea6b84bf`.
- Existing focused Linux receipt `replay-context-linux-42.json`:
  `e3cbb7de0234b8f0ca5679af6c06f4b20a93c57455e564361ae1814ea3e27367`.
  Independently read back exit 0, 42 PASS in 5.75s, matching complete before/after
  watched inventories. XML has 42 tests, zero failures/errors/skips. Existing
  immutable offline image is `sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba`;
  source is mounted read-only, network none, pull never. These are the helper's
  executed tests; this review did not rerun them. The earlier fd33d80 test hash
  and its 41-case receipt remain historical.

## Dependency and hash completeness

Read every new source method and the complete current test file, plus the
existing constructors/codecs invoked by reconstruction. `_Policy` (line 153)
stores all current `EvaluationPolicy` fields. Its explicit aliases are only
`guard_wire -> guard` and `ceiling_wire -> ceiling`; the test compares field
inventories and reconstructs policy equality/hash. BookTerms, every GatePolicy
freshness/enable field, funding, multipliers, stage, reference equity,
reservation/engine identity, venue terms, slippage, authority/canary/source facts
and optional swing/open-move originals survive.

`_Derived` (line 360) stores each instrument/key, every VolEstimate field
(including coin, readings and floored), all ATR fields including bars, the full
ordered scenario days/moves/sigmas/short-history set, matrix coins/groups/pairs,
the independent CVaR method, stress maps and the cited scenario hash. This is
stronger context binding than the existing `derived_hash` metadata enumeration;
the tests explicitly demonstrate that distinction. No legacy hash is redefined.

`_Payload` (line 414) additionally binds the complete intent, normalized inputs,
limits, exact pre-decision RiskState and fixed audit coordinates. The external
context hash covers this complete canonical payload, including version 1. It is
not a file/envelope hash, nor a replacement for the input/policy/derived/scenario
or chain hashes. The state regression makes old state approve quantity 1 and
later resume state approve .8, preserves the original record and changes the
context hash. There is no latest-state lookup.

## Strict decoding and nested integrity

`DecisionContext.from_bytes` (line 487) requires the caller's separately retained
expected hash, uses the existing strict JSON reader, validates the entire typed
payload and finally checks exact canonical-byte equality. Version is a strict
integer fixed to 1. The new stored models forbid extra fields and use explicit
strict integer/bool/string and float-free Decimal schemas; required fields have
no guessed defaults. Existing input/limit/state validators remain active.

`_Method` requires exactly METHOD_KEYS and uses the RiskMethod factory to rebuild
the derived EWMA float from the explicit half-life. Capture validates the source
RiskMethod before omitting that float, so a forged EWMA does not get repaired
silently. Policy and CVaR methods are stored separately.

Duplicate stress and correlation keys are checked before dictionary construction.
Existing DerivedInputs, ScenarioSet and CorrelationMatrix constructors enforce
instrument uniqueness, scenario hash, sorted/disjoint coin sets, chronology,
rectangle shape, finite positive scenario sigmas and complete bounded rho pairs.
Both raw input normalization and nested model reconstruction are repeated on
read. The tests exercise resealed malformed versions/types/extra/missing fields,
unknown/missing method entries, duplicate pairs/stress, backward days, mismatched
scenario hash, broken volatility quality/presence and noncanonical guard wire.
Strict-byte controls include stale internal/external references, duplicate JSON
keys, whitespace and a binary floating-point value.

GuardFacts and CeilingView are stored as their exact canonical ASCII wire bytes
and restored by the existing strict decode, which checks missing/unknown fields,
types/enums, Decimal bounds and byte equality. Source metadata remains explicit;
neither the context hash nor GuardOrigin claims source authentication. Unknown
producer fields remain None and reproduce the original refusal. No safe-box
mirror is replaced by a fabricated fresh virtual source.

Frozen outer Pydantic models still contain mutable maps. `to_bytes` (line 481)
revalidates through a plain deep representation and checks the payload hash;
`replay` (line 496) passes through the same strict encoded readback. The nested
sigma-mutation test therefore fails before serialization or replay can reuse the
old reference. Changing an object and deliberately creating a new valid content
reference is a new context, not an authenticity assertion about an old one.

## Replay and output linkage

Replay restores only the six stored originals and calls the existing pure
evaluator with no prior answer. It then uses stored audit coordinates to create
the complete sealed RiskCheckRecord. No source method reads a host clock, bars,
network, filesystem, current state or current guard, or invokes Stage A.

The current fresh isolated child receives only serialized bytes, the external
hash and an import root; it imports no fixture/case modules. It checks both
production module paths, replaces all five imported Stage A functions and common
host-time functions with failing sentinels, and returns full canonical
answer/verdict/approval/record text. Parent comparisons use the original verified
positive, not a newly recomputed expected value inside the child. Additional
positives cover inverse perpetual, linear/inverse delivery and TradFi. The
initial API honestly requires a complete context and does not claim absent-entry
dependency/protective-minimal serialization or prior-cache persistence.

`ReplayedDecision` carries context_hash together with answer and record (line
426); the old RiskCheckRecord format remains byte-compatible. This pure result
association is sufficient for this scoped D7 contract. R11 still must durably
persist/cite the context before dispatch and bind that independent reference to
the audit record. Cross-release replay must retain the correct engine release
and compare its complete original record; an engine_version string is bound
metadata, not executable-code attestation. Focused proof does not replace the
pending full R10 gate, mutation acceptance or R11 transactional proof.
