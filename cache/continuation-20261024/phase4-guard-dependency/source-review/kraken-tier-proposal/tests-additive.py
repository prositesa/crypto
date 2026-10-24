

@pytest.mark.parametrize(
    ("size", "expected"), [("0.9", None), ("1", GuardCode.LEVERAGE_RACE)]
)
def test_kraken_venue_max_uses_the_applicable_usd_notional_tier(
    size: str, expected: GuardCode | None
) -> None:
    table = accounting.TierTable(
        basis=accounting.TierBasis.USD_NOTIONAL,
        tiers=(
            accounting.Tier(floor=D(0), maintenance_rate=D("0.004"), initial_rate=D("0.02")),
            accounting.Tier(floor=D(100), maintenance_rate=D("0.025"), initial_rate=D("0.05")),
        ),
        sha256=g.TIERS_SHA,
    )
    item = replace(
        g.venue(Venue.KRAKEN, leverage=30),
        instruments=MappingProxyType({
            g.SYMBOL: g.instrument(table=table, kraken_multiplier="1")
        }),
    )
    bound_notional = F(D(size)) * 100 * (1 + F(1, 30))
    im = F(5, 100) if bound_notional >= 100 else F(2, 100)
    venue_max = (1 / im).__floor__()
    assert (30 > venue_max) is (expected is GuardCode.LEVERAGE_RACE)
    answer = g.run(
        g.entry(v=Venue.KRAKEN, size=size),
        g.view(item),
        env=g.envelope(stop="99.99", leverage=30),
    )
    assert answer.code is expected
    assert answer.verdict is (rules.Verdict.PASS if expected is None else rules.Verdict.REFUSED)


def test_kraken_venue_max_refuses_a_missing_applicable_initial_margin() -> None:
    table = accounting.TierTable(
        basis=accounting.TierBasis.USD_NOTIONAL,
        tiers=(
            accounting.Tier(floor=D(0), maintenance_rate=D("0.004"), initial_rate=D("0.02")),
            accounting.Tier(floor=D(100), maintenance_rate=D("0.025"), initial_rate=None),
        ),
        sha256=g.TIERS_SHA,
    )
    item = replace(
        g.venue(Venue.KRAKEN, leverage=30),
        instruments=MappingProxyType({
            g.SYMBOL: g.instrument(table=table, kraken_multiplier="1")
        }),
    )
    answer = g.run(
        g.entry(v=Venue.KRAKEN, size="1"),
        g.view(item),
        env=g.envelope(stop="99.99", leverage=30),
    )
    assert answer.verdict is rules.Verdict.REFUSED
    assert answer.code is GuardCode.VIEW_STALE
