

@pytest.mark.parametrize("precise", [False, True])
def test_b4_keeps_the_exact_tick_price_it_selected_toward_the_entry(precise: bool) -> None:
    tick = D("0.010000000000000000000000000000000001") if precise else D("0.01")
    lp = D("1.0000000000000000000000000000000001") if precise else D(1)
    position = g.held(entry_price="2", stop="1", mark="2")
    price = cover.b4_stop(position, liquidation_price=lp, buffer_mult=3, tick=tick)
    assert price is not None
    raw = F(2) - (2 - F(lp)) / 4
    exact_tick_price = (raw / F(tick)).__ceil__() * F(tick)
    assert F(price) == exact_tick_price
    assert F(price) >= raw
    assert (F(price) / F(tick)).denominator == 1


@pytest.mark.parametrize("precise", [False, True])
def test_whole_short_cover_uses_its_actual_accepted_trigger_precision(precise: bool) -> None:
    trigger = "1.1000000000000000000000000000000001" if precise else "1.1"
    position = g.held(
        side=Side.SHORT, entry_price="1", stop="1.2", mark="1",
        stops=(g.stop_order(closes=Side.SHORT, trigger=trigger),),
    )
    assert cover.has_whole_cover(position, D(trigger))
    assert F(cover.s_star(position)) == F(D(trigger))
    price = cover.whole_cover_price(position, position.stops)
    assert price is not None and F(price) == F(D(trigger))
