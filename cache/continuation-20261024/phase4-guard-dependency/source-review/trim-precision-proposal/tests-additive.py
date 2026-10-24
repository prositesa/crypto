

@pytest.mark.parametrize("precise", [False, True])
def test_b3_returns_the_actual_allowed_trim_that_its_fit_was_computed_with(precise: bool) -> None:
    step = D("0.10000000000000000000000000000000001") if precise else D("0.1")
    budget = D("0.900259999999999999999999999999999990026") if precise else D("0.90026")
    candidate = accounting.TrimCandidate(
        key="payer", pool_id="p", qty=D(1), step=step, min_qty=step,
        unit_cost_usd=D(1), x_pos_usd=D(0), unrealized_usd=D(0), f_next_usd=D(1),
    )
    got = accounting.b3_trim(
        candidates=(candidate,),
        pools=(accounting.PoolTerms(pool_id="p", unrealized_usd=D(0), k_usd=D(0)),),
        other_held=(), budget=budget, f_v=FEE, a=A,
    )
    assert got.fits and len(got.trims) == 1
    cut = F(got.trims[0].qty)
    # Exact allowed step and actual returned quantity, not the producer's internal fit flag.
    assert cut == F(step)
    remaining_funding = 1 - cut
    actual_fee_and_slip = (F(FEE) + F(A)) * cut
    assert remaining_funding + actual_fee_and_slip <= F(budget)
