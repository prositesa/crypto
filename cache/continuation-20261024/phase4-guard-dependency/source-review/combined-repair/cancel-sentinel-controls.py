# Cache-only additive ordinary test proposal; no execution/source application by reviewer.
# Reuses existing imports/builders of tests/safebox/test_guard_rules.py.

@pytest.mark.parametrize("trigger", [D(0), None], ids=["zero", "empty"])
def test_cancel_sentinel_amend_keeps_the_original_cover_loss_g14_route(
    trigger: D | None,
) -> None:
    position = g.held(stops=(g.stop_order(client_id="cover"),))
    guard_view = with_holding(position)
    # Zero/empty means CANCEL even when flags of a resulting entry are absent/false.
    order = replace(
        g.stop_order(client_id="cover", reduce_only=False, quantity="1"),
        trigger=trigger,
    )
    request = amend("cover", order)
    assert cover.is_cancel_sentinel(order)
    assert rules.classify_effect(request, guard_view) is GateEffect.RISK_INCREASING
    # Independent native fixture arithmetic: removing its only cover increases A to
    # isolated margin10 + liquidation fee.06, still below daily20/drawdown30/total80.
    before = F(1) + (F(FEE) + F(A)) * 99
    after = F(10) + F("0.06")
    assert before < after <= min(F("0.1") * 200, F("0.15") * 200, F("0.4") * 200)
    normal_cancel = g.run(cancel("cover"), guard_view)
    assert normal_cancel.verdict is rules.Verdict.PASS
    assert normal_cancel.code is None
    answer = g.run(request, guard_view)
    assert answer.effect is GateEffect.RISK_INCREASING
    assert answer.verdict is rules.Verdict.PASS
    assert answer.code is None
