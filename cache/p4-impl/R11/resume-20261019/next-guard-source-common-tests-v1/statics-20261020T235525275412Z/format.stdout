"""OS-common guard DTO, pure projection and native-authority refusal controls.

Direct profile/GR1 calls are mathematical inspection, never positive owner custody.
Genuine ACTIVE/lifecycle/race controls belong to the Linux native factory module.
"""

from dataclasses import fields, replace
from decimal import Decimal
from inspect import Parameter, signature
from typing import Any, Final, cast

import pytest

from tests.unit.ctl.virtual_account_support import pending_world
from tests.unit.risk.test_paper_config_source import _risk_selection, _selection
from trader.risk import paper_config as config_custody
from trader.risk import paper_guard as guard
from trader.risk.memory_store import InvalidCommit
from trader.risk.virtual_account import _OwnedVirtual
from trader_domain.clock import ManualClock, SystemClock
from trader_domain.contract_family import ContractFamily
from trader_domain.guard_wire import BandToleranceRule, CeilingKey, MarginMode
from trader_domain.risk_ceilings import paper_guard_snapshot
from trader_domain.risk_inputs import CanarySource, GuardSource
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import content_hash
from trader_domain.venues import VenueId
from trader_domain.virtual_account import build_flat_virtual_genesis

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


def test_actual_direct_profile_has_complete_offline_policy_and_local_event_not_genesis_time() -> (
    None
):
    selection = _risk_selection()
    profile = guard._build_initial_profile(selection, RiskBook.PAPER, SystemClock())
    ceilings = profile.ceilings
    assert ceilings.values == {
        CeilingKey.RISK_PER_TRADE: D(".10"),
        CeilingKey.DAILY_LOSS: D(".20"),
        CeilingKey.DRAWDOWN_FLATTEN: D(".25"),
        CeilingKey.DRAWDOWN_REST_S: D(86400),
        CeilingKey.TOTAL_LOSS: D(".40"),
        CeilingKey.LEVERAGE: D(50),
        CeilingKey.LIQ_BUFFER_MULT: D(3),
        CeilingKey.FAST_DAILY_LOSS: D(".10"),
        CeilingKey.OPEN_POSITIONS: D(10),
        CeilingKey.MARGIN_MODE: MarginMode.ISOLATED,
    }
    configured = selection.configured_limits
    assert ceilings.liquidity.min_quote_volume_24h == configured.min_quote_volume_24h
    assert (
        ceilings.liquidity.max_notional_share_of_volume_24h
        == configured.max_notional_share_of_volume_24h
    )
    assert ceilings.liquidity.new_listing_cooldown_hours == configured.new_listing_cooldown_hours
    assert ceilings.liquidity.max_spread_bps == {
        entry.family: entry.max_spread_bps for entry in configured.families
    }
    assert ceilings.allowed_families == configured.allowed_families
    assert ceilings.max_slippage_bps == dict(
        zip((family for family, _ in FAMILY_TOKENS), map(D, (15, 25, 30, 20, 20)), strict=True)
    )
    assert ceilings.f_v == {VenueId.BINANCE: D(".0006")}
    assert (ceilings.gap_budget_on, ceilings.slippage_allowance, ceilings.m_min) == (
        True,
        D(".002"),
        D(".005"),
    )
    assert ceilings.band_tol_bps == BandToleranceRule(min_bps=D(5), min_ticks=2)
    assert (ceilings.version, profile.hash_domain) == (1, DOMAIN)
    assert ceilings.sha256 == content_hash(_logical(profile, RiskBook.PAPER))
    assert profile.event.basis == "HOST_UTC_LOCAL_PROFILE_CREATION"
    assert all(
        type(value) is int
        for value in (
            profile.event.monotonic_before_ns,
            profile.event.host_utc_ns,
            profile.event.monotonic_after_ns,
        )
    )
    assert profile.event.monotonic_before_ns <= profile.event.monotonic_after_ns
    assert ceilings.as_of_ns == profile.event.host_utc_ns
    assert profile.steps.venues[VenueId.BINANCE].risk_per_trade == D(".005")
    assert profile.steps.venues[VenueId.BINANCE].daily_loss == D(".10")
    assert profile.steps.venues[VenueId.BINANCE].drawdown == D(".15")
    assert profile.steps.venues[VenueId.BINANCE].last_up_ns is None
    assert (profile.steps.fast.fast, profile.steps.fast.last_up_ns) == (D(".02"), None)
    assert profile.steps.pending[VenueId.BINANCE].daily is None
    assert profile.steps.pending[VenueId.BINANCE].drawdown is None
    assert profile.steps.b3[VenueId.BINANCE].daily_loss == D(".10")
    assert profile.steps.b3[VenueId.BINANCE].drawdown == D(".15")
    assert (profile.canary, profile.canary_source, profile.canary_other_venues) == (
        None,
        CanarySource.UNAVAILABLE,
        None,
    )
    with pytest.raises(TypeError):
        cast("Any", ceilings.values)[CeilingKey.LEVERAGE] = D(1)
    object.__setattr__(ceilings.liquidity, "min_quote_volume_24h", D(1))
    assert configured.min_quote_volume_24h != D(1)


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
