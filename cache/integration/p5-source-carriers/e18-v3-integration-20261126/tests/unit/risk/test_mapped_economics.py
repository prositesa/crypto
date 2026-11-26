"""Confirmed coin identity changes grouping and index units, never native order dollars."""

from dataclasses import replace
from decimal import ROUND_UP, Decimal, Inexact, localcontext
from fractions import Fraction

import pytest

from tests.unit.risk.book_support import book_inputs, coin_spec, held, priced
from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from tests.unit.risk.input_support import (
    NOW_UTC_NS,
    make_account,
    make_coin_m_spec,
    make_okx_spec,
    make_pool,
    make_reservation,
    make_working_entry,
)
from trader_domain.canonical_json import canonical_sha256
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.risk_book import (
    BookError,
    BookTerms,
    ExposureKind,
    RiskScope,
    book_exposures,
    book_metrics,
    candidate_unit,
    coin_prices,
    equity_for_sizing,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import evaluate, evaluate_gates
from trader_domain.risk_inputs import (
    CoinMappingFacts,
    CoinMatch,
    HeldPosition,
    InstrumentRiskSpec,
    RiskInputs,
)
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_verify import verify_approval

D = Decimal
LONG = PositionDirection.LONG
SHORT = PositionDirection.SHORT
TERMS = BookTerms(
    max_account_age_ns=10_000_000_000,
    max_price_age_ns=10_000_000_000,
    stress_moves={("SHIB", side): D(".3") for side in (LONG, SHORT)},
    clusters=(("SHIB",),),
)


def _mapping(spec: InstrumentRiskSpec, multiplier: int) -> CoinMappingFacts:
    return CoinMappingFacts(
        venue=spec.venue,
        symbol=spec.symbol,
        match=CoinMatch.MATCHED,
        coin="SHIB",
        multiplier=D(multiplier),
        reference_symbol="1000SHIBUSDT",
        as_of_ms=NOW_UTC_NS // 1_000_000,
    )


def _specs() -> tuple[InstrumentRiskSpec, InstrumentRiskSpec]:
    return (
        coin_spec("1000SHIB"),
        coin_spec(
            "SHIB",
            symbol="SHIBUSDT_270101",
            family=ContractFamily.QUARTERLY_DELIVERY,
            delivery_ms=NOW_UTC_NS // 1_000_000 + 90 * 86_400_000,
        ),
    )


def _inputs(*, positions: bool = False) -> RiskInputs:
    wrapped, plain = _specs()
    account = make_account(
        positions=(
            held(wrapped, quantity=D(3), entry_price=D(100), stop_price=D(99)),
            held(plain, quantity=D(2000), entry_price=D(".1"), stop_price=D(".099")),
        )
        if positions
        else (),
        working_entries=(
            make_working_entry(
                symbol=wrapped.symbol, quantity=D(1), price=D(100), stop_price=D(99)
            ),
        )
        if positions
        else (),
    )
    inputs = book_inputs(
        (wrapped, plain),
        accounts=(account,),
        prices={wrapped.key: D(100), plain.key: D(".1")},
        reservations=(
            make_reservation(
                symbol=plain.symbol,
                quantity=D(1000),
                entry_price=D(".1"),
                stop_price=D(".099"),
                margin=D(50),
                trade_ref=None,
            ),
        )
        if positions
        else (),
    )
    return inputs.model_copy(
        update={"coin_mappings": (_mapping(wrapped, 1000), _mapping(plain, 1))}
    )


def test_mapped_rows_share_one_underlying_and_keep_native_dollar_economics() -> None:
    inputs = _inputs(positions=True)
    rows = book_exposures(inputs, TERMS)
    assert len(rows) == 4
    assert {row.underlying for row in rows} == {"SHIB"}
    assert {row.kind for row in rows} == {
        ExposureKind.POSITION,
        ExposureKind.WORKING_ENTRY,
        ExposureKind.RESERVATION,
    }
    # 3*100 + 2000*.1 + 1*100 + 1000*.1 = $700, all one SHIB risk.
    oracle = Fraction(3) * 100 + Fraction(2000) / 10 + 100 + Fraction(1000) / 10
    metrics = book_metrics(scope=RiskScope.aggregate(), equity=D(10_000), exposures=rows)
    assert metrics.gross == D(oracle.numerator)
    assert metrics.underlyings["SHIB"].gross == D(700)
    assert metrics.cvar_exposures == {"SHIB": D(700)}
    assert metrics.open_risk == D(7)
    assert metrics.stress == D(210)


def test_wrapped_base_and_linear_contract_candidates_have_equal_dollars() -> None:
    inputs = _inputs()
    wrapped = inputs.instruments[0]
    valued = make_okx_spec(symbol="SHIB-USDT-SWAP", base_asset="SHIB", contract_value=D(1000))
    inputs = inputs.model_copy(
        update={
            "instruments": (*inputs.instruments, valued),
            "coin_mappings": (*inputs.coin_mappings, _mapping(valued, 1)),
            "fees": (
                *inputs.fees,
                inputs.fees[0].model_copy(update={"venue": valued.venue, "symbol": valued.symbol}),
            ),
        }
    )
    first, second = (
        candidate_unit(
            inputs,
            spec,
            TERMS,
            side=LONG,
            entry_price=price,
            unit_loss=D(1),
            margin_type=MarginType.ISOLATED,
            leverage=2,
        )
        for spec, price in ((wrapped, D(100)), (valued, D(".1")))
    )
    assert first.underlying == second.underlying == "SHIB"
    # Both one wrapped unit and one contract of 1000 plain coins are $100.
    assert first.notional == second.notional == D(100)
    assert first.delta == second.delta == D(100)
    assert first.risk == second.risk == D(1)
    assert first.stress == second.stress == D(30)


def test_coin_index_is_normalized_before_freshness_and_tie_selection() -> None:
    inputs = _inputs()
    assert set(coin_prices(inputs)) == {"SHIB"}
    assert coin_prices(inputs)["SHIB"].index_price == D(".1")
    # The wrapped index is numerically bigger, but its per-coin index is lower.
    first, second = inputs.markets
    assert first.mark is not None
    assert second.mark is not None
    first = first.model_copy(update={"mark": first.mark.model_copy(update={"index_price": D(90)})})
    inputs = inputs.model_copy(update={"markets": (first, second)})
    assert coin_prices(inputs)["SHIB"].index_price == D(".09")
    later = second.model_copy(
        update={"mark": second.mark.model_copy(update={"as_of_utc_ns": NOW_UTC_NS + 1})}
    )
    assert coin_prices(inputs.model_copy(update={"markets": (first, later)}))[
        "SHIB"
    ].index_price == D(".1")


def test_canonical_wallet_uses_per_coin_index_under_hostile_decimal_context() -> None:
    inputs = _inputs()
    account = make_account(
        pools=(
            make_pool(wallet_balance=D(9000)),
            make_pool(
                asset="SHIB",
                wallet_balance=D(1000),
                margin_balance=D(1000),
                available_balance=D(1000),
            ),
        )
    )
    inputs = inputs.model_copy(update={"accounts": (account,)})
    with localcontext() as context:
        context.prec = 3
        context.rounding = ROUND_UP
        context.traps[Inexact] = True
        assert equity_for_sizing(inputs, RiskScope.aggregate(), TERMS) == D(9100)
        (collateral,) = book_exposures(inputs, TERMS)
        assert collateral.kind is ExposureKind.COLLATERAL
        assert collateral.underlying == "SHIB"
        assert collateral.notional == collateral.delta == D(100)
        assert collateral.risk == collateral.stress == D(30)


def _wrapped_case(*, held_plain: bool = False, extra_plain: bool = False) -> FamilyCase:
    # Schemas/guard facts are reusable round-dollar fixtures. Their canonical coin
    # stays SHIB while the actual adapter's native base field is 1000SHIB.
    logical = family_spec("SHIB", ContractFamily.CRYPTO_PERPETUAL).model_copy(
        update={"symbol": "1000SHIBUSDT"}
    )
    other = family_spec("SHIB", ContractFamily.QUARTERLY_DELIVERY)
    positions: tuple[HeldPosition, ...] = (
        (
            held(
                other,
                quantity=D(24),
                entry_price=D(100),
                stop_price=D(99),
                isolated_wallet=D(2400),
                leverage=1,
            ),
        )
        if held_plain
        else ()
    )
    intent, inputs, limits, state, derived, policy = family_case(
        logical,
        price=D(100),
        notional=D(200 if held_plain else 100),
        extra_specs=(other,) if held_plain or extra_plain else (),
        positions=positions,
    )
    native = inputs.instruments[0].model_copy(update={"base_asset": "1000SHIB"})
    inputs = inputs.model_copy(
        update={
            "instruments": (native, *inputs.instruments[1:]),
            "coin_mappings": (
                _mapping(native, 1000),
                *((_mapping(other, 1),) if held_plain or extra_plain else ()),
            ),
        }
    )
    intent = intent.model_copy(update={"reference_symbol": "1000SHIBUSDT"})
    if held_plain or extra_plain:
        market = inputs.markets[1]
        assert market.mark is not None
        market = market.model_copy(
            update={
                "mark": market.mark.model_copy(
                    update={"mark_price": D(".1"), "index_price": D(".1")}
                ),
                "last_price": D(".1"),
            }
        )
        account = inputs.accounts[0]
        if held_plain:
            position = positions[0].model_copy(
                update={
                    "quantity": D(24000),
                    "entry_price": D(".1"),
                    "stop_price": D(".099"),
                }
            )
            account = account.model_copy(update={"positions": (position,)})
        inputs = inputs.model_copy(
            update={"markets": (inputs.markets[0], market), "accounts": (account,)}
        )
    return intent, inputs, limits, state, derived, policy


@pytest.mark.parametrize("held_plain", [False, True])
def test_public_wrapped_evaluation_and_independent_verifier_share_coin_cap(
    *, held_plain: bool
) -> None:
    case = _wrapped_case(held_plain=held_plain)
    answer = evaluate(*case)
    assert answer.approval is not None, answer.verdict.reason_codes
    assert answer.approval.quantity == D(1)
    assert answer.verdict.approved_notional_usd == D(100)
    assert verify_approval(*case, answer)
    if held_plain:
        assert answer.verdict.binding_constraint is RiskCode.LIMIT_UNDERLYING
        assert Fraction(24000) / 10 + Fraction(answer.approval.quantity) * 100 == 2500


@pytest.mark.parametrize("bad", ["missing", "unmatched", "conflict", "invalid-multiplier"])
def test_mapped_candidate_never_falls_back_to_raw_base(bad: str) -> None:
    inputs = _inputs()
    mapping, other = inputs.coin_mappings
    changed = {
        "missing": None,
        "unmatched": mapping.model_copy(update={"match": CoinMatch.UNMAPPED}),
        "conflict": mapping.model_copy(update={"match": CoinMatch.CONFLICT}),
        "invalid-multiplier": mapping.model_copy(update={"multiplier": D(2)}),
    }[bad]
    inputs = inputs.model_copy(
        update={"coin_mappings": (other,) if changed is None else (changed, other)}
    )
    # Include raw-name statistics too: a raw fallback would incorrectly pass.
    raw_terms = replace(
        TERMS,
        stress_moves={
            **TERMS.stress_moves,
            **{("1000SHIB", side): D(".3") for side in (LONG, SHORT)},
        },
        clusters=(("1000SHIB", "SHIB"),),
    )
    with pytest.raises(BookError):
        candidate_unit(
            inputs,
            inputs.instruments[0],
            raw_terms,
            side=LONG,
            entry_price=D(100),
            unit_loss=D(1),
            margin_type=MarginType.ISOLATED,
            leverage=2,
        )


@pytest.mark.parametrize("kind", ["working", "reservation"])
@pytest.mark.parametrize("offset_ms", [-86_400_000, 86_400_000])
def test_consumed_working_and_reservation_mapping_must_be_current(
    kind: str, offset_ms: int
) -> None:
    intent, inputs, limits, state, derived, policy = _wrapped_case(extra_plain=True)
    account = inputs.accounts[0]
    plain_spec = inputs.instruments[1]
    if kind == "working":
        account = account.model_copy(
            update={
                "working_entries": (
                    make_working_entry(
                        symbol=plain_spec.symbol,
                        quantity=D(1000),
                        price=D(".1"),
                        stop_price=D(".099"),
                    ),
                )
            }
        )
        inputs = inputs.model_copy(update={"accounts": (account,)})
    else:
        inputs = inputs.model_copy(
            update={
                "reservations": (
                    make_reservation(
                        symbol=plain_spec.symbol,
                        quantity=D(1000),
                        entry_price=D(".1"),
                        stop_price=D(".099"),
                        margin=D(100),
                        trade_ref=None,
                    ),
                )
            }
        )
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.approval is not None, answer.verdict.reason_codes
    assert verify_approval(intent, inputs, limits, state, derived, policy, answer)
    wrapped, plain = inputs.coin_mappings
    changed = inputs.model_copy(
        update={
            "coin_mappings": (
                wrapped,
                plain.model_copy(update={"as_of_ms": plain.as_of_ms + offset_ms}),
            )
        }
    )
    rejected = evaluate(intent, changed, limits, state, derived, policy)
    assert rejected.approval is None
    assert RiskCode.INSTRUMENT_UNMAPPED in rejected.verdict.reason_codes
    assert not verify_approval(
        intent, changed, limits, state, derived, policy, _reseal_inputs(answer, changed)
    )


@pytest.mark.parametrize("offset_ms", [-86_400_000, 86_400_000])
def test_fresh_mark_cannot_revalue_a_coin_wallet_through_stale_or_future_mapping(
    offset_ms: int,
) -> None:
    primary = family_spec("SHIB", ContractFamily.CRYPTO_PERPETUAL)
    collateral = family_spec("ETH", ContractFamily.CRYPTO_PERPETUAL).model_copy(
        update={"symbol": "1000ETHUSDT"}
    )
    intent, inputs, limits, state, derived, policy = family_case(
        primary,
        price=D(100),
        extra_specs=(collateral,),
        prices={"ETH": D(100)},
    )
    collateral = collateral.model_copy(update={"base_asset": "1000ETH"})
    mapping = CoinMappingFacts(
        venue=collateral.venue,
        symbol=collateral.symbol,
        match=CoinMatch.MATCHED,
        coin="ETH",
        multiplier=D(1000),
        reference_symbol="1000ETHUSDT",
        as_of_ms=NOW_UTC_NS // 1_000_000,
    )
    account = inputs.accounts[0].model_copy(
        update={
            "pools": (
                make_pool(
                    wallet_balance=D(9900), margin_balance=D(9900), available_balance=D(9900)
                ),
                make_pool(
                    asset="ETH",
                    wallet_balance=D(1000),
                    margin_balance=D(1000),
                    available_balance=D(1000),
                ),
            )
        }
    )
    # $9,900 USDT + 1,000 ETH at its .1 per-coin index = $10,000.
    inputs = inputs.model_copy(
        update={
            "instruments": (primary, collateral),
            "accounts": (account,),
            "coin_mappings": (inputs.coin_mappings[0], mapping),
        }
    )
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.approval is not None, answer.verdict.reason_codes
    assert verify_approval(intent, inputs, limits, state, derived, policy, answer)
    changed = inputs.model_copy(
        update={
            "coin_mappings": (
                inputs.coin_mappings[0],
                mapping.model_copy(update={"as_of_ms": mapping.as_of_ms + offset_ms}),
            )
        }
    )
    rejected = evaluate(intent, changed, limits, state, derived, policy)
    assert rejected.approval is None
    assert not verify_approval(
        intent, changed, limits, state, derived, policy, _reseal_inputs(answer, changed)
    )


def _reseal_inputs(answer: GateAnswer, inputs: RiskInputs) -> GateAnswer:
    assert answer.approval is not None
    digest = canonical_sha256(inputs.model_dump())
    verdict = answer.verdict.model_copy(update={"inputs_hash": digest})
    approval = answer.approval.model_copy(
        update={
            "inputs_hash": digest,
            "verdict_hash": verdict.verdict_hash,
        }
    ).sealed()
    return GateAnswer(verdict=verdict, approval=approval)


def test_raw_wrapped_asset_wallet_is_not_guessed_to_be_canonical_coin() -> None:
    inputs = _inputs()
    account = make_account(pools=(make_pool(asset="1000SHIB", wallet_balance=D(1000)),))
    inputs = inputs.model_copy(update={"accounts": (account,)})
    with pytest.raises(BookError):
        equity_for_sizing(inputs, RiskScope.aggregate(), TERMS)


@pytest.mark.parametrize(
    "bad", ["missing", "unmatched", "conflict", "invalid-multiplier", "future"]
)
def test_unused_unmapped_market_does_not_block_a_valid_wrapped_entry(bad: str) -> None:
    case = _wrapped_case()
    intent, inputs, limits, state, derived, policy = case
    unused = coin_spec("UNUSED")
    source_mapping = _mapping(unused, 1)
    mapping: CoinMappingFacts | None = {
        "missing": None,
        "unmatched": source_mapping.model_copy(update={"match": CoinMatch.UNMAPPED}),
        "conflict": source_mapping.model_copy(update={"match": CoinMatch.CONFLICT}),
        "invalid-multiplier": source_mapping.model_copy(update={"multiplier": D(2)}),
        "future": source_mapping.model_copy(
            update={"as_of_ms": source_mapping.as_of_ms + 86_400_000}
        ),
    }[bad]
    inputs = inputs.model_copy(
        update={
            "instruments": (*inputs.instruments, unused),
            "markets": (*inputs.markets, priced(unused, D(999999))),
            "coin_mappings": inputs.coin_mappings
            if mapping is None
            else (*inputs.coin_mappings, mapping),
        }
    )
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.approval is not None, answer.verdict.reason_codes
    assert answer.approval.quantity == D(1)
    assert verify_approval(intent, inputs, limits, state, derived, policy, answer)
    assert coin_prices(inputs)["SHIB"].index_price == D(".1")


def test_legacy_empty_mapping_book_caller_retains_explicit_raw_asset_units() -> None:
    inputs = _inputs().model_copy(update={"coin_mappings": ()})
    raw_terms = replace(
        TERMS,
        stress_moves={
            **TERMS.stress_moves,
            **{("1000SHIB", side): D(".3") for side in (LONG, SHORT)},
        },
        clusters=(("1000SHIB", "SHIB"),),
    )
    row = candidate_unit(
        inputs,
        inputs.instruments[0],
        raw_terms,
        side=LONG,
        entry_price=D(100),
        unit_loss=D(1),
        margin_type=MarginType.ISOLATED,
        leverage=2,
    )
    assert row.underlying == "1000SHIB"
    assert row.notional == D(100)
    assert coin_prices(inputs)["1000SHIB"].index_price == D(100)


@pytest.mark.parametrize("multiplier", [1, 1000])
def test_inverse_contract_rejects_unsupported_wrapped_settlement_unit(multiplier: int) -> None:
    inputs = _inputs()
    inverse = make_coin_m_spec(
        symbol="SHIBUSD_PERP" if multiplier == 1 else "1000SHIBUSD_PERP",
        base_asset="SHIB" if multiplier == 1 else "1000SHIB",
        margin_asset="SHIB",
    )
    inputs = inputs.model_copy(
        update={
            "instruments": (*inputs.instruments, inverse),
            "coin_mappings": (*inputs.coin_mappings, _mapping(inverse, multiplier)),
            "fees": (
                *inputs.fees,
                inputs.fees[0].model_copy(
                    update={
                        "venue": inverse.venue,
                        "symbol": inverse.symbol,
                    }
                ),
            ),
        }
    )
    raw_terms = replace(
        TERMS,
        stress_moves={
            **TERMS.stress_moves,
            **{("1000SHIB", side): D(".3") for side in (LONG, SHORT)},
        },
        clusters=(("1000SHIB", "SHIB"),),
    )

    def candidate() -> object:
        return candidate_unit(
            inputs,
            inverse,
            raw_terms,
            side=LONG,
            entry_price=D(".1") if multiplier == 1 else D(100),
            unit_loss=D(1),
            margin_type=MarginType.ISOLATED,
            leverage=2,
        )

    if multiplier == 1000:
        with pytest.raises(BookError):
            candidate()
    else:
        row = candidate_unit(
            inputs,
            inverse,
            raw_terms,
            side=LONG,
            entry_price=D(".1"),
            unit_loss=D(1),
            margin_type=MarginType.ISOLATED,
            leverage=2,
        )
        assert row.underlying == "SHIB"
        assert row.notional == row.delta == D(100)


def test_resealed_step_above_shared_coin_cap_is_independently_rejected() -> None:
    case = _wrapped_case(held_plain=True)
    answer = evaluate(*case)
    assert answer.approval is not None, answer.verdict.reason_codes
    assert answer.approval.quantity == D(1)
    assert verify_approval(*case, answer)
    # Requested $200 still has slack. Only the $2,500 shared-underlying bound
    # becomes $2,500.10 when the native .001-unit step is added.
    verdict = answer.verdict.model_copy(
        update={
            "approved_quantity": D("1.001"),
            "approved_notional_usd": D("100.1"),
            "approved_notional_fraction": D(".01001"),
        }
    )
    approval = answer.approval.model_copy(
        update={
            "quantity": D("1.001"),
            "verdict_hash": verdict.verdict_hash,
        }
    ).sealed()
    assert Fraction(24000) / 10 + Fraction(approval.quantity) * 100 == Fraction("2500.1")
    assert not verify_approval(*case, GateAnswer(verdict=verdict, approval=approval))


@pytest.mark.parametrize("multiplier", [D(2), D("1000.5")])
def test_raw_entry_gate_requires_original_closed_multiplier_grammar(multiplier: Decimal) -> None:
    intent, inputs, limits, state, derived, policy = _wrapped_case()
    assert evaluate_gates(intent, inputs, limits, state, policy).open
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.approval is not None, answer.verdict.reason_codes
    changed = inputs.model_copy(
        update={
            "coin_mappings": (
                inputs.coin_mappings[0].model_copy(update={"multiplier": multiplier}),
            )
        }
    )
    assert (
        RiskCode.INSTRUMENT_UNMAPPED in evaluate_gates(intent, changed, limits, state, policy).codes
    )
    assert not verify_approval(
        intent, changed, limits, state, derived, policy, _reseal_inputs(answer, changed)
    )


def test_raw_inverse_entry_gate_refuses_unproven_wrapped_settlement_units() -> None:
    spec = family_spec("SHIB", ContractFamily.COIN_M_PERPETUAL)
    intent, inputs, limits, state, derived, policy = family_case(spec, price=D(100))
    assert evaluate_gates(intent, inputs, limits, state, policy).open
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.approval is not None, answer.verdict.reason_codes
    assert verify_approval(intent, inputs, limits, state, derived, policy, answer)
    changed = inputs.model_copy(
        update={
            "coin_mappings": (inputs.coin_mappings[0].model_copy(update={"multiplier": D(1000)}),)
        }
    )
    assert (
        RiskCode.INSTRUMENT_UNMAPPED in evaluate_gates(intent, changed, limits, state, policy).codes
    )
    assert not verify_approval(
        intent, changed, limits, state, derived, policy, _reseal_inputs(answer, changed)
    )
