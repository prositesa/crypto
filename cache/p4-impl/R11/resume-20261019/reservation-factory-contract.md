# Reservation factory: proposed limited producer contract

Read-only review in the SAME R11 claim on canonical main. NO implementation, test execution, Git/sync/router/memory action or LIVE authority. Root explicitly adopted native **initial margin**, not opening cost, as ReservationView.margin. Future source/test ownership requires a separate root message. Suggested ownership follows root's proposed `src/trader/risk/reservations.py` and `tests/unit/risk/test_reservation_factory.py`; both remain outside this cache-only task.

## One exact proposed API

`reservation_spec_from_context(context_bytes: bytes, *, expected_context_hash: str, expected_release_sha256: str, expected_record_bytes: bytes) -> ReservationSpec`

This is an ENTRY-only pure producer, not a risk gate, dispatcher, ID allocator, clock or repository. Approval alone is insufficient: ApprovedOrderIntent has no margin amount or trade_ref (risk_verdict.py:380-413), whereas ReservationView requires both (risk_inputs.py:936-958). A complete verified ContextV2 already stores the original six dependencies, original supplier wires, complete GateAnswer, release reference and audit coordinates. Reuse its existing validated pure creation boundary rather than copying economic evaluation or verification logic.

1. Read fresh strict typed originals with public `DecisionContextV2.from_bytes(context_bytes, expected_context_hash=expected_context_hash)`. Do not accept a mutable external context instance, clone private serializers, synthesize audit coordinates/release, or derive a replacement expected reference from the context.
2. Call its public `replay` with ALL THREE caller-supplied expected context/release/record inputs unchanged. This enforces stored-input evaluation, complete answer equality, exact executable supplier/provenance bindings, independent verify_approval and every final record byte. Map from the freshly decoded same-H2 originals and replay's actual verified answer. No copied private evaluator or policy restoration logic.
3. Require an actual entry approval, no protection payload, approved/clipped risk increase, original/public dry_run=False and a nonempty typed reservation_id already identical in original policy, verdict and approval. Do not allocate a fallback ID or retrofit one after context hashing. An upstream ID must be selected before evaluation/context capture. A legacy seal without current provenance is not enough.
4. Select the original InstrumentRiskSpec by approval.key/intent.instrument_key. Preserve exact book, listing segment/symbol, family, margin asset, quantity and selected leverage. Existing context/verifier checks establish shape, source and economics; the factory never re-sizes or repairs them.
5. Map fields below and call existing ReservationView/ReservationSpec constructors for strict structure/bounds. Validation/arithmetic faults fail closed as existing ValueError-family evidence/input errors, not a newly invented economic code or usable fallback.

The future application must branch to this producer ONLY for admitted entries. Valid reductions, close/cancel/tightening, dry results, rejected decisions and minimal early faults must not acquire full entry/context dependencies to call it. Calling this ENTRY-only API for them is a caller error, not permission to block their safety path. It must not manufacture a reservation for protection widening.

The prospective flow is capture -> cited_record -> factory using those canonical bytes and explicit references -> atomic commit of context/record/spec/state/IDs. The record does not contain the new spec, so this adds no hash cycle. Before commit, those references are prospective supplied evidence, not proof of a durable independently anchored repository or a measured release/producer. Never substitute self-derived references in the factory. Replay repeats only pure Stage B; repeated evaluation/serialization cost is explicit integration performance debt, not justification to bypass verification. The superseded typed-context proposal is preserved under reservation-factory-history/typed-context-a11e-0a26/.

## Exact field binding

| Output | Sole source/rule |
|---|---|
| reservation_id | Existing non-None approval ID, equal verdict and original policy ID. |
| intent_id, book, symbol, venue | Exact approved identity, already equal stored original intent/verdict/key. Never bare-symbol or cross-account matching. |
| trade_ref | Original intent.trade_ref; NEW_TRADE maps to honest None, actual trd_ reference stays exact for ADD/other verified entry actions. No invented trade ID or rewrite of an H1 original. |
| direction | BUY -> PositionDirection.LONG, SELL -> SHORT. ReservationView uses the risk-intent Side/position-direction type, not exchange BUY/SELL (risk_inputs.py:111-120,951). |
| quantity | Approval native quantity, identical to verdict.approved_quantity; keep contracts as contracts, do not store base-converted quantity. An ADD reserves its approved increment, not total held+increment. |
| entry_price | Approval.entry_price = provenance.worst_entry_price. For an original MARKET intent the actual evaluator may approve a protective LIMIT at its bounded/tick price; never substitute intent.entry_price=None, current mark/last, or a new quote. |
| stop_price | Original declared stop = provenance.declared_stop = stored intent.protection.stop.trigger_price. NOT the tighter attached rounded stop. Existing reservation fences use row.stop_price as declared_stop (risk_evaluate.py:1940-1964). |
| margin_asset | Exact approval/spec margin asset. Keep native coin collateral in coin; never store rounded USD notional as native margin. |
| margin | Root-adopted native initial-margin calculation below, rounded ONLY by existing money primitive. No fees/open loss/funding or whole held wallet inserted into this field. |
| valid_until_utc_ns | Exact existing approval/verdict TTL. Existing verifier binds it to original inputs.now + policy.verdict_max_age_ns (risk_verify.py:1408-1411). No renewal, host clock, new now or max/min substitution. |
| dispatched | False. No network write/accepted H1 binding has happened. False alone never proves no possible transmission; H1 conflict/coverage obligations remain. |
| owning scope | RiskScope.of_venue(venue_of(approval.venue)), even when the judging pre_state scope is AGGREGATE. One book-wide H1 ledger, no duplicate aggregate reservation. |

The evaluator records raw declared stop before stop_toward_entry and carries it in provenance (risk_evaluate.py:1446-1450,2735-2745). Attached stop is deliberately tighter and may differ. Using it as the reserved declared stop would silently reduce the same raw fence liability. Existing provenance tests prove the distinction, but no reservation factory currently binds it.

## Native initial margin and exact unit conversion

Let q be the exact approved native quantity, P the approved provenance-bound worst entry, L the actual selected target_leverage, CS the original inverse contract_size and CV the original linear-contract contract_value. These are source values, not new defaults. Existing initial_margin (risk_money.py:818-833) rounds the liability upward to existing MONEY_QUANTUM (1e-8, risk_money.py:98-100). Its own exact arithmetic is independent of ambient Decimal precision.

| Original quantity unit | Native margin rule, using existing initial_margin |
|---|---|
| BASE | initial_margin(quantity=q, price=P, leverage=L, contract_size=None), i.e. ceil_money(q*P/L) in quote/margin asset. |
| CONTRACT_INVERSE | initial_margin(quantity=q, price=P, leverage=L, contract_size=CS), i.e. ceil_money(q*CS/(P*L)) in the coin margin asset. |
| CONTRACT_LINEAR | Exact base quantity q_base=q*CV, then initial_margin(quantity=q_base, price=P, leverage=L, contract_size=None), i.e. ceil_money(q*CV*P/L) in quote/margin asset. Stored reservation.quantity remains q contracts. |

Use exact rational/defined exact-product conversion for q*CV, never ambient `q * CV` or division followed by quantize. Existing public `contract_linear_notional` gives the exact q*CV*P product (risk_money.py:332-344); its unit-price identity can supply exact q_base if explicitly documented as unit conversion, not a fabricated market observation. Alternatively root may approve a narrow exact conversion helper. Do not import a private evaluator sizing implementation or divide a rounded verdict.approved_notional_usd to recreate native margin. Missing/inconsistent contract metadata, unknown quantity unit/model, unrepresentable/overflowing output must refuse, never assume CV=1/CS=1 or round quantity to fit.

Shorts use a positive native initial margin at P, just like longs. Binance's SHORT opening-cost assumed price can be max(last*1.0015,mark,order) and opening loss is separate (risk_money.py:836-921). The existing FAQ math fixture has order9253.30, last9258.99, mark9259.84, quantity1/L20: initial q*P/L=462.665 while cost_to_open SHORT=470.18392425 (tests/unit/risk/test_risk_math_golden.py:988-1032). This is existing arithmetic evidence, NOT a claim that a factory/engine has approved that particular tuple. Do not swap the opening cost into the margin field or label their difference alone a proven financial defect.

## Opening cash/fees remain an explicit separate debt

PLAN.md:1678 G9g uses N/L + 2*f_v*N for a new candidate and sums reservation.margin + 2*f_v*N for undispatched reservations. ReservationView.margin feeds margin metrics (risk_book.py:784-796) and the gap fence (risk_evaluate.py:1990-1992). Initial-margin semantics are therefore established. Entry/open fees are not part of that native initial margin.

Pool admission is a different consumer: risk_evaluate.py:2082-2096 and risk_verify.py:1194-1200 subtract each undispatched row.margin from available balance, while risk_book.py:1196-1284 separately builds leverage1 pool opening cost plus entry fee. Binance uses cost_to_open/assumed_price with original fresh mark/last; non-Binance rows explicitly use their stated notional-plus-entry-fee assumption because cost_to_open has no Bybit/OKX row. Pool fee is nonnegative original taker-rate data; it is not automatically the ceiling's f_v used in G9g. All those meanings must remain distinct.

Consequently this factory can produce a truthful initial-margin spec, but the current DTO/pool subtraction alone DOES NOT prove full opening-cash+entry-fee reservation across multiple pending entries. This is unresolved integration/acceptance debt, NOT a proven financial bug merely because formulas differ. Do not change schema/cash policy or claim joint cash-cap acceptance in this slice.

Smallest next contract to settle separately: one source-bound opening-cash hold keyed by the SAME book/reservation/approved-context identity and actual pool (ContractVenue, margin_asset), with native cash amount, exact existing selected cost/fee basis and conservative lifecycle. Commit/release it atomically with the initial-margin reservation and consume it in actual pool admission; no new financial numbers/defaults. Root must select/document the cost basis (including actual approved original order/venue rules, leverage, fees, fresh mark/last and rounding) and prove a genuine two-entry joint-cap negative with a real positive boundary. Bybit/OKX missing cost rows, replacement handoff, fill/terminal reconciliation and dispatched correlated coverage remain explicit; do not manufacture a live cost rule from a test assumption.

## Focused tests needed after implementation authorization

- Genuine executable entry/clipped entry with an explicit pre-evaluation reservation ID and complete independently verified originals. Assert every mapped field against original evidence and an independent Fraction/ceil-money oracle, not production initial_margin as the expected-value generator.
- NEW -> None and real ADD trade binding, long/short direction, venue/segment/account separation, aggregate judging scope -> one paying-venue spec; ADD quantity/margin are incremental. No IDs invented for default-None approvals.
- BASE, inverse CS and linear-contract CV where CV!=1. Keep native quantity unchanged, prove exact positive native initial margin and existing upward money quantum, hostile Decimal contexts/high prices/tiny grids. Reuse accepted R9 money evidence; new tests exercise binding/conversion, not a wholesale math rerun.
- Declared stop vs a genuinely tighter attached tick stop; MARKET-original protective LIMIT uses approved worst price; selected leverage/TTL remain exact. A short whose opening cost differs still stores initial margin, without claiming full cash coverage.
- No producer output for dry, rejected, reducing or protection payload; caller safety paths bypass entry factory. Missing ID/provenance/source/spec, wrong family/key/margin asset, modified nested models or validly resealed inconsistent answer/context refuse. Existing ContextV2 controls can be reused rather than duplicated wholesale.
- Future atomic consumer MUST compare full produced spec/economics, not only book/intent/reservation IDs. A syntactically valid ReservationSpec with same IDs but altered quantity/margin/price/stop is not proof it came from this factory. Until that consumer binding exists, no application economic-association claim.
- A real joint opening-cash/fee cap test is REQUIRED for the separate cash-hold contract, not credited by this initial-margin producer. No LIVE/gate activation or full R11/durable claim.

Exact focused source/test/PLAN read pins are in reservation-factory-contract.json. No tests were run here; cited existing tests are source evidence only, with prior acceptance owned by root.
