

# --- CORE_REDUCE (si-design G18, P5 AMENDMENT 5 E11) --------------------------------------------


def test_core_reduce_refuses_locally_above_its_frozen_cap_and_is_retryable() -> None:
    governor, clock = make_governor((VenueId.BINANCE,))
    assert CORE_REDUCE_WEIGHT_PER_MINUTE == 300
    first = governor.admit(
        VenueId.BINANCE, Lane.PROTECT, 100, counts_as_order=False, core_reduce=True
    )
    assert first.core_reduce
    clock.advance_ns(NS_PER_S)
    governor.admit(VenueId.BINANCE, Lane.PROTECT, 150, counts_as_order=False, core_reduce=True)
    sent = governor.admit(
        VenueId.BINANCE, Lane.PROTECT, 50, counts_as_order=False, core_reduce=True
    )
    governor.record_response(sent, headers())
    snapshot = governor.snapshot(VenueId.BINANCE)
    assert snapshot.core_reduce_used == 300
    with pytest.raises(BudgetRefusal) as refused:
        governor.admit(VenueId.BINANCE, Lane.PROTECT, 1, counts_as_order=False, core_reduce=True)
    assert refused.value.reason is RefusalReason.WEIGHT_CAP
    assert refused.value.retry_after_ns == 59 * NS_PER_S
    after = governor.snapshot(VenueId.BINANCE)
    assert after.weight.own_in_window == snapshot.weight.own_in_window
    assert after.open_tickets == snapshot.open_tickets
    # Other protective writes are never held by CORE_REDUCE.
    governor.admit(VenueId.BINANCE, Lane.PROTECT, 1, counts_as_order=True)
    governor.admit(VenueId.BINANCE, Lane.PROTECT, 0, counts_as_order=True)
    # A never-sent admission gives its CORE_REDUCE weight back once.
    governor.refund(first)
    assert governor.snapshot(VenueId.BINANCE).core_reduce_used == 200
    governor.admit(VenueId.BINANCE, Lane.PROTECT, 100, counts_as_order=False, core_reduce=True)
    with pytest.raises(BudgetRefusal):
        governor.admit(VenueId.BINANCE, Lane.PROTECT, 1, counts_as_order=False, core_reduce=True)
    clock.advance_ns(60 * NS_PER_S)
    assert governor.snapshot(VenueId.BINANCE).core_reduce_used == 0
    governor.admit(VenueId.BINANCE, Lane.PROTECT, 300, counts_as_order=False, core_reduce=True)


def test_core_reduce_pools_are_per_venue_and_need_weight_bearing_protect() -> None:
    governor, _ = make_governor((VenueId.BINANCE, VenueId.BYBIT))
    governor.admit(VenueId.BINANCE, Lane.PROTECT, 300, counts_as_order=False, core_reduce=True)
    governor.admit(VenueId.BYBIT, Lane.PROTECT, 300, counts_as_order=False, core_reduce=True)
    for lane, weight, flag in (
        (Lane.EXEC, 1, True),
        (Lane.PROTECT, 0, True),
        (Lane.PROTECT, 1, cast("bool", 1)),
    ):
        with pytest.raises(ValueError, match="CORE_REDUCE|order accounting"):
            governor.admit(VenueId.BYBIT, lane, weight, counts_as_order=False, core_reduce=flag)
    assert governor.snapshot(VenueId.BYBIT).open_tickets == 1
