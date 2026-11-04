"""OS-common guard DTO, pure projection and native-authority refusal controls.

Direct profile/GR1 calls are mathematical inspection, never positive owner custody.
Genuine ACTIVE/lifecycle/race controls belong to the Linux native factory module.

The book's virtual leverage bound (``trader.risk.paper_leverage``, gap G1) is checked here over
port doubles; its native composition and its L0 consequences are in the Linux modules
tests/unit/ctl/test_risk_engine_wiring.py and test_paper_engine_end_to_end.py.
"""

from collections.abc import Mapping
from dataclasses import dataclass, fields, replace
from dataclasses import field as dataclass_field
from decimal import Decimal
from fractions import Fraction
from inspect import Parameter, signature
from types import MappingProxyType
from typing import Any, Final, cast

import pytest

from tests.unit.ctl.virtual_account_support import pending_world
from tests.unit.risk.fakes import FakeBracketReader, FixedClock
from tests.unit.risk.input_support import make_position, make_reservation
from tests.unit.risk.test_ceilings import _ceiling as quiet_ceiling
from tests.unit.risk.test_paper_config_source import _risk_selection, _selection
from trader.risk import paper_config as config_custody
from trader.risk import paper_guard as guard
from trader.risk.inputs import GuardSources, LeverageBoundSource, _read_bound
from trader.risk.memory_store import InvalidCommit
from trader.risk.paper_leverage import (
    LEVERAGE_MAX,
    MAINTENANCE_FLOOR,
    PaperLeverageBound,
    PaperLeverageUnavailable,
    virtual_m_eff,
)
from trader.risk.virtual_account import _OwnedVirtual
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import ManualClock, SystemClock
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.guard_wire import (
    BandToleranceRule,
    CanaryFacts,
    CeilingKey,
    CeilingView,
    GuardFacts,
)
from trader_domain.risk_book import RiskScope
from trader_domain.risk_ceilings import FenceLeverageCase, fence_leverage, paper_guard_snapshot
from trader_domain.risk_inputs import (
    BracketBasis,
    BracketSource,
    BracketTable,
    BracketTier,
    CanaryOtherVenues,
    CanarySource,
    GuardLeverageBound,
    GuardOrigin,
    GuardSource,
    synthetic_paper_table,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_ports import GuardUnavailable
from trader_domain.risk_records import content_hash
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationEvent,
    ReservationEventKind,
    ReservationSpec,
    mark_dispatched,
    reserve,
)
from trader_domain.venues import InstrumentKey, VenueId
from trader_domain.virtual_account import VirtualStaticPosition, build_flat_virtual_genesis

D = Decimal
DOMAIN: Final = "trader.paper.offline-ceiling-profile/v1"
BAD_GRAPH = (TypeError, ValueError, AttributeError)
FAMILY_TOKENS: Final = (
    (ContractFamily.CRYPTO_PERPETUAL, "CRYPTO_PERPETUAL"),
    (ContractFamily.QUARTERLY_DELIVERY, "QUARTERLY_DELIVERY"),
    (ContractFamily.TRADIFI_PERPETUAL, "TRADIFI_PERPETUAL"),
    (ContractFamily.COIN_M_PERPETUAL, "COIN_M_PERPETUAL"),
    (ContractFamily.COIN_M_DELIVERY, "COIN_M_DELIVERY"),
)


def _logical(profile: guard.PaperGuardProfile, book: RiskBook) -> dict[str, object]:
    """Independent complete DTO projection; this helper grants no source authority."""
    ceilings = profile.ceilings
    rule = ceilings.band_tol_bps
    assert type(rule) is BandToleranceRule
    tokens = dict(FAMILY_TOKENS)
    return {
        "domain": DOMAIN,
        "book": "PAPER" if book is RiskBook.PAPER else "SIMULATION",
        "venues": ("BINANCE",),
        "values": {
            "RISK_PER_TRADE": ceilings.values[CeilingKey.RISK_PER_TRADE],
            "DAILY_LOSS": ceilings.values[CeilingKey.DAILY_LOSS],
            "DRAWDOWN_FLATTEN": ceilings.values[CeilingKey.DRAWDOWN_FLATTEN],
            "DRAWDOWN_REST_S": ceilings.values[CeilingKey.DRAWDOWN_REST_S],
            "TOTAL_LOSS": ceilings.values[CeilingKey.TOTAL_LOSS],
            "LEVERAGE": ceilings.values[CeilingKey.LEVERAGE],
            "LIQ_BUFFER_MULT": ceilings.values[CeilingKey.LIQ_BUFFER_MULT],
            "FAST_DAILY_LOSS": ceilings.values[CeilingKey.FAST_DAILY_LOSS],
            "OPEN_POSITIONS": ceilings.values[CeilingKey.OPEN_POSITIONS],
            "MARGIN_MODE": "ISOLATED",
        },
        "liquidity": {
            "min_quote_volume_24h": ceilings.liquidity.min_quote_volume_24h,
            "max_notional_share_of_volume_24h": ceilings.liquidity.max_notional_share_of_volume_24h,
            "new_listing_cooldown_hours": ceilings.liquidity.new_listing_cooldown_hours,
            "max_spread_bps": {
                token: ceilings.liquidity.max_spread_bps[family] for family, token in FAMILY_TOKENS
            },
        },
        "max_slippage_bps": {
            token: ceilings.max_slippage_bps[family] for family, token in FAMILY_TOKENS
        },
        "allowed_families": tuple(tokens[family] for family in ceilings.allowed_families),
        "gap_budget_on": ceilings.gap_budget_on,
        "f_v": {"BINANCE": ceilings.f_v[VenueId.BINANCE]},
        "slippage_allowance": ceilings.slippage_allowance,
        "m_min": ceilings.m_min,
        "band_tol_bps": {"min_bps": rule.min_bps, "min_ticks": rule.min_ticks},
    }


def test_guard_records_have_required_original_fields_without_authority_defaults() -> None:
    kinds = (
        guard.PaperGuardCoordinate,
        guard.PaperGuardEvent,
        guard.PaperGuardProfile,
        guard.PaperGuardActivationPayload,
        guard.PaperGuardActivation,
        guard.PaperGuardClosure,
        guard.PaperGuardView,
        guard.PaperGuardInitialResult,
    )
    for kind in kinds:
        assert cast("Any", kind).__dataclass_params__.frozen
        assert all(item.default is Parameter.empty for item in signature(kind).parameters.values())
        assert "__dict__" not in vars(kind)
    assert tuple(item.name for item in fields(guard.PaperGuardProfile)) == (
        "ceilings",
        "steps",
        "canary",
        "canary_source",
        "canary_other_venues",
        "event",
        "hash_domain",
    )


def test_complete_hash_is_time_independent_scope_bound_and_order_sensitive_at_dto_level() -> None:
    selected = _risk_selection()
    first = guard._build_initial_profile(selected, RiskBook.PAPER, SystemClock())
    second = guard._build_initial_profile(selected, RiskBook.PAPER, SystemClock())
    simulation = guard._build_initial_profile(
        replace(selected, book=RiskBook.SIMULATION), RiskBook.SIMULATION, SystemClock()
    )
    assert first.ceilings.sha256 == second.ceilings.sha256
    assert simulation.ceilings.sha256 != first.ceilings.sha256
    assert simulation.ceilings.sha256 == content_hash(_logical(simulation, RiskBook.SIMULATION))
    # This is an untrusted DTO projection control, NOT a claim that native config
    # produces two orders: RiskLimitSet canonicalizes the actual configured tuple.
    reordered = replace(
        first,
        ceilings=replace(
            first.ceilings, allowed_families=tuple(reversed(first.ceilings.allowed_families))
        ),
    )
    assert set(reordered.ceilings.allowed_families) == set(first.ceilings.allowed_families)
    assert _logical(reordered, RiskBook.PAPER) != _logical(first, RiskBook.PAPER)
    assert content_hash(_logical(reordered, RiskBook.PAPER)) != first.ceilings.sha256


@pytest.mark.parametrize("unsupported", [RiskBook.LIVE, RiskBook.BACKTEST, "PAPER", None])
def test_direct_profile_refuses_unsupported_or_non_native_book(unsupported: Any) -> None:
    with pytest.raises((guard.PaperGuardUnavailable, *BAD_GRAPH)):
        guard._build_initial_profile(_risk_selection(), unsupported, SystemClock())


def test_manual_clock_cannot_be_relabelled_as_local_profile_creation_authority() -> None:
    with pytest.raises(guard.PaperGuardUnavailable):
        guard._build_initial_profile(
            _risk_selection(), RiskBook.PAPER, cast("SystemClock", ManualClock(1))
        )


def test_symbolic_band_and_legacy_scalar_have_same_unchanged_flat_gr1_arithmetic() -> None:
    profile = guard._build_initial_profile(_risk_selection(), RiskBook.PAPER, SystemClock())
    account = build_flat_virtual_genesis(
        book=RiskBook.PAPER, starting_equity_usd=D(10_000), as_of_utc_ns=123
    ).paper_account
    facts, origin = paper_guard_snapshot(
        account,
        profile.ceilings,
        profile.steps,
        profile.canary,
        canary_source=profile.canary_source,
        canary_other_venues=profile.canary_other_venues,
    )
    legacy, legacy_origin = paper_guard_snapshot(
        account,
        replace(profile.ceilings, band_tol_bps=D(5)),
        profile.steps,
        None,
        canary_source=CanarySource.UNAVAILABLE,
        canary_other_venues=None,
    )
    assert facts == legacy
    assert origin == legacy_origin
    assert origin.source is GuardSource.VIRTUAL_ACCOUNT
    assert facts.as_of_ns == account.as_of_ns == 123
    assert facts.facts_seq == account.facts_seq
    assert (facts.live_on, facts.open_count, facts.open_count_max) == (False, 0, 10)
    assert (facts.gap_exposure_usd, facts.headroom_total_usd, facts.headroom_fast_total_usd) == (
        D(0),
        D(4000),
        D(200),
    )
    venue = facts.venues[VenueId.BINANCE]
    assert (venue.headroom_daily_usd, venue.headroom_drawdown_usd) == (D(1000), D(1500))


def test_generic_pending_genesis_public_dto_and_hash_never_register_guard_authority() -> None:
    world = pending_world()
    assert world.repo.paper_guard(RiskBook.PAPER) is None
    profile = guard._build_initial_profile(_risk_selection(), RiskBook.PAPER, SystemClock())
    assert profile.ceilings.sha256 == content_hash(_logical(profile, RiskBook.PAPER))
    assert world.repo.paper_guard(RiskBook.PAPER) is None
    world.initialize()
    world.clock.forbid = True
    assert world.repo.paper_guard(RiskBook.PAPER) is None
    assert world.repo.paper_guard(RiskBook.LIVE) is None
    fixed = world.repo._paper_guards[RiskBook.PAPER]
    root = world.repo._capture_root()
    with pytest.raises(guard.PaperGuardUnavailable):
        fixed.capture()
    with pytest.raises(guard.PaperGuardUnavailable):
        fixed.snapshot()
    with pytest.raises(guard.PaperGuardUnavailable):
        fixed.facts()
    with pytest.raises(TypeError):
        guard.PaperGuardOwner(world.repo, RiskBook.PAPER)
    assert fixed.reload(object(), unknown=object()) is guard.PaperGuardReloadStatus.UNSUPPORTED
    assert world.repo._capture_root() is root
    with pytest.raises(InvalidCommit):
        world.repo.paper_guard(cast("RiskBook", "PAPER"))


def test_direct_guard_registration_rejects_fake_bound_graph_before_any_callback() -> None:
    world = pending_world()
    world.initialize()
    repository = world.repo
    base = repository._capture_root()
    virtual = base.books[RiskBook.PAPER].virtual
    assert isinstance(virtual, _OwnedVirtual)
    selected = _risk_selection()
    called: list[str] = []

    class FakeProducer:
        def __init__(self) -> None:
            self.invocation = object()
            self.terminal = object()
            self._binding: object | None = None
            self._guard_binding: object | None = None

        def validate(self) -> None:
            called.append("configuration")

        def validate_guard(self) -> None:
            called.append("guard")

    producer = FakeProducer()
    storage = vars(producer)
    links = (
        config_custody._NativeIdentityLink(
            storage=storage, name="invocation", expected=producer.invocation
        ),
        config_custody._NativeIdentityLink(
            storage=storage, name="terminal", expected=producer.terminal
        ),
    )
    storages = (
        config_custody._NativeStorage(
            owner=producer,
            kind=FakeProducer,
            descriptor=vars(FakeProducer)["__dict__"],
            storage=storage,
        ),
    )
    configuration = config_custody._NativePaperConfigLoad(
        composition=config_custody._NativeCompositionSeal(
            producer_type=FakeProducer,
            validate=vars(FakeProducer)["validate"],
            dict_descriptor=vars(FakeProducer)["__dict__"],
        ),
        producer=producer,
        invocation=producer.invocation,
        terminal=producer.terminal,
        loader_result=object(),
        genesis=virtual.receipt,
        selection=_selection(),
        risk_selection=selected,
        clock=repository._clock_controller._clock,
        validate=producer.validate,
        identity_links=links,
        identity_storages=storages,
    )
    producer._binding = configuration
    load = guard._NativePaperGuardLoad(
        composition=guard._NativeGuardCompositionSeal(
            producer_type=FakeProducer,
            validate=vars(FakeProducer)["validate_guard"],
            dict_descriptor=vars(FakeProducer)["__dict__"],
        ),
        producer=producer,
        invocation=producer.invocation,
        terminal=producer.terminal,
        configuration_load=configuration,
        configuration_activation=None,
        genesis=virtual.receipt,
        risk_selection=selected,
        profile=None,
        clock=repository._clock_controller._clock,
        validate=producer.validate_guard,
        identity_links=links,
        identity_storages=storages,
    )
    producer._guard_binding = load
    with pytest.raises((TypeError, guard.PaperGuardUnavailable)):
        repository._paper_guards[RiskBook.PAPER]._register_native(load)
    assert called == []
    assert repository._capture_root() is base
    assert repository.paper_guard(RiskBook.PAPER) is None
    assert repository.paper_configuration(RiskBook.PAPER) is None


def test_public_view_copy_detaches_coordinates_and_refuses_missing_original_slots() -> None:
    """Inspection-copy validity is separate from native owner registration."""
    original = guard.PaperGuardView(
        availability=guard.PaperGuardAvailability.UNAVAILABLE,
        reason=guard.PaperGuardUnavailableReason.NOT_ACTIVATED,
        coordinate=guard.PaperGuardCoordinate(book=RiskBook.PAPER, revision=0, audit_head="a" * 64),
        activation=None,
        closure=None,
    )
    copied = guard._copy_guard_view(original)
    assert copied == original
    assert copied is not original
    assert copied.coordinate is not original.coordinate
    object.__setattr__(copied.coordinate, "revision", 99)
    assert original.coordinate.revision == 0
    for field in fields(guard.PaperGuardView):
        incomplete = replace(original)
        object.__delattr__(incomplete, field.name)
        with pytest.raises(BAD_GRAPH):
            guard._copy_guard_view(incomplete)


@pytest.mark.parametrize(
    "kind",
    [
        config_custody._NativeIdentityLink,
        config_custody._NativeStorage,
        guard._NativeBinding,
        guard._PreparedAssociation,
    ],
    ids=("identity-link", "native-storage", "guard-binding", "guard-association"),
)
def test_private_diagnostic_metadata_repr_never_traverses_opaque_payload(
    kind: type[Any],
) -> None:
    """Opaque diagnostic records grant no registration or positive source authority."""
    called: list[str] = []

    class OpaquePayload:
        def __repr__(self) -> str:
            called.append("payload")
            raise RuntimeError("opaque payload repr must never run")

    opaque = OpaquePayload()
    original_fields = fields(kind)
    original_signature = signature(kind)
    original_slots = kind.__slots__
    original_descriptors = tuple(vars(kind)[item.name] for item in original_fields)
    values = {item.name: opaque for item in original_fields}
    metadata = kind(**values)
    duplicate = kind(**values)

    rendered = repr(metadata)

    # A bounded nominal diagnostic identifies its type without visiting a field
    # value, retained root, module dictionary or caller representation.
    assert len(rendered) < 512
    assert kind.__name__ in rendered
    assert called == []
    assert fields(kind) == original_fields
    assert signature(kind) == original_signature
    assert kind.__slots__ == original_slots
    assert all(
        vars(kind)[item.name] is descriptor
        for item, descriptor in zip(original_fields, original_descriptors, strict=True)
    )
    assert all(getattr(metadata, item.name) is opaque for item in original_fields)
    assert all(getattr(duplicate, item.name) is opaque for item in original_fields)
    assert metadata == duplicate
    assert metadata is not duplicate


# R11 C3: facts re-derived from the current root (OS-common pure controls)
# ---------------------------------------------------------------------------------------------


def _owned_root() -> tuple[Any, guard.PaperGuardProfile]:
    world = pending_world()
    world.initialize()
    profile = guard._build_initial_profile(_risk_selection(), RiskBook.PAPER, SystemClock())
    return world.repo._capture_root(), profile


def _derive(
    root: Any,
    profile: guard.PaperGuardProfile,
    now: int,
    static: tuple[VirtualStaticPosition, ...] = (),
    canary: Any = None,
    scope: Any = None,
    book: RiskBook = RiskBook.PAPER,
) -> tuple[GuardFacts, GuardOrigin]:
    return guard._derive_facts(root, book, profile, static, now, canary, scope)


def test_derivation_over_the_genesis_root_is_the_activation_snapshot() -> None:
    root, profile = _owned_root()
    genesis = root.books[RiskBook.PAPER].virtual.receipt.genesis
    expected = paper_guard_snapshot(
        genesis.paper_account,
        profile.ceilings,
        profile.steps,
        profile.canary,
        canary_source=profile.canary_source,
        canary_other_venues=profile.canary_other_venues,
    )
    derived = _derive(root, profile, genesis.as_of_utc_ns)
    assert derived == expected
    assert derived[1].canary_source is CanarySource.UNAVAILABLE
    assert not derived[0].venues[VenueId.BINANCE].canary.active
    later = _derive(root, profile, genesis.as_of_utc_ns + 5)
    assert later[0] == replace(expected[0], as_of_ns=genesis.as_of_utc_ns + 5)
    # The origin hash covers the account time, so facts cannot be relabelled to another moment.
    assert later[1].virtual_account_hash != expected[1].virtual_account_hash


def test_derivation_follows_the_root_ledger_and_refuses_an_unprojectable_one() -> None:
    root, profile = _owned_root()
    current = root.books[RiskBook.PAPER]
    created = current.virtual.receipt.genesis.as_of_utc_ns
    view = make_reservation()
    reserved = reserve(
        current.ledger, ReservationSpec(view, RiskScope.of_venue(VenueId.BINANCE))
    ).ledger
    moved = replace(
        root, books=MappingProxyType({RiskBook.PAPER: replace(current, ledger=reserved)})
    )
    facts, origin = _derive(moved, profile, created)
    original, original_origin = _derive(root, profile, created)
    assert (facts.facts_seq, original.facts_seq) == (1, 0)
    assert origin.virtual_account_hash != original_origin.virtual_account_hash
    binding = OrderBinding(view.book, view.key, view.trade_ref, "guard-client")
    sent = ReservationEvent(ReservationEventKind.DISPATCH, "send", binding, None, "a" * 64)
    dispatched = mark_dispatched(reserved, view.reservation_id, sent).ledger
    unprojectable = replace(
        root, books=MappingProxyType({RiskBook.PAPER: replace(current, ledger=dispatched)})
    )
    with pytest.raises(guard.PaperGuardUnavailable):
        _derive(unprojectable, profile, created)


def test_the_owner_static_book_reaches_the_derived_facts() -> None:
    """GR-1 oracle over the owner's own static book: uncovered, margin + 2 f_v N at risk."""
    row = VirtualStaticPosition(
        held=make_position(),
        contract_size=None,
        margin_usd_price=D(1),
        predicted_funding_rate=D(0),
        last_funding_rate=D(0),
    )
    world = pending_world(static=(row,))
    world.initialize()
    root = world.repo._capture_root()
    profile = guard._build_initial_profile(_risk_selection(), RiskBook.PAPER, SystemClock())
    virtual = root.books[RiskBook.PAPER].virtual
    assert type(virtual) is _OwnedVirtual
    created = virtual.receipt.genesis.as_of_utc_ns
    # The fixed guard owner detached the same book's configured static rows once.
    static = world.repo._paper_guards[RiskBook.PAPER]._static_positions
    assert static == (row,)
    facts, origin = _derive(root, profile, created, static)
    flat, flat_origin = _derive(root, profile, created)
    fee = Fraction(profile.ceilings.f_v[VenueId.BINANCE])
    loss = Fraction("1241.4") + 2 * fee * Fraction("0.030") * 82_760
    assert (facts.open_count, flat.open_count) == (1, 0)
    assert Fraction(facts.gap_exposure_usd) == loss
    assert flat.gap_exposure_usd == 0
    assert Fraction(flat.headroom_gap_usd) - Fraction(facts.headroom_gap_usd) == loss
    assert origin.virtual_account_hash != flat_origin.virtual_account_hash


def test_current_guard_time_comes_only_from_the_original_supported_clock() -> None:
    root, _profile = _owned_root()
    with pytest.raises(guard.PaperGuardUnavailable):
        guard._guard_now(root, cast("SystemClock", ManualClock(1)))
    # The root holds no usable offset for this host clock reading: no host fallback.
    with pytest.raises(guard.PaperGuardUnavailable):
        guard._guard_now(root, SystemClock())


_CANARY = CanaryFacts(
    active=True,
    evidence_venue=VenueId.BINANCE,
    risk_cap_fraction=D("0.25"),
    max_positions_per_venue=1,
)


@pytest.mark.parametrize("scope", [CanaryOtherVenues.PAUSE, None])
@pytest.mark.parametrize("kind", [MappingProxyType, dict])
def test_a_copied_canary_reaches_paper_facts_and_its_origin_exactly(
    scope: CanaryOtherVenues | None, kind: Any
) -> None:
    """P4:1766: PAPER copies only the canary block of the last safe-box facts."""
    root, profile = _owned_root()
    genesis = root.books[RiskBook.PAPER].virtual.receipt.genesis
    created = genesis.as_of_utc_ns
    canary = kind({VenueId.BINANCE: _CANARY})
    facts, origin = _derive(root, profile, created, canary=canary, scope=scope)
    expected = paper_guard_snapshot(
        genesis.paper_account,
        profile.ceilings,
        profile.steps,
        MappingProxyType({VenueId.BINANCE: _CANARY}),
        canary_source=CanarySource.SBOX_LAST,
        canary_other_venues=scope,
    )
    assert (facts, origin) == expected
    assert facts.venues[VenueId.BINANCE].canary == _CANARY
    assert (origin.canary_source, origin.canary_other_venues) == (CanarySource.SBOX_LAST, scope)
    flat, flat_origin = _derive(root, profile, created)
    # Only the canary block differs: the account facts and their hash are the same.
    assert replace(
        facts,
        venues={
            VenueId.BINANCE: replace(
                facts.venues[VenueId.BINANCE], canary=flat.venues[VenueId.BINANCE].canary
            )
        },
    ) == replace(flat, venues=dict(flat.venues))
    assert origin.virtual_account_hash == flat_origin.virtual_account_hash
    assert guard._declared_canary(facts, origin) == {VenueId.BINANCE: _CANARY}
    assert guard._declared_canary(flat, flat_origin) is None


_CANARY_ATTACKS: dict[str, tuple[object, object]] = {
    "scope-without-canary": (None, CanaryOtherVenues.PAUSE),
    "pairs": (((VenueId.BINANCE, _CANARY),), None),
    "raw-venue": ({"BINANCE": _CANARY}, None),
    "raw-block": ({VenueId.BINANCE: {"active": True, "max_positions_per_venue": 1}}, None),
    "raw-scope": ({VenueId.BINANCE: _CANARY}, "PAUSE"),
}


@pytest.mark.parametrize("attack", sorted(_CANARY_ATTACKS))
def test_a_copied_canary_is_an_exact_venue_map_with_its_exact_scope(attack: str) -> None:
    root, profile = _owned_root()
    created = root.books[RiskBook.PAPER].virtual.receipt.genesis.as_of_utc_ns
    canary, scope = _CANARY_ATTACKS[attack]
    with pytest.raises(guard.PaperGuardUnavailable):
        _derive(root, profile, created, canary=canary, scope=scope)


@pytest.mark.parametrize("book", [RiskBook.SIMULATION, RiskBook.BACKTEST, RiskBook.LIVE])
def test_only_paper_copies_the_safe_box_canary(book: RiskBook) -> None:
    _root, profile = _owned_root()
    canary = MappingProxyType({VenueId.BINANCE: _CANARY})
    with pytest.raises(ValueError, match="only PAPER"):
        guard._copied_canary(book, profile, canary, None)
    assert guard._copied_canary(book, profile, None, None) == (
        None,
        CanarySource.UNAVAILABLE,
        None,
    )


def test_a_declared_canary_source_other_than_the_safe_box_is_refused() -> None:
    root, profile = _owned_root()
    created = root.books[RiskBook.PAPER].virtual.receipt.genesis.as_of_utc_ns
    facts, origin = _derive(root, profile, created)
    twin = origin.model_copy(update={"canary_source": CanarySource.CIJ})
    with pytest.raises(guard.PaperGuardUnavailable):
        guard._declared_canary(facts, twin)


# --- the book's virtual leverage bound (R11 batch 3, gap G1) ------------------------------------

AT: Final = 1_791_619_200_000_000_000
"""The owned clock's reading the bound is stamped with."""
BTC: Final = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")


@dataclass
class _ViewOnly:
    """VirtualGuardSource whose ceiling view the bound reads; it never derives facts, and a None
    view raises GuardUnavailable as the PaperGuardOwner does when it is not ACTIVE."""

    view: object
    log: list[str] = dataclass_field(default_factory=list)

    def ceilings(self) -> CeilingView:
        self.log.append("view")
        if self.view is None:
            raise guard.PaperGuardUnavailable("the initial guard ceiling source is unavailable")
        return cast("CeilingView", self.view)

    def guard_snapshot(
        self,
        canary: Mapping[VenueId, CanaryFacts] | None,
        canary_other_venues: CanaryOtherVenues | None,
    ) -> tuple[GuardFacts, GuardOrigin]:
        del canary, canary_other_venues
        raise AssertionError("the leverage bound derives no guard facts")


@dataclass
class _LoggedBrackets:
    """BracketReader that logs its reads into a shared event log."""

    log: list[str]
    tables: tuple[BracketTable, ...]

    def bracket_tables(self, key: InstrumentKey) -> tuple[BracketTable, ...]:
        self.log.append("tables")
        return tuple(table for table in self.tables if table.key == key)


@dataclass
class _LoggedClock:
    """DecisionClock answering the given readings in order (the last one repeats); it logs each
    reading into a shared event log."""

    log: list[str]
    readings: tuple[int | None, ...]
    reads: int = 0

    def now_utc_ns(self) -> int | None:
        self.log.append("clock")
        value = self.readings[min(self.reads, len(self.readings) - 1)]
        self.reads += 1
        return value


@dataclass
class _ChangingView:
    """VirtualGuardSource answering the given ceiling views in order, one per read (None: the
    guard has become unavailable); it logs each read into a shared event log."""

    views: tuple[CeilingView | None, ...]
    log: list[str]
    reads: int = 0

    def ceilings(self) -> CeilingView:
        self.log.append("view")
        view = self.views[self.reads]
        self.reads += 1
        if view is None:
            raise guard.PaperGuardUnavailable("the initial guard ceiling source is unavailable")
        return view

    def guard_snapshot(
        self,
        canary: Mapping[VenueId, CanaryFacts] | None,
        canary_other_venues: CanaryOtherVenues | None,
    ) -> tuple[GuardFacts, GuardOrigin]:
        del canary, canary_other_venues
        raise AssertionError("the leverage bound derives no guard facts")


@dataclass
class _AnyTables:
    """BracketReader answering the same tables whatever instrument it is asked."""

    tables: tuple[BracketTable, ...]

    def bracket_tables(self, key: InstrumentKey) -> tuple[BracketTable, ...]:
        del key
        return self.tables


def _synthetic(key: InstrumentKey, family: ContractFamily) -> BracketTable:
    table = synthetic_paper_table(key, family)
    assert table is not None
    return table


def _signed(key: InstrumentKey, *rates: str) -> BracketTable:
    """A native (SIGNED_READ) notional table of one 1,000,000-wide tier per rate."""
    return BracketTable(
        symbol=key.symbol,
        venue=key.segment,
        source=BracketSource.SIGNED_READ,
        basis=BracketBasis.NOTIONAL,
        tiers=tuple(
            BracketTier(
                floor=D(1_000_000 * index),
                cap=D(1_000_000 * (index + 1)),
                maint_margin_ratio=D(rate),
                cum=D(0),
                max_leverage=20,
            )
            for index, rate in enumerate(rates)
        ),
        as_of_utc_ns=AT - 1,
    )


def _source(
    view: CeilingView | None = None,
    tables: tuple[BracketTable, ...] = (),
    book: RiskBook = RiskBook.PAPER,
) -> PaperLeverageBound:
    return PaperLeverageBound(
        book,
        guard=_ViewOnly(quiet_ceiling() if view is None else view),
        brackets=FakeBracketReader(tables),
        clock=FixedClock((AT,)),
    )


def _with_leverage(ceiling: str) -> CeilingView:
    view = quiet_ceiling()
    return replace(view, values=MappingProxyType({**view.values, CeilingKey.LEVERAGE: D(ceiling)}))


FAMILY_TABLES: Final = (
    (BTC, ContractFamily.CRYPTO_PERPETUAL, D("0.050")),
    (
        InstrumentKey(ContractVenue.USD_M, "BTCUSDT_261225"),
        ContractFamily.QUARTERLY_DELIVERY,
        D("0.050"),
    ),
    (InstrumentKey(ContractVenue.USD_M, "XAUUSDT"), ContractFamily.TRADIFI_PERPETUAL, D("0.100")),
    (
        InstrumentKey(ContractVenue.COIN_M, "BTCUSD_PERP"),
        ContractFamily.COIN_M_PERPETUAL,
        D("0.010"),
    ),
    (
        InstrumentKey(ContractVenue.COIN_M, "BTCUSD_261225"),
        ContractFamily.COIN_M_DELIVERY,
        D("0.010"),
    ),
)
"""Each synthetic paper family and the highest maintenance rate of its table, stated."""


@pytest.mark.parametrize(
    ("key", "family", "highest"), FAMILY_TABLES, ids=[row[1].value for row in FAMILY_TABLES]
)
@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION, RiskBook.BACKTEST])
def test_the_virtual_bound_answers_for_the_worst_order_of_the_table_l0_sizes_on(
    key: InstrumentKey, family: ContractFamily, highest: Decimal, book: RiskBook
) -> None:
    """m_eff is the table's HIGHEST maintenance rate (Binance has no fee in its line), the cited
    sha256 is that of the synthetic table L0 sizes on (both L0's and the verifier's hash), L_max
    is the order-free part of G7 (the LEVERAGE ceiling 50) and the time is one owned reading."""
    table = _synthetic(key, family)
    source = _source(tables=(table,), book=book)
    bound = source.leverage_bound(key)
    assert type(bound) is GuardLeverageBound
    assert bound.key == key
    assert bound.m_eff == highest
    assert bound.bracket_sha256 == content_hash(table) == canonical_sha256(table.model_dump())
    assert bound.max_leverage == 50
    assert bound.as_of_utc_ns == AT
    assert isinstance(source, LeverageBoundSource)


@pytest.mark.parametrize("distance", ["0.002", "0.01", "0.05", "0.11", "0.12", "0.2"])
def test_no_order_of_the_table_gets_a_looser_g7_line_than_the_safe_box_would_draw(
    distance: str,
) -> None:
    """The safe box answers one order with the rate of ITS tier (si-design G7). Whatever tier an
    order of the table lands in, the line L0 draws with the virtual m_eff is at or below the
    line drawn with that tier's own m_eff, and equal for the top tier (the bound is tight)."""
    table = _synthetic(BTC, ContractFamily.CRYPTO_PERPETUAL)
    bound = _source(tables=(table,)).leverage_bound(BTC)
    price = D(100)
    stop = price * (1 - D(distance))

    def line(m_eff: Decimal) -> int:
        case = FenceLeverageCase(
            entry_price=price,
            declared_stop=stop,
            buffer_beyond_stop=D(3),
            m_eff=m_eff,
            guard_l_max=50,
            ceiling_l_max=50,
            target_leverage=1,
        )
        return fence_leverage(case).max_leverage

    safe_box = [line(max(D("0.005"), tier.maint_margin_ratio)) for tier in table.tiers]
    assert all(bound.m_eff >= tier.maint_margin_ratio for tier in table.tiers)
    assert all(line(bound.m_eff) <= each for each in safe_box)
    assert line(bound.m_eff) == safe_box[-1]


def test_the_virtual_m_eff_is_floored_at_the_view_minimum_and_the_guard_minimum() -> None:
    """max(m_min, 0.005, highest rate + c_v): a table below both floors takes the higher one."""
    low = _signed(BTC, "0.002", "0.003")
    view = quiet_ceiling()
    assert view.m_min == MAINTENANCE_FLOOR == D("0.005")
    assert virtual_m_eff(low, view, VenueId.BINANCE) == D("0.005")
    assert virtual_m_eff(low, replace(view, m_min=D("0.004")), VenueId.BINANCE) == D("0.005")
    assert virtual_m_eff(low, replace(view, m_min=D("0.02")), VenueId.BINANCE) == D("0.02")
    coin = _synthetic(FAMILY_TABLES[3][0], ContractFamily.COIN_M_PERPETUAL)
    assert virtual_m_eff(coin, replace(view, m_min=D("0.02")), VenueId.BINANCE) == D("0.02")
    raised = _source(view=replace(view, m_min=D("0.02")), tables=(low,))
    assert raised.leverage_bound(BTC).m_eff == D("0.02")


def test_okx_adds_its_taker_fee_ceiling_and_a_view_without_it_has_no_bound() -> None:
    """c_v is the view's f_v on OKX (its liquidation line includes the close fee) and 0 on
    Binance and Bybit, whatever their f_v; OKX without its constant is unknown."""
    view = replace(quiet_ceiling(), f_v=MappingProxyType({venue: D(".0007") for venue in VenueId}))
    okx = InstrumentKey(ContractVenue.OKX_SWAP, "BTCUSDT")
    table = _synthetic(okx, ContractFamily.CRYPTO_PERPETUAL)
    assert _source(view=view, tables=(table,)).leverage_bound(okx).m_eff == D("0.0507")
    for segment in (ContractVenue.USD_M, ContractVenue.BYBIT_LINEAR):
        key = InstrumentKey(segment, "BTCUSDT")
        source = _source(view=view, tables=(_synthetic(key, ContractFamily.CRYPTO_PERPETUAL),))
        assert source.leverage_bound(key).m_eff == D("0.050")
    binance_only = replace(view, f_v=MappingProxyType({VenueId.BINANCE: D(".0006")}))
    with pytest.raises(PaperLeverageUnavailable, match="fee constant"):
        _source(view=binance_only, tables=(table,)).leverage_bound(okx)
    # the floors bound the rate WITH its fee, max(m_min, .005, rate + c_v), as G7 states it
    assert virtual_m_eff(_signed(okx, "0.002", "0.003"), view, VenueId.OKX) == D("0.005")
    assert virtual_m_eff(_signed(okx, "0.002", "0.0045"), view, VenueId.OKX) == D("0.0052")


@pytest.mark.parametrize(
    ("ceiling", "expected"),
    [("5", 5), ("7.9", 7), ("50", 50), ("80", LEVERAGE_MAX), ("1", 1)],
    ids=["five", "fraction-floored", "fifty", "above-fifty", "one"],
)
def test_the_bound_caps_leverage_at_the_order_free_part_of_g7(ceiling: str, expected: int) -> None:
    """L_max without the order: min(the LEVERAGE ceiling, 50); L0 draws the distance line."""
    table = _synthetic(BTC, ContractFamily.CRYPTO_PERPETUAL)
    bound = _source(view=_with_leverage(ceiling), tables=(table,)).leverage_bound(BTC)
    assert bound.max_leverage == expected


@pytest.mark.parametrize("ceiling", ["0.5", "0", "NaN"])
def test_a_leverage_ceiling_below_one_admits_no_bound(ceiling: str) -> None:
    table = _synthetic(BTC, ContractFamily.CRYPTO_PERPETUAL)
    with pytest.raises(PaperLeverageUnavailable, match="LEVERAGE ceiling"):
        _source(view=_with_leverage(ceiling), tables=(table,)).leverage_bound(BTC)


def test_the_bound_cites_the_table_the_book_sizes_on() -> None:
    """With a native table besides the synthetic one, the book's choice (best_bracket_table:
    the native one) and its rates are cited, in either reader order."""
    synthetic = _synthetic(BTC, ContractFamily.CRYPTO_PERPETUAL)
    native = _signed(BTC, "0.004", "0.025")
    for tables in ((synthetic, native), (native, synthetic)):
        bound = _source(tables=tables).leverage_bound(BTC)
        assert bound.bracket_sha256 == content_hash(native)
        assert bound.m_eff == D("0.025")


UNKNOWN_SOURCES: Final[dict[str, dict[str, Any]]] = {
    "no-view": {"view": None, "why": "ceiling source is unavailable"},
    "not-a-view": {"view": object(), "why": "no ceiling view"},
    "no-table": {"tables": (), "why": "no admissible bracket table"},
    "another-instrument": {"tables": ("ETH",), "why": "no admissible bracket table"},
    "two-instruments": {"tables": ("BTC", "ETH"), "why": "several instruments"},
    "no-owned-time": {"reading": None, "why": "no owned exchange-corrected time"},
    "negative-time": {"reading": -1, "why": "no owned exchange-corrected time"},
    "time-beyond-int64": {"reading": 2**63, "why": "out of its range"},
}
"""Each missing operand of the bound and the reason it is refused with."""


@pytest.mark.parametrize("case", sorted(UNKNOWN_SOURCES))
def test_an_underivable_bound_is_unknown_to_the_collector(case: str) -> None:
    """Every missing operand raises GuardUnavailable (never a default): C5 reads it as no bound
    (``_read_bound`` None), so L0 closes the entry it would serve."""
    eth = InstrumentKey(ContractVenue.USD_M, "ETHUSDT")
    tables = {
        "BTC": _synthetic(BTC, ContractFamily.CRYPTO_PERPETUAL),
        "ETH": _synthetic(eth, ContractFamily.CRYPTO_PERPETUAL),
    }
    given = UNKNOWN_SOURCES[case]
    source = PaperLeverageBound(
        RiskBook.PAPER,
        guard=_ViewOnly(given.get("view", quiet_ceiling())),
        brackets=_AnyTables(tuple(tables[name] for name in given.get("tables", ("BTC",)))),
        clock=FixedClock((given.get("reading", AT),)),
    )
    with pytest.raises(GuardUnavailable, match=given["why"]):
        source.leverage_bound(BTC)
    assert _read_bound(source, BTC) is None
    good = _source(tables=(tables["BTC"],))
    assert _read_bound(good, BTC) == good.leverage_bound(BTC)


def test_the_bound_is_stamped_by_one_owned_reading_after_its_operands() -> None:
    """The view and the table are read first, then the owned clock once: the collector reads
    the bound before it pins its moment and judges this stamp there (C5 ``judge_leverage``)."""
    log: list[str] = []
    table = _synthetic(BTC, ContractFamily.CRYPTO_PERPETUAL)
    source = PaperLeverageBound(
        RiskBook.SIMULATION,
        guard=_ViewOnly(quiet_ceiling(), log),
        brackets=_LoggedBrackets(log, (table,)),
        clock=_LoggedClock(log, (AT + 7,)),
    )
    assert source.leverage_bound(BTC).as_of_utc_ns == AT + 7
    assert log == ["view", "tables", "clock"]


def test_one_bound_answers_each_read_afresh() -> None:
    """One engine serves many decisions with ONE bound, so every read takes the guard's view,
    the table and the owned clock anew: a later reading stamps the later answer (else a bound
    older than ``risk.guard.facts_max_age_ms`` would close every later entry), a lowered
    LEVERAGE ceiling and a raised m_min reach the next answer, and a guard that has become
    unavailable leaves the next read with no bound."""
    log: list[str] = []
    table = _synthetic(BTC, ContractFamily.CRYPTO_PERPETUAL)
    later = AT + 5_000_000_000
    raised = replace(quiet_ceiling(), m_min=D("0.07"))
    source = PaperLeverageBound(
        RiskBook.PAPER,
        guard=_ChangingView((quiet_ceiling(), _with_leverage("5"), raised, None), log),
        brackets=_LoggedBrackets(log, (table,)),
        clock=_LoggedClock(log, (AT, later, later + 1)),
    )
    first = source.leverage_bound(BTC)
    assert (first.as_of_utc_ns, first.max_leverage, first.m_eff) == (AT, 50, D("0.050"))
    second = source.leverage_bound(BTC)
    assert (second.as_of_utc_ns, second.max_leverage, second.m_eff) == (later, 5, D("0.050"))
    third = source.leverage_bound(BTC)
    assert (third.as_of_utc_ns, third.max_leverage, third.m_eff) == (later + 1, 50, D("0.07"))
    assert log == ["view", "tables", "clock"] * 3
    assert _read_bound(source, BTC) is None
    assert log == ["view", "tables", "clock"] * 3 + ["view"]


def test_the_bound_serves_one_non_live_book_through_its_ports() -> None:
    """LIVE takes the safe box's bound only (SI9); every slot must serve its port; the
    GuardSources slot of a virtual book accepts the bound."""
    table = _synthetic(BTC, ContractFamily.CRYPTO_PERPETUAL)
    ports: dict[str, Any] = {
        "guard": _ViewOnly(quiet_ceiling()),
        "brackets": FakeBracketReader((table,)),
        "clock": FixedClock((AT,)),
    }
    with pytest.raises(TypeError, match="non-LIVE"):
        PaperLeverageBound(RiskBook.LIVE, **ports)
    with pytest.raises(TypeError, match="non-LIVE"):
        PaperLeverageBound("PAPER", **ports)  # type: ignore[arg-type]
    for name in ports:
        with pytest.raises(TypeError, match="virtual guard"):
            PaperLeverageBound(RiskBook.PAPER, **{**ports, name: object()})
    source = PaperLeverageBound(RiskBook.PAPER, **ports)
    with pytest.raises(TypeError, match="InstrumentKey"):
        source.leverage_bound("USD_M:BTCUSDT")  # type: ignore[arg-type]
    sources = GuardSources(virtual_leverage={RiskBook.PAPER: source})
    assert dict(sources.virtual_leverage or {}) == {RiskBook.PAPER: source}
