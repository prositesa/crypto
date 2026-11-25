"""P5 E13 AccountReader (H5-04): the reconciled projection, and nothing older than its age.

The projection is Codex's ``build_account_state`` of the latest FULL read (every native
exposure; no zero wallet, entry or leverage default); this reader keeps it with the monotonic
moment of its read and answers None (CALC_FAILURE upstream) when it is missing, could not be
built, or is older than recon.account_max_age_ms.
"""

from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.unit.execution import test_venue_models as native
from tests.unit.recon import test_compare as comparison
from tests.unit.recon.e13_support import ReconRig, recon_rig
from tests.unit.recon.test_decisions import projection, projection_fact, protected_read
from trader.recon.account import ReconAccountReader
from trader_domain import recon_model as model
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractVenue, quantity_unit_of
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.recon_model import (
    AccountLifetime,
    AccountProjection,
    AccountProjectionFacts,
    PositionRiskFact,
    ReadSet,
)
from trader_domain.risk_inputs import HeldPosition, PoolBalance
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import ConfigKind, VenuePosition, VenueScope
from trader_domain.venues import InstrumentKey, VenueId, venue_of

if TYPE_CHECKING:
    from trader_domain.venue_models import VenueBalance

D = Decimal
NS = 1_000_000_000


class Facts:
    """The supplemental facts of one read: pools from its balances, and each open position
    with its isolated wallet (the reconciled account read's own field)."""

    def __init__(self, wallet: Decimal) -> None:
        self.wallet = wallet

    def facts(self, read: ReadSet) -> AccountProjectionFacts | None:
        pools: list[PoolBalance] = []
        positions: list[PositionRiskFact] = []
        for packet in read.segments:
            balances = packet.balances
            if balances is not None and balances.result.snapshot is not None:
                rows: tuple[VenueBalance, ...] = balances.result.snapshot
                pools.extend(
                    PoolBalance(
                        venue=packet.scope.segment,
                        asset=row.asset,
                        wallet_balance=row.wallet_balance,
                        margin_balance=row.wallet_balance,
                        available_balance=row.available_balance or row.wallet_balance,
                    )
                    for row in rows
                )
            held = packet.positions
            if held is None or held.result.snapshot is None:
                return None
            open_rows: tuple[VenuePosition, ...] = held.result.snapshot
            for row in open_rows:
                if not row.signed_quantity or row.entry_price is None or row.leverage is None:
                    continue
                positions.append(
                    PositionRiskFact(
                        packet.scope,
                        HeldPosition(
                            symbol=row.key.symbol,
                            venue=row.key.segment,
                            direction=PositionDirection.LONG
                            if row.signed_quantity > 0
                            else PositionDirection.SHORT,
                            quantity=abs(row.signed_quantity),
                            entry_price=row.entry_price,
                            liquidation_price=row.liquidation_price,
                            margin_type=MarginType.ISOLATED,
                            leverage=row.leverage,
                            isolated_wallet=self.wallet,
                            margin_asset=row.margin_asset,
                            stop_price=None,
                            trade_ref=None,
                        ),
                    )
                )
        return AccountProjectionFacts(
            book=read.book,
            venue_id=read.venue_id,
            observed_mono_ns=read.observed_mono_ns,
            as_of_utc_ns=read.as_of_utc_ns,
            lifetime=AccountLifetime.PROCESS_LOCAL,
            lifetime_source="simulation-account",
            pools=tuple(pools),
            positions=tuple(positions),
            working_entries=(),
        )


def projected(rig: ReconRig) -> None:
    rig.recon._projection = Facts(D(600))


def test_the_reconciled_account_is_served_and_goes_stale_after_its_age() -> None:
    rig = recon_rig()
    rig.local.trade_id = "trd_" + "0" * 26  # a journal trade id (the E12 rig's is a label)
    projected(rig)
    rig.full(boot=True)
    account = rig.account.account(RiskBook.SIMULATION, VenueId.BINANCE)
    assert account is not None, (
        rig.recon.incidents,
        rig.account.missing(RiskBook.SIMULATION, VenueId.BINANCE),
    )
    assert any(p.symbol == "BTCUSDT" and p.quantity == D("0.030") for p in account.positions)
    rig.advance_s(9)
    assert rig.account.account(RiskBook.SIMULATION, VenueId.BINANCE) is not None
    rig.advance_s(2)
    # older than recon.account_max_age_ms (10 s): CALC_FAILURE upstream, never an old account
    assert rig.account.account(RiskBook.SIMULATION, VenueId.BINANCE) is None
    rig.full()
    assert rig.account.account(RiskBook.SIMULATION, VenueId.BINANCE) is not None


def test_no_facts_or_no_read_is_no_account() -> None:
    clock = ManualClock(1_800_000_000_000_000_000, 5 * NS)
    reader = ReconAccountReader(clock=clock, max_age_ms=10_000)
    assert reader.account(RiskBook.LIVE, VenueId.BINANCE) is None
    assert reader.missing(RiskBook.LIVE, VenueId.BINANCE) == ("NO_RECONCILED_READ",)
    reader.update(RiskBook.LIVE, VenueId.BINANCE, AccountProjection(None, ("pools",)), 5 * NS)
    assert reader.account(RiskBook.LIVE, VenueId.BINANCE) is None
    assert reader.missing(RiskBook.LIVE, VenueId.BINANCE) == ("pools",)
    reader.update(RiskBook.LIVE, VenueId.BINANCE, AccountProjection(None, ("older",)), 4 * NS)
    assert reader.missing(RiskBook.LIVE, VenueId.BINANCE) == ("pools",)  # never an older one
    reader.forget(RiskBook.LIVE, VenueId.BINANCE)
    assert reader.age_ns(RiskBook.LIVE, VenueId.BINANCE) is None


def _v3_projection_inputs(
    fault: str = "valid",
) -> tuple[model.ReconLocalState, ReadSet, AccountProjectionFacts]:
    """Pure permitted read values; no native reader, account or approval is donated."""
    read = protected_read()
    packet = read.segments[0]
    assert packet.positions is not None
    assert packet.positions.result.snapshot is not None
    row = packet.positions.result.snapshot[0]
    public = VenuePosition.model_validate(
        {
            **row.model_dump(mode="python"),
            "key": row.key,
            "margin_type": MarginType.CROSSED if fault == "known-position" else MarginType.UNKNOWN,
            "leverage": 1 if fault == "known-leverage" else None,
        },
        strict=True,
    )
    config = native.config(
        ConfigKind.SYMBOL_CONFIG,
        leverage=None if fault == "missing-leverage" else 2,
        margin_type=MarginType.UNKNOWN if fault == "unknown-margin" else MarginType.ISOLATED,
        key=InstrumentKey(public.key.segment, "ETHUSDT") if fault == "other-key" else public.key,
    )
    config_rows = (
        () if fault == "missing" else (config, config) if fault == "duplicate" else (config,)
    )
    captured = comparison.capture(config_rows, packet.scope)
    if fault == "incomplete":
        captured = replace(captured, complete=False)
    packet = replace(
        packet,
        positions=comparison.capture((public,), packet.scope),
        configs=captured,
    )
    read = replace(read, segments=(packet, *read.segments[1:]))
    fact = projection_fact()
    if fault == "supplement":
        changed = HeldPosition.model_validate(
            {**fact.position.model_dump(mode="python"), "leverage": 3}, strict=True
        )
        fact = replace(fact, position=changed)
    return comparison.local(), read, projection(read, positions=(fact,))


def test_v3_projection_qualifies_absent_margin_only_from_same_read_symbol_config() -> None:
    local, read, facts = _v3_projection_inputs()
    verdicts = model.compare(local, read)
    result = model.build_account_state(local, read, facts, verdicts)
    assert result.account is not None
    assert result.account.positions[0].margin_type is MarginType.ISOLATED
    assert result.account.positions[0].leverage == 2
    assert result.account.positions[0].isolated_wallet == Decimal(25)
    assert result.account.reconciled is verdicts.consistent
    packet = read.segments[0]
    assert packet.positions is not None
    assert packet.positions.result.snapshot is not None
    assert packet.positions.result.snapshot[0].margin_type is MarginType.UNKNOWN
    assert packet.positions.result.snapshot[0].leverage is None


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "incomplete",
        "duplicate",
        "other-key",
        "unknown-margin",
        "missing-leverage",
        "known-leverage",
        "supplement",
    ],
)
def test_v3_projection_never_defaults_or_overrides_unqualified_config(fault: str) -> None:
    local, read, facts = _v3_projection_inputs(fault)
    verdicts = model.compare(local, read)
    with pytest.raises(ValueError, match="RECON_POSITION_FACT_MISMATCH"):
        model.build_account_state(local, read, facts, verdicts)


def test_v3_config_cannot_override_a_known_position_margin_mismatch() -> None:
    local, read, facts = _v3_projection_inputs("known-position")
    verdicts = model.compare(local, read)
    with pytest.raises(ValueError, match="RECON_POSITION_FACT_MISMATCH"):
        model.build_account_state(local, read, facts, verdicts)


def test_same_read_config_helper_cannot_borrow_a_row_from_a_different_read() -> None:
    _, read, _ = _v3_projection_inputs()
    packet = read.segments[0]
    assert packet.positions is not None
    assert packet.positions.result.snapshot is not None
    row = packet.positions.result.snapshot[0]
    assert model.same_read_position_config(read, row) == (MarginType.ISOLATED, 2)
    absent = replace(read, segments=read.segments[1:])
    with pytest.raises(ValueError, match="RECON_POSITION_FACT_MISMATCH"):
        model.same_read_position_config(absent, row)
    changed = VenuePosition.model_validate(
        {
            **row.model_dump(mode="python"),
            "key": row.key,
            "signed_quantity": row.signed_quantity + 1,
        },
        strict=True,
    )
    with pytest.raises(ValueError, match="RECON_POSITION_FACT_MISMATCH"):
        model.same_read_position_config(read, changed)


@pytest.mark.parametrize(
    "segment",
    [
        ContractVenue.COIN_M,
        ContractVenue.BYBIT_LINEAR,
        ContractVenue.OKX_SWAP,
        ContractVenue.KRAKEN_PF,
    ],
)
def test_v3_usdm_config_qualification_refuses_other_typed_margin_models(
    segment: ContractVenue,
) -> None:
    """Hostile MODEL input: a copied row is DATA, not a FULL/native read receipt."""
    _, read, _ = _v3_projection_inputs()
    packet = read.segments[0]
    assert packet.positions is not None
    assert packet.positions.result.snapshot is not None
    original = packet.positions.result.snapshot[0]
    scope = VenueScope(book=original.scope.book, venue_id=venue_of(segment), segment=segment)
    changed = VenuePosition.model_validate(
        {
            **original.model_dump(mode="python"),
            "scope": scope,
            "qty_unit": quantity_unit_of(segment),
            "key": InstrumentKey(segment, original.key.symbol),
        },
        strict=True,
    )
    with pytest.raises(ValueError, match=r"^RECON_POSITION_FACT_MISMATCH$"):
        model.same_read_position_config(read, changed)
    assert model.same_read_position_config(read, original) == (MarginType.ISOLATED, 2)


@pytest.mark.parametrize("segment", list(ContractVenue))
@pytest.mark.parametrize("unknown", [False, True])
def test_projection_margin_selection_keeps_known_models_and_does_not_default_unknown(
    segment: ContractVenue, unknown: bool
) -> None:
    """Private pure MODEL predicate only: no native provenance or read is created."""
    local, read, facts = _v3_projection_inputs()
    packet = read.segments[0]
    assert packet.positions is not None
    assert packet.positions.result.snapshot is not None
    original = packet.positions.result.snapshot[0]
    scope = VenueScope(book=original.scope.book, venue_id=venue_of(segment), segment=segment)
    key = InstrumentKey(segment, original.key.symbol)
    changed = VenuePosition.model_validate(
        {
            **original.model_dump(mode="python"),
            "scope": scope,
            "qty_unit": quantity_unit_of(segment),
            "key": key,
            "margin_type": MarginType.UNKNOWN if unknown else MarginType.ISOLATED,
            "leverage": None if unknown else 2,
        },
        strict=True,
    )
    fact = facts.positions[0]
    position = HeldPosition.model_validate(
        {**fact.position.model_dump(mode="python"), "venue": segment}, strict=True
    )
    changed_facts = replace(
        facts,
        venue_id=scope.venue_id,
        pools=tuple(
            PoolBalance.model_validate(
                {**pool.model_dump(mode="python"), "venue": segment}, strict=True
            )
            for pool in facts.pools
        ),
        positions=(replace(fact, scope=scope, position=position),),
    )
    if scope.venue_id is not read.venue_id:
        # A partial MODEL read, not a native FULL or an account permission grant.
        local = replace(local, venue_id=scope.venue_id)
        read = replace(
            read,
            venue_id=scope.venue_id,
            full=False,
            segments=(
                model.SegmentReads(scope=scope, positions=comparison.capture((changed,), scope)),
            ),
            sbox_sent_cids=frozenset(),
            modes=None,
            permissions=None,
        )
    projection = model._Projection(local, read, changed_facts, model.compare(local, read))
    if unknown and segment is not ContractVenue.USD_M:
        with pytest.raises(ValueError, match=r"^RECON_POSITION_FACT_MISMATCH$"):
            model._project_position(projection, scope, changed)
        assert projection.positions == []
    else:
        model._project_position(projection, scope, changed)
        assert len(projection.positions) == 1
        assert projection.positions[0].venue is segment
        assert projection.positions[0].margin_type is MarginType.ISOLATED
        assert projection.positions[0].leverage == 2
