"""Discarded test design, recovered from its authoring tool call.

This is an excerpt, not a byte-identical full historical test-file snapshot.
These controls incorrectly demanded time-age enforcement from pure book helpers,
although BookTerms has no instrument mapping age policy. The final tracked tests
instead exercise actual evaluate/evaluate_gates and independently resealed verify
using GatePolicy.instrument_max_age_ns. This excerpt is evidence, not a test to run.
"""


@pytest.mark.parametrize("kind", ["working", "reservation"])
@pytest.mark.parametrize("offset_ms", [-86_400_000, 86_400_000])
def test_consumed_working_and_reservation_mapping_must_be_current(kind: str, offset_ms: int) -> None:
    inputs = _inputs(positions=True)
    wrapped, plain = inputs.coin_mappings
    account = inputs.accounts[0].model_copy(update={"positions": ()})
    if kind == "working":
        mappings = (wrapped.model_copy(update={"as_of_ms": wrapped.as_of_ms + offset_ms}), plain)
        reservations = ()
    else:
        mappings = (wrapped, plain.model_copy(update={"as_of_ms": plain.as_of_ms + offset_ms}))
        account = account.model_copy(update={"working_entries": ()})
        reservations = inputs.reservations
    inputs = inputs.model_copy(update={
        "accounts": (account,), "reservations": reservations, "coin_mappings": mappings,
    })
    raw_terms = replace(TERMS, stress_moves={
        **TERMS.stress_moves, **{("1000SHIB", side): D(".3") for side in (LONG, SHORT)}
    }, clusters=(("1000SHIB", "SHIB"),))
    with pytest.raises(BookError):
        book_exposures(inputs, raw_terms)


@pytest.mark.parametrize("offset_ms", [-86_400_000, 86_400_000])
def test_fresh_mark_cannot_revalue_a_coin_wallet_through_stale_or_future_mapping(offset_ms: int) -> None:
    inputs = _inputs()
    mapping = inputs.coin_mappings[0]
    account = make_account(pools=(make_pool(asset="SHIB", wallet_balance=D(1000)),))
    # This is the only possible SHIB price source, and the mark is fresh.
    inputs = inputs.model_copy(update={
        "instruments": inputs.instruments[:1], "markets": inputs.markets[:1],
        "fees": inputs.fees[:1], "accounts": (account,),
        "coin_mappings": (mapping.model_copy(update={"as_of_ms": mapping.as_of_ms + offset_ms}),),
    })
    with pytest.raises(BookError):
        equity_for_sizing(inputs, RiskScope.aggregate(), TERMS)
