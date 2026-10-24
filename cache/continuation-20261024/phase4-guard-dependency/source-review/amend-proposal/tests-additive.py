

@pytest.mark.parametrize("has_holding", [False, True])
@pytest.mark.parametrize("with_limit_fields", [False, True])
def test_a_conditional_entry_amend_is_increasing(
    has_holding: bool, with_limit_fields: bool
) -> None:
    order = g.stop_order(client_id="pending-entry", reduce_only=False, quantity="1")
    request = amend("pending-entry", order)
    if with_limit_fields:
        request = replace(request, order_type=rules.OrderType.LIMIT, price=D(100), size=D(1))
    guard_view = with_holding(g.held()) if has_holding else g.view()
    assert rules.classify_effect(request, guard_view) is GateEffect.RISK_INCREASING


@pytest.mark.parametrize("with_limit_fields", [False, True])
def test_a_conditional_entry_amend_cannot_use_the_no_envelope_reducing_lane(
    with_limit_fields: bool,
) -> None:
    order = g.stop_order(client_id="pending-entry", reduce_only=False, quantity="1")
    request = amend("pending-entry", order)
    if with_limit_fields:
        request = replace(request, order_type=rules.OrderType.LIMIT, price=D(100), size=D(1))
    answer = g.run(request, with_envelope=False)
    assert answer.verdict is rules.Verdict.REFUSED
    assert answer.code is GuardCode.ENVELOPE_MISMATCH


@pytest.mark.parametrize("has_holding", [False, True])
@pytest.mark.parametrize("with_limit_fields", [False, True])
def test_a_conditional_entry_amend_is_refused_by_form(
    has_holding: bool, with_limit_fields: bool
) -> None:
    order = g.stop_order(client_id="pending-entry", reduce_only=False, quantity="1")
    request = amend("pending-entry", order)
    if with_limit_fields:
        request = replace(request, order_type=rules.OrderType.LIMIT, price=D(100), size=D(1))
    guard_view = with_holding(g.held()) if has_holding else g.view()
    answer = g.run(request, guard_view)
    assert answer.verdict is rules.Verdict.REFUSED
    assert answer.code is GuardCode.FORM


def test_a_noncover_reduce_only_conditional_amend_remains_reducing() -> None:
    order = g.stop_order(client_id="take-profit", kind=cover.StopKind.TAKE_PROFIT)
    request = amend("take-profit", order)
    guard_view = replace(with_holding(g.held()), halt=True)
    assert rules.classify_effect(request, guard_view) is GateEffect.RISK_REDUCING
    assert g.run(request, guard_view, with_envelope=False).verdict is rules.Verdict.PASS
