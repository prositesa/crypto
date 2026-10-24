

# Additional import for this fragment: from trader_safebox import wire
@pytest.mark.parametrize("digits", [35, 40])
def test_coin_pool_low_preserves_a_wire_accepted_precise_stop(digits: int) -> None:
    stop = D("1." + "0" * (digits - 2) + "1")
    assert wire.encode(g.envelope(stop=str(stop)))
    inverse = accounting.InverseLong(
        stop=stop, pending=True, whole_cover=True, liquidation_price=None
    )
    low = accounting.coin_pool_low((inverse,))
    assert low is not None and F(low) == F(stop)


@pytest.mark.parametrize("digits", [35, 40])
def test_coin_pool_reserve_does_not_round_its_low_up_past_the_index(digits: int) -> None:
    stop = D("1." + "0" * (digits - 2) + "1")
    index = D("1." + "0" * (digits - 2) + "2")
    assert wire.encode(g.envelope(stop=str(stop)))
    inverse = accounting.InverseLong(
        stop=stop, pending=True, whole_cover=True, liquidation_price=None
    )
    low = accounting.coin_pool_low((inverse,))
    got = accounting.coin_pool_k(collateral_coin=D(1), index_usd=index, low=low, a=A)
    expected = (F(index) - F(stop)) * (1 + F(A))
    assert expected > 0
    assert F(got) >= expected
    assert accounting.coin_pool_k(collateral_coin=D(1), index_usd=index, low=index, a=A) == 0
    assert accounting.coin_pool_low(()) is None


@pytest.mark.parametrize("digits", [35, 40])
def test_short_entry_risk_keeps_the_full_wire_accepted_declared_stop(digits: int) -> None:
    stop = D("1." + "0" * (digits - 2) + "1")
    env = g.envelope(stop=str(stop))
    assert wire.encode(env)
    exact_w = F(stop) - 1 + F(FEE) * (1 + F(stop)) + F(A) * F(stop)
    exact_cap = F(5, 1000) * F(D("0.64"))
    assert exact_w > exact_cap
    guard_view = g.view(g.venue(equity="0.64", mark="1"))
    answer = g.run(g.entry(price="1", size="1", side=Side.SHORT), guard_view, env=env)
    assert answer.verdict is rules.Verdict.REFUSED
    assert answer.code is GuardCode.RISK_PER_TRADE


@pytest.mark.parametrize("digits", [35, 40])
def test_a_precise_short_stop_still_allows_an_order_with_room(digits: int) -> None:
    stop = D("1." + "0" * (digits - 2) + "1")
    env = g.envelope(stop=str(stop))
    assert wire.encode(env)
    guard_view = g.view(g.venue(equity="0.64", mark="1"))
    answer = g.run(g.entry(price="1", size="0.5", side=Side.SHORT), guard_view, env=env)
    assert answer.verdict is rules.Verdict.PASS
