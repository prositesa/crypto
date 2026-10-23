"""Scratch editor for KR0: tests/unit/domain/test_venues.py, the Kraken rows."""

import sys
from pathlib import Path

path = Path(sys.argv[1])
s = path.read_text(encoding="utf-8")


def rep(old: str, new: str) -> None:
    global s
    assert s.count(old) == 1, (old, s.count(old))
    s = s.replace(old, new)


rep(
    '''"""The venue vocabulary (trader_domain.venues; multi-venue plan .cache/mv-design/PLAN.md, MV0).

The expected tables are written out here from the plan (section 4.1 "Identity" and 4.6), never
read from the module under test: a mutation such as ``venue_of(OKX_SWAP) = BINANCE`` (M0-2) must
disagree with them.
"""''',
    '''"""The venue vocabulary (trader_domain.venues; multi-venue plan .cache/mv-design/PLAN.md, MV0).

The expected tables are written out here from the plan (section 4.1 "Identity" and 4.6), never
read from the module under test: a mutation such as ``venue_of(OKX_SWAP) = BINANCE`` (M0-2) must
disagree with them. The Kraken rows come from the Kraken plan (.cache/kr-design/PLAN.md section
4.1 and task KR0), with its fail-closed risk placeholders until task KR1 (mutations K0-1, K0-2,
K0-6 and K0-10 must disagree with them).
"""''',
)

rep(
    '''from tests.conftest import PROJECT_ROOT
from tests.unit.domain.market_support import IO_ROOTS, imported_modules
from trader_domain import contract_family, venues
from trader_domain.contract_family import ContractVenue, QuantityUnit
''',
    '''from tests.conftest import PROJECT_ROOT
from tests.unit.domain.market_support import IO_ROOTS, imported_modules
from trader_domain import contract_family, risk_inputs, risk_money, venues
from trader_domain.contract_family import ContractFamily, ContractVenue, QuantityUnit, UnderlyingKind
from trader_domain.exchange_models import PositionDirection
from trader_domain.risk_inputs import (
    BracketBasis,
    BracketSource,
    BracketTable,
    BracketTier,
    InstrumentRiskSpec,
    segment_families,
)
from trader_domain.risk_intent import OrderKind
''',
)

rep(
    '''BYBIT_LINEAR, OKX_SWAP = ContractVenue.BYBIT_LINEAR, ContractVenue.OKX_SWAP
CJK_SYMBOLS''',
    '''BYBIT_LINEAR, OKX_SWAP = ContractVenue.BYBIT_LINEAR, ContractVenue.OKX_SWAP
KRAKEN_PF: Final = ContractVenue.KRAKEN_PF
CJK_SYMBOLS''',
)

rep(
    '''    BYBIT_LINEAR: VenueId.BYBIT,
    OKX_SWAP: VenueId.OKX,
}
UNIT_OF: Final = {''',
    '''    BYBIT_LINEAR: VenueId.BYBIT,
    OKX_SWAP: VenueId.OKX,
    KRAKEN_PF: VenueId.KRAKEN,
}
UNIT_OF: Final = {''',
)

rep(
    '''    OKX_SWAP: QuantityUnit.CONTRACT_LINEAR,
}
MODEL_OF: Final = {''',
    '''    OKX_SWAP: QuantityUnit.CONTRACT_LINEAR,
    KRAKEN_PF: QuantityUnit.BASE,
}
MODEL_OF: Final = {''',
)

rep(
    '''    OKX_SWAP: MarginModel.OKX_SWAP,
}
''',
    '''    OKX_SWAP: MarginModel.OKX_SWAP,
    KRAKEN_PF: MarginModel.KRAKEN_PF,
}
''',
)

rep(
    '''    assert [member.value for member in VenueId] == ["BINANCE", "BYBIT", "OKX"]
    assert [member.value for member in CredentialKind] == [
        "KEYPAIR_ED25519",
        "KEYPAIR_RSA2048",
        "HMAC",
        "HMAC_PASSPHRASE",
    ]''',
    '''    assert [member.value for member in VenueId] == ["BINANCE", "BYBIT", "OKX", "KRAKEN"]
    assert [member.value for member in CredentialKind] == [
        "KEYPAIR_ED25519",
        "KEYPAIR_RSA2048",
        "HMAC",
        "HMAC_PASSPHRASE",
        "HMAC_SHA512",
    ]''',
)

rep(
    '''        "BYBIT_LINEAR",
        "OKX_SWAP",
    ]
    assert all(member.name == member.value for member in VenueId)''',
    '''        "BYBIT_LINEAR",
        "OKX_SWAP",
        "KRAKEN_PF",
    ]
    assert all(member.name == member.value for member in VenueId)
    assert all(member.name == member.value for member in CredentialKind)
    assert all(member.name == member.value for member in MarginModel)''',
)

rep(
    '''        VenueId.OKX: (OKX_SWAP,),
    }
    for venue, segments in SEGMENTS_OF.items():''',
    '''        VenueId.OKX: (OKX_SWAP,),
        VenueId.KRAKEN: (KRAKEN_PF,),
    }
    for venue, segments in SEGMENTS_OF.items():''',
)

rep(
    '''@pytest.mark.parametrize(("segment", "venue"), [(BYBIT_LINEAR, "BYBIT"), (OKX_SWAP, "OKX")])
def test_the_guard_refuses_the_segment_of_another_venue_and_names_it(''',
    '''@pytest.mark.parametrize(
    ("segment", "venue"), [(BYBIT_LINEAR, "BYBIT"), (OKX_SWAP, "OKX"), (KRAKEN_PF, "KRAKEN")]
)
def test_the_guard_refuses_the_segment_of_another_venue_and_names_it(''',
)

rep(
    '''        (OKX_SWAP, "BTC-USDT-SWAP", "OKX_SWAP:BTC-USDT-SWAP"),
''',
    '''        (OKX_SWAP, "BTC-USDT-SWAP", "OKX_SWAP:BTC-USDT-SWAP"),
        (KRAKEN_PF, "PF_XBTUSD", "KRAKEN_PF:PF_XBTUSD"),
''',
)

rep(
    '''    binance, bybit, okx = (VENUE_DESCRIPTORS[venue] for venue in VenueId)''',
    '''    binance, bybit, okx, kraken = (VENUE_DESCRIPTORS[venue] for venue in VenueId)''',
)

rep(
    '''    assert (okx.display_name, okx.segments, okx.credential_kinds) == (
        "OKX",
        (OKX_SWAP,),
        (CredentialKind.HMAC_PASSPHRASE,),
    )
''',
    '''    assert (okx.display_name, okx.segments, okx.credential_kinds) == (
        "OKX",
        (OKX_SWAP,),
        (CredentialKind.HMAC_PASSPHRASE,),
    )
    # Kraken plan 4.1 and 4.7: an API key with its base64 private key, HMAC-SHA512, the only kind
    assert (kraken.display_name, kraken.segments, kraken.credential_kinds) == (
        "Kraken",
        (KRAKEN_PF,),
        (CredentialKind.HMAC_SHA512,),
    )
    assert CredentialKind.HMAC not in kraken.credential_kinds  # HMAC is HMAC-SHA256 (mutation K0-6)
''',
)

rep(
    '''        {"segments": (USD_M, COIN_M, OKX_SWAP)},
''',
    '''        {"segments": (USD_M, COIN_M, OKX_SWAP)},
        {"segments": (USD_M, COIN_M, KRAKEN_PF)},
''',
)

s += '''

# --- the Kraken rows (Kraken plan task KR0) -------------------------------------------------------


def test_the_kraken_segment_is_kraken_s_and_kraken_s_only() -> None:
    """Mutation K0-1 (venue_of(KRAKEN_PF) = BINANCE) and K0-2 (its unit CONTRACT_LINEAR) disagree
    with these; the Binance guard refuses it before anything is read (plan 4.1, MV K1)."""
    assert venue_of(KRAKEN_PF) is VenueId.KRAKEN
    assert SEGMENTS_OF[VenueId.KRAKEN] == (KRAKEN_PF,)
    assert KRAKEN_PF not in BINANCE_SEGMENTS
    assert quantity_unit_of(KRAKEN_PF) is QuantityUnit.BASE
    assert margin_model_of(KRAKEN_PF) is MarginModel.KRAKEN_PF
    assert InstrumentKey(KRAKEN_PF, "PF_XBTUSD").venue is VenueId.KRAKEN
    with pytest.raises(ValueError, match="KRAKEN_PF belongs to KRAKEN, not to Binance"):
        require_binance_segment(KRAKEN_PF)


def test_the_kraken_main_account_rule_is_written_on_its_margin_model() -> None:
    """FV hand-off H-FV9: the Kraken MAIN account is never portfolio-margined, never a Unified
    Wallet, and options are never enabled on it; its margin model says so."""
    doc = " ".join((MarginModel.__doc__ or "").split())
    assert "never a Unified Wallet and never portfolio-margined" in doc
    assert "options are never enabled on it (FV hand-off H-FV9)" in doc
    module = " ".join((venues.__doc__ or "").split())
    assert "never portfolio-margined" in module
    assert "Q-FV-31" in module


def _kraken_table() -> BracketTable:
    """One tier of the LIVE PF_XBTUSD retail margin levels (IM 0.01, MM 0.005; Kraken plan 4.4)."""
    return BracketTable(
        symbol="PF_XBTUSD",
        venue=KRAKEN_PF,
        source=BracketSource.SYNTHETIC_PAPER,
        basis=BracketBasis.NOTIONAL,
        tiers=(
            BracketTier(
                floor=Decimal(0),
                cap=Decimal(1_000_000),
                maint_margin_ratio=Decimal("0.005"),
                cum=Decimal(0),
                max_leverage=50,
            ),
        ),
        as_of_utc_ns=None,
    )


def _kraken_estimate(**changes: object) -> risk_money.LiquidationEstimate:
    """The Kraken plan's golden position (4.4): long 0.0006 BTC at 81,871.5, isolated 9.8246 USD;
    KR1 gives it LP about 65,859, KR0 has no line for it."""
    arguments: dict[str, object] = {
        "model": MarginModel.KRAKEN_PF,
        "side": PositionDirection.LONG,
        "quantity": Decimal("0.0006"),
        "entry_price": Decimal("81871.5"),
        "wallet": Decimal("9.8246"),
        "contract_size": None,
        "contract_value": None,
        "tick": Decimal(1),
        "cross": None,
        "venue_terms": None,
    }
    arguments.update(changes)
    return risk_money.liquidation_price(_kraken_table(), **arguments)  # type: ignore[arg-type]


def test_the_kraken_liquidation_estimate_is_a_calc_failure_until_kr1() -> None:
    assert MarginModel.KRAKEN_PF in risk_money.PLACEHOLDER_ROWS
    assert risk_money.PLACEHOLDER_ROWS == frozenset({MarginModel.KRAKEN_PF})
    assert MarginModel.KRAKEN_PF not in risk_money.VENUE_ROWS
    estimate = _kraken_estimate()
    assert estimate.status is risk_money.LiquidationStatus.CALC_FAILURE
    assert (estimate.price, estimate.tier_index, estimate.iterations) == (None, None, 0)
    # a short, a cross pool or a wallet under water gets no other answer
    assert _kraken_estimate(side=PositionDirection.SHORT).status is (
        risk_money.LiquidationStatus.CALC_FAILURE
    )
    pool = risk_money.CrossPool(other_maintenance=Decimal(1), other_upnl=Decimal(-1))
    assert _kraken_estimate(cross=pool).status is risk_money.LiquidationStatus.CALC_FAILURE
    assert _kraken_estimate(wallet=Decimal(-5)).status is (
        risk_money.LiquidationStatus.CALC_FAILURE
    )


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"contract_size": Decimal(1)}, "has no contract size"),  # linear: no contract size
        ({"contract_value": Decimal(1)}, "has no contract value"),  # one contract is one base unit
        ({"side": PositionDirection.FLAT}, "LONG or SHORT"),
        ({"quantity": Decimal(0)}, "quantity"),
        ({"tick": Decimal(0)}, "tick"),
    ],
)
def test_the_kraken_liquidation_estimate_still_checks_its_arguments(
    changes: dict[str, object], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        _kraken_estimate(**changes)


def test_the_kraken_cost_to_open_and_funding_are_refused_until_kr1() -> None:
    with pytest.raises(ValueError, match="no cost-to-open row for KRAKEN_PF"):
        risk_money.cost_to_open(
            OrderKind.LIMIT,
            PositionDirection.LONG,
            model=MarginModel.KRAKEN_PF,
            quantity=Decimal("0.0006"),
            order_price=Decimal("81871.5"),
            last_price=Decimal("81871.5"),
            mark_price=Decimal("81871.5"),
            leverage=5,
            contract_size=None,
        )
    with pytest.raises(ValueError, match="no funding row for KRAKEN_PF"):
        risk_money.funding_estimate(
            model=MarginModel.KRAKEN_PF,
            side=PositionDirection.LONG,
            quantity=Decimal("0.0006"),
            mark_price=Decimal("81871.5"),
            rate=Decimal("0.0000191"),
            intervals=24,
            contract_size=None,
            contract_value=None,
        )


def test_the_other_rows_of_the_margin_arithmetic_are_unchanged() -> None:
    assert dict(risk_money._CONTRACT_TERMS) == {
        MarginModel.BINANCE_USDM: (False, False),
        MarginModel.BINANCE_COINM: (True, False),
        MarginModel.BYBIT_LINEAR: (False, False),
        MarginModel.OKX_SWAP: (False, True),
        MarginModel.KRAKEN_PF: (False, False),
    }
    assert risk_money.VENUE_ROWS == frozenset({MarginModel.BYBIT_LINEAR, MarginModel.OKX_SWAP})


def _kraken_spec(**changes: object) -> InstrumentRiskSpec:
    """A PF_XBTUSD spec as the Kraken adapter will map it (LIVE instruments of 2026-10-16: tick 1,
    contractValueTradePrecision 4, so a step of 0.0001 BTC; maxPositionSize 1,200)."""
    fields: dict[str, object] = {
        "symbol": "PF_XBTUSD",
        "venue": KRAKEN_PF,
        "quantity_unit": QuantityUnit.BASE,
        "family": ContractFamily.UNKNOWN,
        "base_asset": "BTC",
        "quote_asset": "USD",
        "margin_asset": "USD",
        "contract_size": None,
        "contract_value": None,
        "tick": Decimal(1),
        "step": Decimal("0.0001"),
        "min_qty": Decimal("0.0001"),
        "max_qty": Decimal(1200),
        "market_step": Decimal("0.0001"),
        "market_min_qty": Decimal("0.0001"),
        "market_max_qty": Decimal(1200),
        "min_notional": None,
        "percent_price_up": None,
        "percent_price_down": None,
        "market_take_bound": None,
        "trigger_protect": None,
        "liquidation_fee": None,
        "underlying_type": UnderlyingKind.COIN,
        "underlying_sub_types": None,
        "delivery_ms": None,
        "onboard_ms": None,
        "position_control_side": None,
        "status_raw": "TRADING",
        "as_of_utc_ns": 1_792_122_663_489_000_000,
    }
    fields.update(changes)
    return InstrumentRiskSpec(**fields)  # type: ignore[arg-type]


def test_the_kraken_instrument_rule_is_a_placeholder_that_admits_only_unknown() -> None:
    """Until task KR1 every Kraken instrument is family UNKNOWN for the risk engine, so an entry is
    refused (mutation K0-10 admits CRYPTO_PERPETUAL)."""
    assert segment_families(KRAKEN_PF) == frozenset({ContractFamily.UNKNOWN})
    rule = risk_inputs._SEGMENT_RULES[KRAKEN_PF]
    assert (rule.contract_size, rule.contract_value, rule.min_notional) == (False, False, False)
    spec = _kraken_spec()
    assert spec.venue_id is VenueId.KRAKEN
    assert spec.margin_model is MarginModel.KRAKEN_PF
    assert not spec.is_inverse
    for family in ContractFamily:
        if family is ContractFamily.UNKNOWN:
            continue
        with pytest.raises(ValidationError, match="the family does not belong"):
            _kraken_spec(family=family)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"min_notional": Decimal(5)}, "a Kraken perpetual contract has no minimum notional"),
        ({"contract_size": Decimal(1)}, "a Kraken perpetual contract has no contract size"),
        ({"contract_value": Decimal(1)}, "a Kraken perpetual contract has no contract value"),
        ({"quantity_unit": QuantityUnit.CONTRACT_LINEAR}, "the quantity unit"),
    ],
)
def test_a_kraken_spec_carries_no_size_field_and_no_minimum_notional(
    changes: dict[str, object], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        _kraken_spec(**changes)
'''

path.write_text(s, encoding="utf-8", newline="\n")
print("ok")
