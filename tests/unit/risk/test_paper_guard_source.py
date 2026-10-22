"""OS-common guard DTO, pure projection and native-authority refusal controls.

Direct profile/GR1 calls are mathematical inspection, never positive owner custody.
Genuine ACTIVE/lifecycle/race controls belong to the Linux native factory module.
"""

from dataclasses import fields, replace
from decimal import Decimal
from fractions import Fraction
from inspect import Parameter, signature
from types import MappingProxyType
from typing import Any, Final, cast

import pytest

from tests.unit.ctl.virtual_account_support import pending_world
from tests.unit.risk.input_support import make_position, make_reservation
from tests.unit.risk.test_paper_config_source import _risk_selection, _selection
from trader.risk import paper_config as config_custody
from trader.risk import paper_guard as guard
from trader.risk.memory_store import InvalidCommit
from trader.risk.virtual_account import _OwnedVirtual
from trader_domain.clock import ManualClock, SystemClock
from trader_domain.contract_family import ContractFamily
from trader_domain.guard_wire import BandToleranceRule, CanaryFacts, CeilingKey, GuardFacts
from trader_domain.risk_book import RiskScope
from trader_domain.risk_ceilings import paper_guard_snapshot
from trader_domain.risk_inputs import CanaryOtherVenues, CanarySource, GuardOrigin, GuardSource
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import content_hash
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationEvent,
    ReservationEventKind,
    ReservationSpec,
    mark_dispatched,
    reserve,
)
from trader_domain.venues import VenueId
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
