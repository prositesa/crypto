# E2 OWN6 integrated independent source review

Reviewer: Codex /root/e2_integrated_review. Source review only, native=0, product imports=0, mutation campaign=0, source/Git/docs edits=0. This report does not close E2 or Phase 5.

Disposition: CHANGES_REQUIRED on frozen OWN6 source-ready c5dfe9156938e3905cf75727e79d92a647d6f4a95ea98cf267197b028ba7e2e5. All six actual task-tree SHA256 pins matched the frozen receipt during review. Source-proof.json records independent namespace/context/doc qualification.

## F1 [P1] Count each native protective algo once before summing quantity

Source: src/trader_domain/exec_machine.py:2179-2203, with input handling at2137-2164.

`_protection_snapshots` accepts an exact tuple and revalidates each native VenueAlgo, but does not reject duplicate algo_id/client_id. `_position_cover` sums every qualifying row. A position of2 with ledger2 and one working opposite STOP_MARKET quantity1, reduce_only=True, close_position=False, repeated as the same native algo twice, therefore returns PROTECTED with cover2 although real cover is1. All input rows are valid native DTOs; there is no uniqueness validator in VenueAlgo or VenueResult tuple processing. This can mark an uncovered trade OPEN_PROTECTED or complete an intent.

Authority: EXECUTION9.3 Stores explicitly requires dedupe by(kind,id); side/cover requires real summed quantity at least the position. P5Plan E2 tables and protective exchange orders remain binding.

Required: deduplicate consistent native identities before coverage, fail closed on contradictory duplicate facts, and add a native duplicate-stop regression distinguishing one stop repeated from two distinct stops. Preserve zero/unknown observations.

## F2 [P1] Bind the protection join to the trade direction

Source: src/trader_domain/exec_machine.py:2247-2254 and2622-2657.

`protection_read` checks position signed_quantity against the supplied signed ledger_quantity, then derives the covering stop side solely from the position sign. `_trade_reconcile` never checks that sign against TradeRecord.entry_side. A long trade(entry_side=BUY) can therefore accept a SHORT position, matching negative ledger and BUY stop valid for that short, and become OPEN_PROTECTED. The join is internally consistent for a different direction, not the trade being reconciled.

Authority: EXECUTION9.3 Size and side requires side equals the trade direction. P5Plan5.5 adopts the native trade graph; a verified different position cannot discharge this trade's alarm.

Required: reject or classify UNKNOWN the opposite signed position before accepting a protective join. Apply the same identity/direction principle to protection planning. Test both long-to-short and short-to-long native facts without inventing an expected side from the observed position.

## F3 [P1] A risk-reducing verdict must not authorize an opening AlgoRequest

Source: src/trader_domain/exec_machine.py:1927-1931 and1999-2037.

A non-SYSTEM approved record with risk-reducing RiskVerdict is correctly allowed to have approval=None. During dispatch, however, the approved_quantity bound applies only to OrderRequest; the approval-kind check applies only when an ApprovedOrderIntent exists. Thus a matching native AlgoRequest with quantity>0, reduce_only=False and close_position=False passes a fresh matching risk-reducing verdict and receives DISPATCH_RECORDED. AlgoRequest's native validator permits that request shape and does not bind the risk effect. The `_safety_request` helper is currently used only for SYSTEM. This creates a dispatch authorization without a risk-increasing approval.

Authority: M25/M58; P5-04 and E2 immutable approved plan; ApprovedProtectionIntent documents management of the whole held position. A risk-reducing decision cannot be repurposed into a new conditional entry.

Required: bind request kind/effect and sealed approval type for every origin, including AlgoRequest and ApprovedProtectionIntent, and ensure a risk-reducing verdict can authorize only a safety request. Add a literal native AlgoRequest counterexample and positive reduction/protection controls; do not rely on a future gate to repair this L0 authorization.

## F4 [P2] Resting orders must not require the current opposite quote to be executable

Source: src/trader_domain/exec_plan.py:423-461, especially452 and459.

`_dispatch_price` rejects BUY when best_opposite>planned price and SELL when best_opposite<planned price for every time in force. That is appropriate for a capped executable IOC/FOK entry, but rejects ordinary resting orders. Example: approved BUY GTX at82760 with ask82760.1 is valid non-crossing post-only pricing but returns EXCESSIVE_SLIPPAGE. Equality used by the current GTX test allows a crossing quote which the venue will reject. GTC-to-GTD resting entries suffer the same restriction.

Authority: binding Linux amendment adds post-only GTX; P5Plan C13 retains GTX with guard TTL and explicitly forbids coercion; C12/C13/E2 distinguish executable and resting styles. No risk quantity or price ceiling needs to change.

Required: make the opposite-quote executability requirement specific to capped MARKET/IOC/FOK, preserve approved price bounds, and separately implement or defer truthful native post-only crossing refusal. Add BUY below ask and SELL above bid GTX/native GTD controls, plus existing executable-cap refusal controls.

## F5 [P1] Invalidate an old verified timestamp when protection becomes uncertain

Source: src/trader_domain/exec_machine.py:2652-2653,2671-2684,2693-2737 and2744-2747.

After a real protection join, TradeRecord has protection_verified_mono_ns set. A later UNKNOWN read or UNCERTAIN command changes state to UNKNOWN but keeps that old timestamp; MOVE/adjust also retains it. `_trade_timer` emits deadline emergency only when that field is None. Consequently uncertainty after previous successful protection can suppress the alarm indefinitely, even after the unchanged deadline. The existing unknown unit test starts from unprotected with None and misses the sequence.

The currently authored property itself supplies a bounded deterministic oracle: actions=['verify','unknown','timer'] in test_op1_trade_alarm_can_only_be_discharged_by_verified_cover_or_emergency sets the old timestamp, retains it through UNKNOWN, then fails its required EMERGENCY_CLOSE assertion at line427. This source-derived witness has not been run by this reviewer.

Authority: GL2.11/EX-TT-09; P5Plan5.5 only a verified current join or emergency reduction discharges the alarm. The fixed protection deadline must not be silently renewed or disabled.

Required: invalidate or explicitly version-bind verification on uncertainty/changes requiring a new join; preserve the deadline and require a fresh successful join to discharge the alarm. Test a genuinely verified initial state followed by503, UNCERTAIN and protection adjustment, then deadline timer. ROOT can run the exact three-action example before a costly10k property run.

## Bounded closures and retained evidence

The runtime/notification documentation correction is CLOSED for its bounded source scope. Actual docs/EXECUTION.md matches a52871177500ec5dc4f6210fba415c9516caa16bc31eb3c0f277a6cd5e917d2b. All inline-code tokens and their sequence, old NTFS/FlushFileBuffers rows, and original dated amendment body remain exact. The new current text accurately separates accepted PR18 Linux vault integration from router deployment, and mandatory e-mail from sender/delivery implementation(FN12 remains OPEN). It adds no runtime or financial policy.

Independent semantic namespace qualification: all133 old top-level bindings retain their import source/member/alias or statement identity and multiplicity; all87 old top-level function/class ASTs and the module docstring are unchanged. No old name is shadowed by the append. The complete old property prefix remains12137 exact bytes SHA dcc696c85c411d47b5b745f7683c86584cbbf3f7915ee9a89022fafd09929a03. Current external domain/test dependency SHA pins are captured in source-proof.json. This is a local global-binding/context proof, not a substitute for same-source integration checks after dependency changes.

Retain previously closed normal20d4/ALGO f02/Journal8da+7500/metadata358b/configd725+fb49 review evidence and qualified native receipts. No old normal/ALGO/Journal/P4/E0/E1/UserEvent133/OP4 thorough checks were replayed. New literal normal4 e088/sourcea572/table8e remains a bounded retained receipt, not a new128-native run.

## Remaining ROOT work

Apply and qualify findings, re-freeze exact changed source/tests, run affected focused regressions and the four required10k properties plus full P-file dev timing<1.5s. Rebind every mutation candidate to final source/native oracle before the adopted8-fault campaign. Complete independent final-delta review, authoritative P5-E2 gate and verified merge/deployment/handoff obligations. No acceptance is inferred from source review, static GREEN, ready status, empty CI, mergeability or old native passes.

Review-start sync completed successfully: win-naji main433c0da7; integrated/pushed nothing; WIP2/backup4; state up0/down0/conflicts0; router reachable with drift5; refused7698 deletions retained. No lock was broken, no router write or network/credential/paid-call work was performed by this review.
