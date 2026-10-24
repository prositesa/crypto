

@pytest.mark.parametrize("precise", [False, True])
def test_a_v_never_understates_the_exact_pool_pnl_fall(precise: bool) -> None:
    mark = "1.10000000000000000000000000000000001" if precise else "1.1"
    margin = "0.10000000000000000000000000000000001" if precise else "0.1"
    position = g.held(entry_price="2", stop="1", mark=mark)
    item = replace(
        g.venue(equity="1", mark=mark),
        pools=(accounting.PoolBalance(
            pool_id="BINANCE.USDT", wallet_usd=D(1), margin_balance_usd=D(margin)
        ),),
        holdings=(g.holding(position),),
    )
    # Independent one-position subset oracle: execute the acknowledged whole stop1.
    u = F(D(mark)) - 2
    assert 1 + u == F(D(margin))
    x = 1 - 2 - (F(FEE) + F(A))
    before = min(F(1), 1 + u)
    after = 1 + x
    exact_fall = before - after
    got = rules.venue_at_risk(item, f_v=FEE, a=A, now_ns=g.NOW_NS, q24_usd=False)
    assert F(got) >= exact_fall
