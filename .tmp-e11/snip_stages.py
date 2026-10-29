
T_DISPATCH = "tests/unit/execution/test_dispatch.py"
T_RUNTIME = "tests/unit/execution/test_dispatch_runtime.py"
T_NATIVE = "tests/unit/execution/test_native_oms_outcome.py"
T_OMS = "tests/unit/execution/test_oms.py"
T_FILLS = "tests/unit/execution/test_oms_fills.py"
T_PROPS = "tests/unit/execution/test_oms_properties.py"
T_OWNER = "tests/unit/execution/test_ownership_supplier.py"
T_INTAKE = "tests/unit/execution/test_intake.py"
T_GOV = "tests/unit/execution/test_rate_governor.py"
T_RATES = "tests/unit/service/test_trade_rates.py"
T_OUTBOX = "tests/unit/bus/test_outbox.py"

# Stage 1 is the targeted test (a speed-up); the later stages are the whole relevant files.
STAGES = {
    "M01": [
        [T_RUNTIME + "::test_handoff_at_or_after_the_send_cutoff_is_not_sent_without_tx2"],
        [T_RUNTIME, T_DISPATCH],
    ],
    "M02": [
        [T_RUNTIME + "::test_claim_that_ends_at_the_cutoff_offers_no_byte"],
        [T_RUNTIME, T_DISPATCH],
    ],
    "M03": [
        [
            T_RUNTIME
            + "::test_handoff_before_the_cutoff_writes_with_a_deadline_inside_the_signing_window"
        ],
        [T_RUNTIME, T_DISPATCH],
    ],
    "M04": [[T_RUNTIME, T_DISPATCH]],
    "M05": [[T_RUNTIME, T_DISPATCH]],
    "M06": [
        [T_NATIVE + "::test_terminal_outcome_closes_the_sent_dispatch_and_unknown_keeps_it_open"],
        [T_NATIVE, T_OMS],
    ],
    "M07": [
        [T_NATIVE + "::test_never_sent_fact_cannot_reject_an_order_already_handed_to_the_gate"],
        [T_NATIVE, T_OMS],
    ],
    "M08": [
        [T_NATIVE + "::test_final_fill_closes_the_dispatch_with_the_exchange_order_id"],
        [T_NATIVE, T_FILLS],
    ],
    "M09": [[T_OMS, T_FILLS], [T_NATIVE], [T_PROPS]],
    "M10": [[T_GOV, T_RATES]],
    "M11": [[T_GOV, T_RATES]],
    "M12": [[T_GOV, T_RATES]],
    "M13": [[T_INTAKE], [T_OWNER]],
    "M14": [[T_INTAKE], [T_OWNER]],
    "M15": [
        [T_OWNER + "::test_foreign_position_on_another_symbol_never_blocks_this_intent"],
        [T_OWNER],
    ],
    "M16": [
        [T_OWNER + "::test_never_sent_outcome_frees_the_symbol_and_the_reserved_money"],
        [T_OWNER],
    ],
    "M17": [[T_DISPATCH], [T_RUNTIME]],
    "M18": [
        [T_DISPATCH + "::test_old_boot_and_expired_horizon_refuse_committed_sent_data"],
        [T_DISPATCH, T_RUNTIME],
    ],
    "M19": [[T_RATES]],
    "M20": [[T_OUTBOX]],
}
for _item in MUTANTS:
    _item["stages"] = STAGES[_item["id"]]
