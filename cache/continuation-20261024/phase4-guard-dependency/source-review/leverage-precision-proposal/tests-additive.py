

@pytest.mark.parametrize("above", [False, True])
def test_g7_uses_the_full_accepted_position_quantity_at_a_tier_boundary(above: bool) -> None:
    quantity = "1.00000000000000000000000000000000001" if above else "1"
    threshold = D("105.000000000000000000000000000000001")
    table = accounting.TierTable(
        basis=accounting.TierBasis.USD_NOTIONAL,
        tiers=(
            accounting.Tier(floor=D(0), maintenance_rate=D("0.004"), initial_rate=None),
            accounting.Tier(floor=threshold, maintenance_rate=D("0.05"), initial_rate=None),
        ),
        sha256=g.TIERS_SHA,
    )
    item = replace(
        g.venue(leverage=20),
        instruments=MappingProxyType({g.SYMBOL: g.instrument(table=table)}),
    )
    # Independent GR1 oracle on exact accepted Decimal inputs, not a rounded tier probe.
    bound_notional = F(D(quantity)) * 100 * (1 + F(1, 20))
    assert (bound_notional >= F(threshold)) is above
    d = F(1, 100)
    mmr = F(5, 100) if above else F(4, 1000)
    m = max(F(5, 1000), mmr)
    limit = ((1 - 4 * d) / (4 * d + m)).__floor__()
    assert (20 > limit) is above
    answer = g.run(
        g.entry(size=quantity),
        g.view(item),
        env=g.envelope(leverage=20),
        guard_steps=top(),
    )
    assert answer.code is (GuardCode.LIQUIDATION_BUFFER if above else None)
    assert answer.verdict is (rules.Verdict.REFUSED if above else rules.Verdict.PASS)
