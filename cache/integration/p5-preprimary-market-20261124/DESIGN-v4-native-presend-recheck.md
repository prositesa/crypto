# One committed conserving pre-send recheck at the native ENTRY predecessor

CACHE ONLY — Root ACK/source lease required. No Risk/domain/store source has been changed. This proposal extends the released a540 cumulative repair (financial source8314/CLOSED0 b0207ef7), not the diagnostic-only observer19eb.

## Measured cause, not an aggregate-error inference

Exact19eb official frozen DIAG-P5-RETAINED-19eb-B: corrected16 pure financial cases PASS; original causal consumer RED at native retained-entry governing inputs changed (997e3931), 16PASS/1RED25.99s. Source proven unchanged; container/frozen removed. Archive db340395901ae6ed64cdc17d838cd44bcea3655bcc477b63ee5c03ed452bcb8c. Actual bounded original return DATA: actual-retained-terms-19eb.json SHA3868578e0eb5434b9a5fa13afa652f28622189bf982fdecf461b7f1ef3ed9722; three records, dropped0, serialization/decomposition only after the original failed window.

* known.after == read.snapshot.stamp; actual _due=false; original verdict valid_until1795524964773056876 is after read1795524937502623157 (about27s), so no TTL/deadline change is relevant.
* Actual _moved=true. Limit/policy hash, gate codes, working, kill, guard kill, position, guard terms and instrument all unchanged. Native economic predecessor alone moved; engines_unchanged=true and contexts_equal=true.
* Decision financial cut rev1 names old rsv_cb0fdff701dd0479bde4be81226dd88036c30719 RESERVED. Current cut/risk ledger rev3 retains it early EXPIRED at1795524934773056876 before original valid_until1795524958674356861, plus new rsv_041b9463799963ea0afd6c32b189fb8131188a03 RESERVED. Same original intent, paying scope/key, qty.001, entry82760, stop81518.6, assetUSDT, margin82.76. No bindings/events/conflicts. The real original engine, not the observer, committed this replacement and its new validity.
* native_paper._entry_own_reservation710–745 detects the new id but kept!=before because the old id was retired, hence own=None. Independently _entry_pools_hold748–775 expects old82.76 + added82.76; the actual conserving replacement has unchanged82.76. Merely allowing the id would leave this second real refusal.

## Existing contracts and captured DATA

memory_store.NativeRiskRepository456–477 already declares _capture_root()->_Root. _Root446–453 contains receipts:Mapping[RequestKey,DecisionReceipt]; DecisionReceipt313–329 retains request, content, original before/after, answer, final records and ledger_after. RecheckRequest184–193 and _recheck_key702–704 associate one original intent/prior-final-hash successor. These are already validated committed DATA; do not verify/replay/query them again.

paper_financial_source868–968 contains the approved exact one-recheck classifier/association. Its settings checker2361–2407 receives the existing _new_market_operation before Root captured2485; other legacy flat and current-primary rules stay unchanged. This already permits exactly one conserving early unsent recheck, not natural expiry or arbitrary retirement.

engine._moved966–1017 has exactly two production callers: _retained_entry_root1174 and _redecide1995. Both already have one _Reading returned by _reread2024–2059, which captures Root via _seen before the actual collector read. It returns that same Root in _Reading; no second root lookup is needed. _seen501–519 uses the original native financial coordinate to detect real races and preserves its existing checks. The current object annotations erase the actual _Root type; refine those annotations only, not runtime admission/type/origin checks.

native_paper._entry_economic_predecessor_holds778–802 has two production callers: engine._native_entry_economics_moved936–963 and native_paper.prepare_native_paper_entry845–851. The latter already receives captured base:_Root and retained held==known receipt, checks current source ledger/publication coordinates, then applies original H1 dispatch transition. Store paper.py2286 supplies work._before and actual loan.capture.known inside the original FULL; do not change Store or prepared-entry/publication contracts.

## One shared pure classifier/association, no upward imports

Proposed new src/trader/risk/presend_recheck.py imports only existing trader.risk.memory_store receipt/key variants plus trader_domain reservation types. No Sys/Store/domain-schema import, new state object, token, witness, clock, async operation or I/O. memory_store has no import of this new module, so no new cycle.

Move the existing three pure functions from financial_source unchanged except the optional known DATA association below. Source imports them under their existing private names; existing16 financial tests still exercise the same predicates through the existing source API, not duplicate donor logic.

```python
def _conserving_recheck_items(
    cut_ledger: ReservationLedger, current: ReservationLedger,
) -> tuple[ReservationItem, ReservationItem, ReservationItem] | None: ...

def _same_presend_hold(before: ReservationItem, after: ReservationItem) -> bool: ...

def _one_committed_presend_recheck(
    cut_ledger: ReservationLedger,
    current: ReservationLedger,
    receipts: Mapping[RequestKey, DecisionReceipt],
    *, known: DecisionReceipt | None = None,
) -> bool: ...
```

The third function keeps the existing exact committed association and additionally requires successor==known when known is supplied. This is content association to the original retained successor, not identity/origin authentication. Sys calls without known exactly as now. Both native callers supply the actual original known receipt. Classification runs once per fallback; do not call the item classifier separately and then again through the association helper.

Unchanged eligibility: same book; no old id removed; exactly one changed old item and one new item; all other items unchanged. Old RESERVED becomes early EXPIRED with immutable spec retained; replacement RESERVED; all three unbound/event-free/conflict-free; complete paying identity/scope/qty/entry/stop/asset/margin equal. Unique actual prior receipt for old id, original final hash-derived successor request key, same intent/content, exact replacement approval id, successor.ledger_after==current, actual successor final record time==old revocation time. Optional known must equal that successor. Natural expiry/no successor/foreign or unrelated changes/multihop/dispatch/conflict refuse. No recheck execution, signature verification or approval renewal occurs.

## Native predecessor flow and exact proposed APIs

Pass the already captured receipt mapping down the existing pure call chain:

```python
_moved(original, prior, packet, snapshot,
       receipts: Mapping[RequestKey, DecisionReceipt]) -> bool

_native_entry_economics_moved(original, prior, then, now, ledger,
       receipts: Mapping[RequestKey, DecisionReceipt]) -> bool

_entry_economic_predecessor_holds(decided, current,
       known: DecisionReceipt, risk_ledger: ReservationLedger,
       receipts: Mapping[RequestKey, DecisionReceipt]) -> bool
```

1. _retained_entry_root and _redecide pass read.root.receipts to _moved. Refine only _Reading.root, _seen root return and _stamp root return to existing _Root type so this is statically checked; _seen's current scalar/native financial-coordinate behavior does not change. Every nonnative _moved predicate, ordering, actual _due read and race/admission/deadline stays unchanged. _native_entry_economics_moved passes prior and receipts to the predecessor; derives no new source facts.
2. prepare_native_paper_entry passes existing held and base.receipts to the same predecessor. Existing held/known comparison, current source ledger/coordinates, approval.verify, exact PRIMARY dispatch/event binding, lifecycle transition, FULL/replay/duplicate/currentness checks remain unchanged.
3. Predecessor keeps exact canonical-equal success and strict original own-reservation fast path (derive id from known.answer.approval; no new approval verification). Existing strict path retains _entry_own_reservation, _entry_engines_unchanged and _entry_pools_hold with its actual added-id set.
4. Only if the strict path fails, require a nonmissing own id, now.cut.inputs.reservation_ledger==risk_ledger, and the shared _one_committed_presend_recheck(then.cut.ledger,now.cut.ledger,receipts,known=known). The actual successor approval is therefore exactly this ENTRY's own current RESERVED, unbound, event/conflict-free hold; another receipt or ledger cannot qualify.
5. Require the unchanged _entry_engines_unchanged on both cuts AND unchanged _entry_pools_hold(then,now,frozenset()). Empty added-margin set means exactly unchanged undispatched margin for each same venue/segment/asset pool, plus exact equality of every existing _ENTRY_POOL_AMOUNTS field (wallet/cash/margin/seed/flows/PnL/fees/funding/posted/pending/debt/UPL). A conserving replacement transfers an existing hold; it adds no second margin charge. No pool/helper arithmetic or amount exemption changes.

No generic removal of the economic predecessor, legacy flat guard, retained-entry stamp/due/moved guard or source currentness. No arbitrary historical path, natural expiry, multi-hop, MARGIN/recovery extension or whole-Phase5 claim. Other original settings route supported histories remain only confirmed LEVERAGE/OUTCOME.

## Requested source lease after Root ACK

NEW src/trader/risk/presend_recheck.py; exact current pure helper relocation/imports in src/trader/sys/service/paper_financial_source.py; native predecessor/call in src/trader/risk/native_paper.py; captured mapping plumbing/accurate Root annotations in src/trader/risk/engine.py; narrow real financial/native predecessor controls plus existing original causal consumer in tests/unit/service/test_native_paper_market_refresh.py and tests/unit/risk/test_entry_predecessor.py if needed. No Store/domain/schema/publication/actor/market_delivery/system_journal changes. Root may narrow test placement before ACK.

Before final causal run retire the233-line temporary19eb observer after preserving actual artifact/archive. Keep released a540 intact and Root's ordinary integration independent; no source writes before claim/normal sync and ACK. Static Ruff-stdin/fresh strictMypy +actual shared PG determine affected scope. Root owns integrated source review/full qualifying scope/native; helper only one ACKed changed-input x86 real consumer plus meaningful changed guard boundaries. Reuse existing16 pure and legacy2 proofs unless actual changed-input scope requires them; no broad replay. A meaningful strict-only predecessor mutant is valid only after the genuine original baseline passes this stage; preserve any later real first refusal rather than inventing wider acceptance.

New controls should use actual reserve/revoke/expire and original committed recheck receipt data from a genuine engine, not fabricated authority/Root injection/donor algorithms. Prove old strict catch-up still holds; conserving committed same-own replacement holds at predecessor with unchanged engines/pools; missing/wrong successor, natural expiry, changed intent/scope/amount, multihop/unrelated/dispatch/conflict, changed engine/context/flow/settlement and any pool amount refuse. Existing source16 boundaries and original publisher/kernel/legacy controls are available to tool-selected qualification. Do not add class/MRO/origin checks to compensate for removed self-DATA fences.
