"""The risk inputs across venues (multi-venue plan .cache/mv-design/PLAN.md, task MV1).

What is proven: two venues list ``BTCUSDT`` and the inputs hold both as two instruments, while a
repeated (segment, symbol) is refused everywhere (mutation M1-1); the per-segment rule table of an
instrument is TOTAL and agrees with the quantity units, and a segment without a row is refused, not
a lookup error (M1-4); an account holds only its own venue's pools, positions and entries, and the
inputs hold one account per venue (M1-5); the account modes, the operating facts of a venue and the
venue authorization (``vau_``) refuse what they must; a trade stays on the segment it was first
reserved on (the ``RISK.VENUE_MISMATCH`` golden); an OKX depth notional is price x contracts x
contract value against a ``fractions.Fraction`` oracle; a verdict and its approval name one
segment. The Bybit and OKX specs are the captured rows of 2026-10-15 (tests/unit/risk/data).
"""

from decimal import Decimal
from fractions import Fraction
from itertools import product
from types import MappingProxyType
from typing import Any, Final

import pytest
from pydantic import ValidationError

from tests.unit.risk.input_support import (
    BTC_USD_M,
    LVA_ID,
    NOW_UTC_NS,
    make_account,
    make_bybit_spec,
    make_coin_m_spec,
    make_fees,
    make_inputs,
    make_market,
    make_okx_spec,
    make_outcome,
    make_pool,
    make_position,
    make_reservation,
    make_spec,
    make_vau,
    make_venue_operating,
    make_working_entry,
)
from tests.unit.risk.support import (
    HASH_A,
    HASH_B,
    TRADE_ID,
    make_approval,
    make_intent,
    make_verdict,
)
from trader_domain import risk_inputs
from trader_domain.contract_family import (
    ContractFamily,
    ContractVenue,
    QuantityUnit,
    quantity_unit_of,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import (
    AccountModes,
    InstrumentRiskListing,
    LiveAuthorization,
    RiskInputs,
    depth_sample,
    segment_families,
    synthetic_paper_table,
    venue_binding_code,
)
from trader_domain.risk_intent import LiveStage, TradeIntent
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import content_hash
from trader_domain.venues import (
    CredentialKind,
    InstrumentKey,
    MarginModel,
    VenueId,
)

USD_M, COIN_M = ContractVenue.USD_M, ContractVenue.COIN_M
BYBIT, OKX = ContractVenue.BYBIT_LINEAR, ContractVenue.OKX_SWAP
BTC_BYBIT: Final = InstrumentKey(BYBIT, "BTCUSDT")
BTC_OKX: Final = InstrumentKey(OKX, "BTC-USDT-SWAP")
CRYPTO: Final = ContractFamily.CRYPTO_PERPETUAL


def _table(key: InstrumentKey) -> Any:
    table = synthetic_paper_table(key, CRYPTO)
    assert table is not None
    return table


# --- the key: one symbol on two venues is two instruments (M1-1) ---------------------------------


def test_btcusdt_on_usd_m_and_on_bybit_linear_coexist_and_are_found_by_key() -> None:
    inputs = make_inputs(
        instruments=(make_spec(), make_bybit_spec(), make_okx_spec()),
        fees=(make_fees(), make_fees(venue=BYBIT), make_fees("BTC-USDT-SWAP", OKX)),
        markets=(make_market(), make_market(venue=BYBIT)),
        brackets=(_table(BTC_USD_M), _table(BTC_BYBIT), _table(BTC_OKX)),
    )
    assert inputs.instrument(BTC_USD_M) == make_spec()
    assert inputs.instrument(BTC_BYBIT) == make_bybit_spec()
    assert inputs.instrument(BTC_OKX) == make_okx_spec()
    assert make_spec().key != make_bybit_spec().key
    assert make_spec().symbol == make_bybit_spec().symbol == "BTCUSDT"
    assert inputs.fee_rates(BTC_BYBIT) == make_fees(venue=BYBIT)
    assert inputs.market(BTC_BYBIT) == make_market(venue=BYBIT)
    assert inputs.market(BTC_OKX) is None
    assert inputs.bracket_tables(BTC_BYBIT) == (_table(BTC_BYBIT),)
    assert content_hash(inputs) != content_hash(make_inputs())


@pytest.mark.parametrize(
    "change",
    [
        {"instruments": (make_spec(), make_spec())},
        {"instruments": (make_bybit_spec(), make_bybit_spec())},
        {"fees": (make_fees(venue=BYBIT), make_fees(venue=BYBIT))},
        {"markets": (make_market(venue=BYBIT), make_market(venue=BYBIT))},
        {"brackets": (_table(BTC_BYBIT), _table(BTC_BYBIT))},
    ],
    ids=["usd-m spec", "bybit spec", "fees", "markets", "brackets"],
)
def test_a_repeated_segment_and_symbol_is_refused(change: dict[str, Any]) -> None:
    with pytest.raises(ValidationError, match="repeats"):
        make_inputs(**change)


def test_a_listing_holds_one_segment_and_one_spec_per_instrument() -> None:
    listing = InstrumentRiskListing(
        venue=BYBIT, specs=(make_bybit_spec(),), skipped_symbols=(), as_of_utc_ns=NOW_UTC_NS
    )
    assert listing.spec("BTCUSDT") == make_bybit_spec()
    for specs in ((make_spec(),), (make_bybit_spec(), make_bybit_spec())):
        with pytest.raises(ValidationError):
            InstrumentRiskListing(
                venue=BYBIT, specs=specs, skipped_symbols=(), as_of_utc_ns=NOW_UTC_NS
            )


def test_every_instrument_input_carries_its_segment_and_key() -> None:
    for item, key in (
        (make_spec(), BTC_USD_M),
        (make_bybit_spec(), BTC_BYBIT),
        (make_okx_spec(), BTC_OKX),
        (make_fees(venue=BYBIT), BTC_BYBIT),
        (make_market(venue=BYBIT), BTC_BYBIT),
        (make_market(venue=BYBIT).quality, BTC_BYBIT),
        (make_position(), BTC_USD_M),
        (make_working_entry(), InstrumentKey(USD_M, "ETHUSDT")),
        (make_reservation(), BTC_USD_M),
        (_table(BTC_OKX), BTC_OKX),
        # the key MV14's per-venue loss trips count by (finding MUT-MV-03, mutant E22)
        (make_outcome(), BTC_USD_M),
        (make_outcome(venue=BYBIT), BTC_BYBIT),
        (make_outcome(venue=OKX, symbol="BTC-USDT-SWAP"), BTC_OKX),
        (make_reservation(venue=BYBIT), BTC_BYBIT),
        (
            make_position(venue=COIN_M, symbol="BTCUSD_PERP", margin_asset="BTC"),
            InstrumentKey(COIN_M, "BTCUSD_PERP"),
        ),
    ):
        assert item.key == key, type(item).__name__


# --- the per-segment rule table (M1-4) ------------------------------------------------------------


def test_the_per_segment_rule_table_is_total_read_only_and_agrees_with_the_units() -> None:
    rules = risk_inputs._SEGMENT_RULES
    assert set(rules) == set(ContractVenue)
    for segment, rule in rules.items():
        unit = quantity_unit_of(segment)
        assert rule.contract_size is (unit is QuantityUnit.CONTRACT_INVERSE), segment
        assert rule.contract_value is (unit is QuantityUnit.CONTRACT_LINEAR), segment
        assert ContractFamily.UNKNOWN in rule.families
        assert segment_families(segment) == rule.families
        assert rule.label
    assert segment_families(BYBIT) == segment_families(OKX) == {CRYPTO, ContractFamily.UNKNOWN}
    assert rules[BYBIT].min_notional
    assert not rules[OKX].min_notional
    with pytest.raises(TypeError):
        rules[USD_M] = rules[COIN_M]  # type: ignore[index]


def test_the_specs_of_the_four_segments_are_valid_with_their_units() -> None:
    specs = (make_spec(), make_coin_m_spec(), make_bybit_spec(), make_okx_spec())
    assert [spec.quantity_unit for spec in specs] == [
        QuantityUnit.BASE,
        QuantityUnit.CONTRACT_INVERSE,
        QuantityUnit.BASE,
        QuantityUnit.CONTRACT_LINEAR,
    ]
    assert [spec.is_inverse for spec in specs] == [False, True, False, False]
    assert [spec.venue_id for spec in specs] == [
        VenueId.BINANCE,
        VenueId.BINANCE,
        VenueId.BYBIT,
        VenueId.OKX,
    ]
    assert [spec.margin_model for spec in specs] == [
        MarginModel.BINANCE_USDM,
        MarginModel.BINANCE_COINM,
        MarginModel.BYBIT_LINEAR,
        MarginModel.OKX_SWAP,
    ]
    # the fifth member is the Kraken placeholder of task KR0 (.cache/kr-design/PLAN.md): its
    # instrument rule admits family UNKNOWN only until task KR1 (tests/unit/domain/test_venues.py)
    assert list(MarginModel)[len(specs) :] == [MarginModel.KRAKEN_PF]
    okx = make_okx_spec()
    assert okx.contract_value == Decimal("0.01")
    assert okx.min_notional is None
    assert okx.min_qty * okx.contract_value == Decimal("0.0001")  # 0.0001 BTC, plan check K6
    assert make_bybit_spec().min_notional == Decimal(5)


BYBIT_BREAKS: Final[dict[str, dict[str, Any]]] = {
    "no minimum notional": {"min_notional": None},
    "a contract size": {"contract_size": Decimal(100)},
    "a contract value": {"contract_value": Decimal("0.01")},
    "a COIN-M family": {"family": ContractFamily.COIN_M_PERPETUAL},
    "a quarterly": {"family": ContractFamily.QUARTERLY_DELIVERY, "delivery_ms": 1},
    "a TradFi family": {"family": ContractFamily.TRADIFI_PERPETUAL},
    "a contract unit": {"quantity_unit": QuantityUnit.CONTRACT_LINEAR},
}
OKX_BREAKS: Final[dict[str, dict[str, Any]]] = {
    "no contract value": {"contract_value": None},
    "a minimum notional": {"min_notional": Decimal(5)},
    "a contract size": {"contract_size": Decimal(100)},
    "a base unit": {"quantity_unit": QuantityUnit.BASE},
    "an inverse unit": {"quantity_unit": QuantityUnit.CONTRACT_INVERSE},
    "a COIN-M family": {"family": ContractFamily.COIN_M_DELIVERY, "delivery_ms": 1},
    "a zero contract value": {"contract_value": Decimal(0)},
}


@pytest.mark.parametrize("name", sorted(BYBIT_BREAKS))
def test_a_bybit_spec_refuses_what_its_segment_has_not(name: str) -> None:
    with pytest.raises(ValidationError):
        make_bybit_spec(**BYBIT_BREAKS[name])


@pytest.mark.parametrize("name", sorted(OKX_BREAKS))
def test_an_okx_spec_refuses_what_its_segment_has_not(name: str) -> None:
    with pytest.raises(ValidationError):
        make_okx_spec(**OKX_BREAKS[name])


def test_a_coin_m_spec_refuses_a_contract_value_and_a_base_unit() -> None:
    for change in ({"contract_value": Decimal(1)}, {"quantity_unit": QuantityUnit.BASE}):
        with pytest.raises(ValidationError):
            make_coin_m_spec(**change)


def test_a_segment_without_a_rule_is_refused_not_a_lookup_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mutation M1-4: a missing row must give a refusal (ValidationError), never a KeyError."""
    partial = MappingProxyType(
        {
            segment: rule
            for segment, rule in risk_inputs._SEGMENT_RULES.items()
            if segment is not OKX
        }
    )
    monkeypatch.setattr(risk_inputs, "_SEGMENT_RULES", partial)
    with pytest.raises(ValidationError, match="no instrument rule"):
        make_okx_spec()
    assert segment_families(OKX) == frozenset()
    assert synthetic_paper_table(BTC_OKX, CRYPTO) is None
    assert make_bybit_spec().key == BTC_BYBIT  # the other rows still work


def test_the_synthetic_table_follows_the_families_of_the_segment() -> None:
    assert _table(BTC_OKX).key == BTC_OKX
    assert synthetic_paper_table(BTC_OKX, ContractFamily.COIN_M_PERPETUAL) is None
    assert synthetic_paper_table(BTC_BYBIT, ContractFamily.TRADIFI_PERPETUAL) is None
    assert synthetic_paper_table(BTC_USD_M, ContractFamily.COIN_M_DELIVERY) is None


# --- one account per venue, holding its own venue's rows (M1-5) -----------------------------------


def _bybit_pool() -> Any:
    return make_pool(venue=BYBIT)


def test_an_account_cannot_hold_another_venues_pool_position_or_entry() -> None:
    for change in (
        {"pools": (make_pool(), _bybit_pool())},
        {"positions": (make_position(venue=BYBIT),)},
        {"working_entries": (make_working_entry(venue=OKX),)},
        {"venue_id": VenueId.BYBIT},
    ):
        with pytest.raises(ValidationError, match="another venue"):
            make_account(**change)
    bybit = make_account(venue_id=VenueId.BYBIT, pools=(_bybit_pool(),))
    assert bybit.pool(BYBIT, "USDT") == _bybit_pool()
    assert bybit.pool(USD_M, "USDT") is None
    binance = make_account(
        pools=(make_pool(), make_pool(venue=COIN_M, asset="BTC")),
        positions=(make_position(), make_position(venue=COIN_M, trade_ref=None)),
    )
    assert binance.position(BTC_USD_M) == make_position()
    assert binance.position(InstrumentKey(COIN_M, "BTCUSDT")) is not None
    assert binance.position(BTC_BYBIT) is None


def test_the_inputs_hold_one_account_one_set_of_facts_and_one_authorization_per_venue() -> None:
    bybit = make_account(venue_id=VenueId.BYBIT, pools=(_bybit_pool(),))
    inputs = make_inputs(
        accounts=(make_account(), bybit),
        venue_operating=(make_venue_operating(), make_venue_operating(venue_id=VenueId.BYBIT)),
        venue_authorizations=(make_vau(),),
    )
    assert inputs.account(VenueId.BYBIT) == bybit
    assert inputs.account(VenueId.BINANCE) == make_account()
    assert inputs.account(VenueId.OKX) is None
    assert inputs.operating_of(VenueId.BYBIT) == make_venue_operating(venue_id=VenueId.BYBIT)
    assert inputs.venue_authorization(VenueId.BINANCE) == make_vau()
    assert inputs.venue_authorization(VenueId.BYBIT) is None
    for change in (
        {"accounts": (make_account(), make_account())},
        {"accounts": (bybit, bybit)},
        {"venue_operating": (make_venue_operating(), make_venue_operating())},
        {"venue_authorizations": (make_vau(), make_vau(vau_id="vau_01JF0000000000000000000000"))},
    ):
        with pytest.raises(ValidationError, match="repeats"):
            make_inputs(**change)


# --- account modes, the operating facts of a venue, the venue authorization -----------------------

FLAGS: Final = (True, False, None)


@pytest.mark.parametrize(("hedge", "multi", "locked"), list(product(FLAGS, FLAGS, FLAGS)))
def test_the_account_modes_of_the_three_flags(
    hedge: bool | None, multi: bool | None, locked: bool | None
) -> None:
    modes = AccountModes.of_flags(
        hedge_mode=hedge, multi_assets_margin=multi, api_trading_locked=locked
    )
    assert modes.one_way is (None if hedge is None else not hedge)
    assert modes.single_asset_ok is (None if multi is None else not multi)
    assert modes.trading_locked is locked


def test_account_modes_refuse_a_non_bool() -> None:
    for name in AccountModes.model_fields:
        fields: dict[str, Any] = {"one_way": True, "single_asset_ok": True, "trading_locked": False}
        with pytest.raises(ValidationError):
            AccountModes(**{**fields, name: 1})


def test_an_unknown_position_is_of_its_own_venue_only() -> None:
    facts = make_venue_operating(unknown_position_symbols=("BTCUSDT",))
    assert facts.position_unknown(BTC_USD_M)
    assert facts.position_unknown(InstrumentKey(COIN_M, "BTCUSDT"))  # one Binance account
    assert not facts.position_unknown(BTC_BYBIT)
    assert not facts.position_unknown(InstrumentKey(USD_M, "ETHUSDT"))
    with pytest.raises(ValidationError):
        make_venue_operating(venue_id="SPOT")


def _live(**overrides: Any) -> LiveAuthorization:
    fields: dict[str, Any] = {
        "confirmation_id": LVA_ID,
        "limit_set_hash": HASH_A,
        "stage": LiveStage.CONTROLLED,
        "confirmed_utc_ns": NOW_UTC_NS - 2,
    }
    fields.update(overrides)
    return LiveAuthorization(**fields)


def test_a_venue_authorization_binds_the_global_consent_and_its_limit_set() -> None:
    vau = make_vau()
    assert vau.bound_to(_live())
    assert not vau.bound_to(None)
    assert not vau.bound_to(_live(confirmation_id="lva_01JG0000000000000000000000"))
    assert not vau.bound_to(_live(limit_set_hash=HASH_B))
    assert make_vau(drill_evidence_hash=None).drill_evidence_hash is None
    assert type(vau).model_validate(vau.model_dump()) == vau


@pytest.mark.parametrize(
    "change",
    [
        {"venue_id": VenueId.BINANCE, "signing_algorithm": CredentialKind.HMAC},
        {"venue_id": VenueId.OKX, "signing_algorithm": CredentialKind.KEYPAIR_ED25519},
        {"venue_id": VenueId.BYBIT, "signing_algorithm": CredentialKind.HMAC_PASSPHRASE},
        {"recon_clean_utc_ns": NOW_UTC_NS + 1},
        {"vau_id": "vau_short"},
        {"vau_id": "lva_01JD0000000000000000000000"},
        {"key_fingerprint": "not a hash"},
        {"lva_id": ""},
    ],
)
def test_a_venue_authorization_refuses_a_contradiction(change: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        make_vau(**change)


def test_the_credential_kinds_of_each_venue_are_accepted() -> None:
    for venue, kind in (
        (VenueId.BYBIT, CredentialKind.KEYPAIR_RSA2048),
        (VenueId.BYBIT, CredentialKind.HMAC),
        (VenueId.OKX, CredentialKind.HMAC_PASSPHRASE),
    ):
        assert make_vau(venue_id=venue, signing_algorithm=kind).venue_id is venue


# --- a trade stays on its segment: the RISK.VENUE_MISMATCH golden --------------------------------

_ON_TRADE: Final = {"trade_ref": TRADE_ID, "leg": 1}
_MARKET: Final = {"order_kind": "MARKET", "entry_price": None, "time_in_force": None}
_NO_ENTRY: Final = {
    "sizing": None,
    "leverage_request": None,
    "margin_type_pref": None,
    "invalidation_price": None,
}


def _add(venue: str) -> TradeIntent:
    return make_intent(action="ADD", venue=venue, **_ON_TRADE)


def _reduce(venue: str) -> TradeIntent:
    return make_intent(
        action="REDUCE",
        venue=venue,
        reduce_fraction="0.5",
        protection=None,
        timeframe=None,
        **_ON_TRADE,
        **_MARKET,
        **_NO_ENTRY,
    )


def _close(venue: str) -> TradeIntent:
    return make_intent(
        action="CLOSE", venue=venue, protection=None, timeframe=None, **_ON_TRADE, **_NO_ENTRY
    )


def _held_on_usd_m() -> RiskInputs:
    return make_inputs(accounts=(make_account(positions=(make_position(),)),))


def test_the_venue_mismatch_golden() -> None:
    """The trade ``trd_01JA...`` holds a USD-M BTCUSDT long; an ADD routed to Bybit linear is
    refused with RISK.VENUE_MISMATCH, the same ADD on USD-M passes this rule."""
    inputs = _held_on_usd_m()
    assert inputs.trade_segments(TRADE_ID) == {USD_M}
    code = venue_binding_code(_add("BYBIT_LINEAR"), inputs)
    assert code is RiskCode.VENUE_MISMATCH
    assert code.value == "RISK.VENUE_MISMATCH"
    assert code.message == "This trade belongs to another exchange or listing segment."
    assert venue_binding_code(_add("USD_M"), inputs) is None


@pytest.mark.parametrize("build", [_add, _reduce, _close], ids=["add", "reduce", "close"])
def test_every_action_on_a_trade_names_its_segment(build: Any) -> None:
    inputs = _held_on_usd_m()
    assert venue_binding_code(build("USD_M"), inputs) is None
    for venue in ("COIN_M", "BYBIT_LINEAR", "OKX_SWAP"):
        assert venue_binding_code(build(venue), inputs) is RiskCode.VENUE_MISMATCH, venue


def test_the_first_reservation_binds_a_trade_before_any_fill() -> None:
    reserved = make_inputs(reservations=(make_reservation(venue=BYBIT),))
    assert reserved.trade_segments(TRADE_ID) == {BYBIT}
    assert venue_binding_code(_add("USD_M"), reserved) is RiskCode.VENUE_MISMATCH
    assert venue_binding_code(_add("BYBIT_LINEAR"), reserved) is None
    working = make_inputs(
        accounts=(make_account(working_entries=(make_working_entry(trade_ref=TRADE_ID),)),)
    )
    assert working.trade_segments(TRADE_ID) == {USD_M}


def test_a_new_trade_and_an_unknown_trade_bind_nothing() -> None:
    inputs = _held_on_usd_m()
    assert venue_binding_code(make_intent(venue="OKX_SWAP", symbol="BTC-USDT-SWAP"), inputs) is None
    assert venue_binding_code(_add("OKX_SWAP"), make_inputs()) is None
    assert make_inputs().trade_segments(TRADE_ID) == frozenset()


OTHER_TRADE: Final = "trd_01JB0000000000000000000000"


def test_the_rows_of_another_trade_never_bind_this_trade() -> None:
    """Finding MUT-MV-04 (mutants E09 and E10): only the trade's OWN reservations, positions and
    entries bind it. Another trade's Bybit reservation and its COIN-M position leave the USD-M
    trade free to ADD on USD-M (in normal multi-venue operation, not a refusal)."""
    other_position = make_position(
        venue=COIN_M, symbol="BTCUSD_PERP", trade_ref=OTHER_TRADE, margin_asset="BTC"
    )
    account = make_account(
        pools=(make_pool(), make_pool(venue=COIN_M, asset="BTC")),
        positions=(make_position(), other_position),
    )
    inputs = make_inputs(
        accounts=(account,),
        reservations=(make_reservation(venue=BYBIT, trade_ref=OTHER_TRADE),),
    )
    assert inputs.trade_segments(TRADE_ID) == {USD_M}
    assert inputs.trade_segments(OTHER_TRADE) == {COIN_M, BYBIT}
    assert venue_binding_code(_add("USD_M"), inputs) is None
    assert venue_binding_code(_add("BYBIT_LINEAR"), inputs) is RiskCode.VENUE_MISMATCH
    reserved_only = make_inputs(
        reservations=(make_reservation(venue=BYBIT, trade_ref=OTHER_TRADE),),
    )
    assert reserved_only.trade_segments(TRADE_ID) == frozenset()
    assert venue_binding_code(_add("USD_M"), reserved_only) is None
    held_only = make_inputs(
        accounts=(
            make_account(
                pools=(make_pool(), make_pool(venue=COIN_M, asset="BTC")),
                positions=(other_position,),
            ),
        )
    )
    assert held_only.trade_segments(TRADE_ID) == frozenset()
    assert venue_binding_code(_add("OKX_SWAP"), held_only) is None


def test_a_trade_found_on_two_segments_refuses_entries_and_lets_reductions_through() -> None:
    split = make_inputs(
        accounts=(make_account(positions=(make_position(),)),),
        reservations=(make_reservation(venue=BYBIT),),
    )
    assert split.trade_segments(TRADE_ID) == {USD_M, BYBIT}
    assert venue_binding_code(_add("USD_M"), split) is RiskCode.VENUE_MISMATCH
    assert venue_binding_code(_add("BYBIT_LINEAR"), split) is RiskCode.VENUE_MISMATCH
    assert venue_binding_code(_reduce("USD_M"), split) is None
    assert venue_binding_code(_close("BYBIT_LINEAR"), split) is None
    assert venue_binding_code(_close("OKX_SWAP"), split) is RiskCode.VENUE_MISMATCH


# --- the OKX depth notional (Fraction oracle) ----------------------------------------------------

OKX_BIDS: Final = [
    (Decimal("81220.9"), Decimal("12.34")),
    (Decimal("81220.0"), Decimal(5)),
    (Decimal("80700.0"), Decimal(40)),
]
OKX_ASKS: Final = [
    (Decimal("81221.0"), Decimal("7.01")),
    (Decimal("81300.5"), Decimal(3)),
    (Decimal("81700.0"), Decimal(40)),
]


def test_an_okx_depth_notional_is_price_times_contracts_times_contract_value() -> None:
    value = make_okx_spec().contract_value
    assert value is not None
    sample = depth_sample(
        "BTC-USDT-SWAP",
        NOW_UTC_NS,
        OKX_BIDS,
        OKX_ASKS,
        bids_whole=True,
        asks_whole=True,
        band_fraction=risk_inputs.DEPTH_BAND_FRACTION,
        contract_size=None,
        contract_value=value,
    )
    assert sample is not None
    mid = (Fraction(OKX_BIDS[0][0]) + Fraction(OKX_ASKS[0][0])) / 2
    band = Fraction(risk_inputs.DEPTH_BAND_FRACTION)
    inside_bids = [(p, q) for p, q in OKX_BIDS if Fraction(p) >= mid * (1 - band)]
    inside_asks = [(p, q) for p, q in OKX_ASKS if Fraction(p) <= mid * (1 + band)]
    assert len(inside_bids) == len(inside_asks) == 2
    oracle_bid = sum(
        (Fraction(p) * Fraction(q) * Fraction(value) for p, q in inside_bids), Fraction(0)
    )
    oracle_ask = sum(
        (Fraction(p) * Fraction(q) * Fraction(value) for p, q in inside_asks), Fraction(0)
    )
    assert Fraction(sample.bid_notional) == oracle_bid
    assert Fraction(sample.ask_notional) == oracle_ask
    assert sample.bid_quantity == Decimal("17.34")  # contracts, the unit of the segment
    linear = depth_sample(
        "BTC-USDT-SWAP",
        NOW_UTC_NS,
        OKX_BIDS,
        OKX_ASKS,
        bids_whole=True,
        asks_whole=True,
        band_fraction=risk_inputs.DEPTH_BAND_FRACTION,
        contract_size=None,
        contract_value=None,
    )
    assert linear is not None
    assert Fraction(linear.bid_notional) == oracle_bid / Fraction(value)


@pytest.mark.parametrize(
    ("size", "value"),
    [(Decimal(100), Decimal("0.01")), (None, Decimal(0)), (None, Decimal(-1))],
)
def test_a_depth_with_both_sizes_or_a_bad_contract_value_is_refused(
    size: Decimal | None, value: Decimal
) -> None:
    with pytest.raises(ValueError, match="contract"):
        depth_sample(
            "BTC-USDT-SWAP",
            NOW_UTC_NS,
            OKX_BIDS,
            OKX_ASKS,
            bids_whole=True,
            asks_whole=True,
            band_fraction=risk_inputs.DEPTH_BAND_FRACTION,
            contract_size=size,
            contract_value=value,
        )


# --- a verdict and its approval name one segment --------------------------------------------------


def test_an_approval_of_another_segment_is_not_the_approval_of_the_verdict() -> None:
    approval = make_approval()
    assert approval.venue_id is VenueId.BINANCE
    assert approval.key == BTC_USD_M
    assert GateAnswer(verdict=make_verdict(), approval=approval).approval == approval
    bybit_verdict = make_verdict(venue=BYBIT)
    with pytest.raises(ValidationError, match="another verdict"):
        GateAnswer(
            verdict=bybit_verdict,
            approval=make_approval(verdict_hash=bybit_verdict.verdict_hash),
        )
    with pytest.raises(ValidationError):
        make_verdict(venue="SPOT")


@pytest.mark.parametrize(
    ("segment", "symbol", "venue_id"),
    [
        (USD_M, "BTCUSDT", VenueId.BINANCE),
        (COIN_M, "BTCUSD_PERP", VenueId.BINANCE),
        (BYBIT, "BTCUSDT", VenueId.BYBIT),
        (OKX, "BTC-USDT-SWAP", VenueId.OKX),
    ],
)
def test_an_approval_names_the_account_and_the_instrument_of_its_own_segment(
    segment: ContractVenue, symbol: str, venue_id: VenueId
) -> None:
    """Finding MUT-MV-03 (mutants G01 and G02): Phase 5 sends an approved entry to the account
    ``venue_id`` names, on the instrument ``key`` names; a Bybit or OKX approval is never
    Binance's."""
    approval = make_approval(venue=segment, symbol=symbol)
    assert approval.venue_id is venue_id
    assert approval.key == InstrumentKey(segment, symbol)
