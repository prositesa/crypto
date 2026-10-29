"""Actual Linux native-source controls for the initial owned offline guard.

No fake loader, clock observation or DTO grants positive producer authority.
"""

import asyncio
import dataclasses
import inspect
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from decimal import Decimal
from types import FrameType, FunctionType
from typing import Any, Literal

import pytest

import trader_domain.guard_wire as wire
import trader_domain.risk_ceilings as gr1
from tests.contract.stream.fakes import FakeStreamTransport
from tests.unit.binance_read.scripted import ScriptedTransport
from tests.unit.config.support import HUMAN, row, valid_bootstrap
from tests.unit.ctl import test_paper_config_wiring as prior
from tests.unit.ctl.virtual_account_support import GenesisClock
from tests.unit.marketdata.candlekit import make_history_settings
from tests.unit.marketdata.hubkit import ORIGINS, FixedJitter, RecordingSink
from tests.unit.marketdata.support import make_policy, make_settings
from trader.adapters.binance import BinanceReadSettings
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.adapters.binance.stream_names import BinanceStreamCatalog
from trader.admin.ctl import virtual_account as native
from trader.admin.ctl.clock_service import BinanceClockBundle
from trader.admin.ctl.market_real_wiring import AsyncioWaiter
from trader.admin.ctl.market_source import BinanceMarketSource, build_binance_market_source
from trader.config import keys
from trader.config.settings import build_settings
from trader.marketdata.session import HubConfig, HubParts, MarketHub
from trader.risk import paper_guard as guard
from trader.risk.paper_config import PaperConfigurationUnavailable
from trader.risk.virtual_account import _OwnedVirtual
from trader_domain.clock import SystemClock
from trader_domain.contract_family import ContractFamily
from trader_domain.market_source import MarketSeriesSource
from trader_domain.paper_config import PaperConfigAvailability, PaperConfigCloseReason
from trader_domain.risk_inputs import CanarySource, GuardOrigin, GuardSource
from trader_domain.risk_inputs import _Input as _GuardInput
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_limits import RiskLimitSet
from trader_domain.risk_records import content_hash
from trader_domain.venues import VenueId

D = Decimal
observed_bundles = prior.observed_bundles


@contextmanager
def _on_return(
    function: Callable[..., Any], callback: Callable[[FrameType, Any], None]
) -> Iterator[None]:
    """Use the original function's real return, without replacing its dispatch identity."""
    assert isinstance(function, FunctionType)
    original_code = function.__code__
    previous = sys.getprofile()

    def observe(
        frame: FrameType,
        event: Literal["call", "return", "c_call", "c_return", "c_exception"],
        argument: Any,
    ) -> None:
        if event == "return" and frame.f_code is original_code:
            callback(frame, argument)
        if previous is not None:
            previous(frame, event, argument)

    sys.setprofile(observe)
    try:
        yield
    finally:
        sys.setprofile(previous)


def _owner(runtime: native.VirtualAccountRuntime) -> guard.PaperGuardOwner:
    owner = runtime.guard
    assert owner is not None
    return owner


def _logical_hash(profile: guard.PaperGuardProfile, book: RiskBook) -> str:
    """An independent complete public-value projection of the declared local hash schema."""
    view = profile.ceilings
    band = view.band_tol_bps
    assert isinstance(band, wire.BandToleranceRule)
    return content_hash(
        {
            "domain": "trader.paper.offline-ceiling-profile/v1",
            "book": book.value,
            "venues": ("BINANCE",),
            "values": {
                key.value: value.value if isinstance(value, wire.MarginMode) else value
                for key, value in view.values.items()
            },
            "liquidity": {
                "min_quote_volume_24h": view.liquidity.min_quote_volume_24h,
                "max_notional_share_of_volume_24h": view.liquidity.max_notional_share_of_volume_24h,
                "new_listing_cooldown_hours": view.liquidity.new_listing_cooldown_hours,
                "max_spread_bps": {
                    key.value: value for key, value in view.liquidity.max_spread_bps.items()
                },
            },
            "max_slippage_bps": {key.value: value for key, value in view.max_slippage_bps.items()},
            "allowed_families": tuple(value.value for value in view.allowed_families),
            "gap_budget_on": view.gap_budget_on,
            "f_v": {key.value: value for key, value in view.f_v.items()},
            "slippage_allowance": view.slippage_allowance,
            "m_min": view.m_min,
            "band_tol_bps": {
                "min_bps": band.min_bps,
                "min_ticks": band.min_ticks,
            },
        }
    )


def _assert_profile_contract(
    profile: guard.PaperGuardProfile, selected: RiskLimitSet, book: RiskBook
) -> None:
    ceilings, steps = profile.ceilings, profile.steps
    assert ceilings.values == {
        wire.CeilingKey.RISK_PER_TRADE: D(".10"),
        wire.CeilingKey.DAILY_LOSS: D(".20"),
        wire.CeilingKey.DRAWDOWN_FLATTEN: D(".25"),
        wire.CeilingKey.DRAWDOWN_REST_S: D(86400),
        wire.CeilingKey.TOTAL_LOSS: D(".40"),
        wire.CeilingKey.LEVERAGE: D(50),
        wire.CeilingKey.LIQ_BUFFER_MULT: D(3),
        wire.CeilingKey.FAST_DAILY_LOSS: D(".10"),
        wire.CeilingKey.OPEN_POSITIONS: D(10),
        wire.CeilingKey.MARGIN_MODE: wire.MarginMode.ISOLATED,
    }
    assert selected.max_risk_per_trade_fraction == D(".005")
    assert selected.daily_loss_fraction == D(".02")
    assert selected.max_leverage == 5
    assert selected.max_open_positions == 6
    assert ceilings.liquidity.min_quote_volume_24h == selected.min_quote_volume_24h
    assert (
        ceilings.liquidity.max_notional_share_of_volume_24h
        == selected.max_notional_share_of_volume_24h
    )
    assert ceilings.liquidity.new_listing_cooldown_hours == selected.new_listing_cooldown_hours
    assert ceilings.liquidity.max_spread_bps == {
        item.family: item.max_spread_bps for item in selected.families
    }
    assert ceilings.allowed_families == selected.allowed_families
    assert ceilings.max_slippage_bps == {
        ContractFamily.CRYPTO_PERPETUAL: D(15),
        ContractFamily.QUARTERLY_DELIVERY: D(25),
        ContractFamily.TRADIFI_PERPETUAL: D(30),
        ContractFamily.COIN_M_PERPETUAL: D(20),
        ContractFamily.COIN_M_DELIVERY: D(20),
    }
    assert ceilings.f_v == {VenueId.BINANCE: D(".0006")}
    assert (ceilings.slippage_allowance, ceilings.m_min, ceilings.gap_budget_on) == (
        D(".002"),
        D(".005"),
        True,
    )
    assert type(ceilings.band_tol_bps) is wire.BandToleranceRule
    assert (ceilings.band_tol_bps.min_bps, ceilings.band_tol_bps.min_ticks) == (D(5), 2)
    assert (ceilings.version, profile.hash_domain) == (1, "trader.paper.offline-ceiling-profile/v1")
    assert ceilings.sha256 == _logical_hash(profile, book)
    event = profile.event
    assert event.basis == "HOST_UTC_LOCAL_PROFILE_CREATION"
    assert 0 <= event.monotonic_before_ns <= event.monotonic_after_ns
    assert ceilings.as_of_ns == event.host_utc_ns > 0
    assert profile.canary is None
    assert profile.canary_other_venues is None
    assert profile.canary_source is CanarySource.UNAVAILABLE
    step = steps.venues[VenueId.BINANCE]
    assert (step.risk_per_trade, step.daily_loss, step.drawdown, step.last_up_ns) == (
        D(".005"),
        D(".10"),
        D(".15"),
        None,
    )
    assert (steps.fast.fast, steps.fast.last_up_ns) == (D(".02"), None)
    assert (steps.pending[VenueId.BINANCE].daily, steps.pending[VenueId.BINANCE].drawdown) == (
        None,
        None,
    )
    assert (steps.b3[VenueId.BINANCE].daily_loss, steps.b3[VenueId.BINANCE].drawdown) == (
        D(".10"),
        D(".15"),
    )


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION])
def test_actual_native_guard_keeps_distinct_caps_steps_config_and_account_time(
    book: RiskBook,
) -> None:
    args, transport = prior._args(book=book)
    runtime = asyncio.run(native.build_virtual_account_runtime(**args))
    owner = _owner(runtime)
    current = owner.capture()
    assert current.availability is guard.PaperGuardAvailability.ACTIVE
    assert current.reason is None
    assert current.closure is None
    activation = current.activation
    assert activation is not None
    payload, profile = activation.payload, activation.payload.profile
    ceilings, facts = profile.ceilings, payload.facts
    _assert_profile_contract(
        profile, payload.configuration.payload.risk_selection.configured_limits, book
    )
    original_account = payload.genesis.genesis.paper_account
    assert (facts.as_of_ns, facts.facts_seq) == (
        original_account.as_of_ns,
        original_account.facts_seq,
    )
    assert facts.ceiling_set_sha256 == ceilings.sha256
    assert facts.open_count == 0
    assert facts.open_count_max == 10
    assert facts.live_on is False
    assert facts.consent_id is None
    venue = facts.venues[VenueId.BINANCE]
    reference = original_account.venues[0].reference_capital_usd
    assert type(reference) is Decimal
    assert venue.equity_guard_usd == reference
    assert venue.open_at_risk_usd == 0
    assert venue.pending_entries == 0
    assert venue.headroom_daily_usd == D(".10") * reference
    assert venue.headroom_drawdown_usd == D(".15") * reference
    assert facts.headroom_total_usd == D(".40") * reference
    assert facts.headroom_fast_total_usd == D(".02") * reference
    assert payload.origin.book is book
    assert payload.origin.source is GuardSource.VIRTUAL_ACCOUNT
    assert payload.origin.canary_source is CanarySource.UNAVAILABLE
    assert payload.origin.virtual_account_hash is not None
    assert owner.ceilings() == ceilings
    # Follows D3 (R11-C3): facts are re-derived per read, stamped at the owned clock's time.
    current_facts = owner.facts()
    assert current_facts.as_of_ns >= facts.as_of_ns
    assert current_facts == dataclasses.replace(facts, as_of_ns=current_facts.as_of_ns)
    assert runtime.guard_view == current
    assert len(transport.requests) == 1
    assert transport.closed is False


def test_actual_local_hash_excludes_event_and_working_caps_but_includes_selected_liquidity() -> (
    None
):
    rows = (
        (),
        (row(keys.RISK_MAX_RISK_PER_TRADE_FRACTION, '"0.004"', actor=HUMAN),),
        (row(keys.RISK_NEW_LISTING_COOLDOWN_HOURS, "91", actor=HUMAN),),
    )
    profiles = []
    for selected_rows in rows:
        args, _transport = prior._args(rows=selected_rows)
        runtime = asyncio.run(native.build_virtual_account_runtime(**args))
        activation = _owner(runtime).capture().activation
        assert activation is not None
        profiles.append(activation.payload.profile)
    assert profiles[0].ceilings.sha256 == profiles[1].ceilings.sha256
    assert profiles[0].ceilings.sha256 != profiles[2].ceilings.sha256
    assert all(p.ceilings.sha256 == _logical_hash(p, RiskBook.PAPER) for p in profiles)


def test_old_runtime_signature_and_actual_manual_clock_do_not_fabricate_guard_time() -> None:
    assert tuple(inspect.signature(native.VirtualAccountRuntime).parameters) == (
        "clock_bundle",
        "account",
        "genesis",
    )
    clock = GenesisClock()
    transport = ScriptedTransport(clock)
    transport.respond_time()
    runtime = asyncio.run(
        native.build_virtual_account_runtime(
            bootstrap=valid_bootstrap(),
            rows=(),
            transport=transport,
            clock=clock,
            budgets=default_budgets(
                BinanceReadSettings(futures_origin="https://genesis.example.invalid"), clock
            ),
            book=RiskBook.PAPER,
        )
    )
    assert runtime.account.capture() == runtime.genesis
    configuration = runtime.configuration_view
    assert configuration is not None
    assert configuration.availability is PaperConfigAvailability.UNAVAILABLE
    owner = _owner(runtime)
    current = owner.capture()
    assert current.availability is guard.PaperGuardAvailability.UNAVAILABLE
    assert current.reason is guard.PaperGuardUnavailableReason.UNSUPPORTED_CLOCK
    assert current.activation is None
    assert current.closure is None
    with pytest.raises(guard.PaperGuardUnavailable):
        owner.ceilings()
    with pytest.raises(guard.PaperGuardUnavailable):
        owner.facts()


@pytest.mark.parametrize(
    "attack",
    [
        "rule_binding",
        "rule_postinit",
        "ceiling_enum_value",
        "profile_builder",
        "gr1_builder",
        "canary_enum_value",
        "clock_read",
    ],
)
def test_real_loader_return_cannot_donate_guard_implementation_before_callbacks(
    attack: str,
    observed_bundles: list[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    args, transport = prior._args()
    injected, donors = [], []

    def donor(*_args: Any, **_kwargs: Any) -> Any:
        donors.append(attack)
        raise AssertionError("changed guard primitive was invoked")

    def inject(_frame: FrameType, _returned: Any) -> None:
        injected.append(attack)
        if attack == "rule_binding":
            monkeypatch.setattr(wire, "BandToleranceRule", donor)
        elif attack == "rule_postinit":
            monkeypatch.setattr(wire.BandToleranceRule, "__post_init__", donor)
        elif attack == "ceiling_enum_value":
            monkeypatch.setattr(wire.CeilingKey, "value", property(donor), raising=False)
        elif attack == "profile_builder":
            monkeypatch.setattr(guard, "_build_initial_profile", donor)
        elif attack == "gr1_builder":
            monkeypatch.setattr(gr1, "paper_guard_snapshot", donor)
        elif attack == "canary_enum_value":
            monkeypatch.setattr(CanarySource, "value", property(donor), raising=False)
        else:
            monkeypatch.setattr(SystemClock, "read_bracket", donor)

    with (
        _on_return(build_settings, inject),
        pytest.raises((PaperConfigurationUnavailable, guard.PaperGuardUnavailable)),
    ):
        asyncio.run(native.build_virtual_account_runtime(**args))
    assert injected == [attack]
    assert donors == []
    assert observed_bundles == []
    assert transport.requests == []
    assert transport.closed is False


@pytest.mark.parametrize("race", ["clock", "financial", "config_close"])
def test_actual_publication_after_guard_prepare_preserves_the_winner_and_refuses_rebase(
    race: str,
    observed_bundles: list[Any],
) -> None:
    args, transport = prior._args()
    observed = []

    def publish(frame: FrameType, _prepared: Any) -> None:
        owner = frame.f_locals["owner"]
        repository = owner._repository
        if race == "clock":
            repository.clock_source().invalidate()
        elif race == "financial":
            prior._publish_actual_reducing_audit(repository)
        else:
            configuration = repository.paper_configuration(RiskBook.PAPER)
            assert configuration is not None
            configuration.close(PaperConfigCloseReason.SOURCE_CHANGED)
        observed.append(repository._capture_root())

    with (
        _on_return(guard._prepare_guard_activation, publish),
        pytest.raises(guard.PaperGuardUnavailable),
    ):
        asyncio.run(native.build_virtual_account_runtime(**args))
    assert len(observed) == len(observed_bundles) == 1
    repository = observed_bundles[0].repository
    latest, winner = repository._capture_root(), observed[0]
    assert latest.head == winner.head
    assert latest.books[RiskBook.PAPER].revision == winner.books[RiskBook.PAPER].revision
    assert latest.clock is winner.clock
    assert latest.market is winner.market
    assert latest.books[RiskBook.PAPER].ledger is winner.books[RiskBook.PAPER].ledger
    assert latest.books[RiskBook.PAPER].cash_holds is winner.books[RiskBook.PAPER].cash_holds
    assert latest.books[RiskBook.PAPER].states is winner.books[RiskBook.PAPER].states
    assert (
        latest.books[RiskBook.PAPER].virtual.config is winner.books[RiskBook.PAPER].virtual.config
    )
    owner = repository.paper_guard(RiskBook.PAPER)
    assert owner is not None
    current = owner.capture()
    assert current.availability is guard.PaperGuardAvailability.UNAVAILABLE
    assert current.activation is None
    assert len(transport.requests) == 1
    assert transport.closed is False


def test_actual_financial_commit_before_guard_registration_cannot_reanchor_flat_history(
    observed_bundles: list[Any],
) -> None:
    args, _transport = prior._args()
    published = []

    def mutate(frame: FrameType, _profile: Any) -> None:
        # The builder's caller is the actual native source method, never a donated source.
        caller = frame.f_back
        assert caller is not None
        source = caller.f_locals["self"]
        assert type(source) is native._NativePaperConfiguration
        assert source.bundle is not None
        published.append(prior._publish_actual_reducing_audit(source.bundle.repository))

    with (
        _on_return(guard._build_initial_profile, mutate),
        pytest.raises(guard.PaperGuardUnavailable),
    ):
        asyncio.run(native.build_virtual_account_runtime(**args))
    assert len(published) == len(observed_bundles) == 1
    repository = observed_bundles[0].repository
    owner = repository.paper_guard(RiskBook.PAPER)
    assert owner is None or owner.capture().availability is guard.PaperGuardAvailability.UNAVAILABLE
    genesis_owner = repository.virtual_account(RiskBook.PAPER)
    assert genesis_owner is not None
    assert genesis_owner.capture() is not None


def test_current_financial_and_config_changes_fail_closed_without_erasing_history() -> None:
    args, _transport = prior._args()
    runtime = asyncio.run(native.build_virtual_account_runtime(**args))
    owner, repository = _owner(runtime), runtime.clock_bundle.repository
    original = owner.capture().activation
    assert original is not None
    with prior._no_new_loader_or_clock_reads():
        repository.clock_source().invalidate()
        assert owner.capture().availability is guard.PaperGuardAvailability.ACTIVE
        prior._publish_actual_reducing_audit(repository)
        current = owner.capture()
        # Follows D3 (R11-C3): a financial commit no longer closes the guard (facts per root).
        assert current.availability is guard.PaperGuardAvailability.ACTIVE
        assert current.reason is None
        assert current.activation == original
    # Follows D3 (R11-C3): facts() reads the owned clock, invalidated above, so it fails closed.
    with pytest.raises(guard.PaperGuardUnavailable, match="no usable owned clock"):
        owner.facts()
    with prior._no_new_loader_or_clock_reads():
        configuration = runtime.configuration
        assert configuration is not None
        configuration.close(PaperConfigCloseReason.SOURCE_CHANGED)
        closed = owner.capture()
        assert closed.availability is guard.PaperGuardAvailability.UNAVAILABLE
        assert closed.reason is guard.PaperGuardUnavailableReason.CONFIG_CLOSED
        assert closed.activation == original
        virtual = repository._capture_root().books[RiskBook.PAPER].virtual
        assert type(virtual) is _OwnedVirtual
        assert virtual.guard is not None


def test_historical_duplicate_and_sticky_close_use_no_current_source_or_factory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    args, _transport = prior._args()
    runtime = asyncio.run(native.build_virtual_account_runtime(**args))
    owner = _owner(runtime)
    original = owner.capture().activation
    called = []

    def forbidden(*_args: Any, **_kwargs: Any) -> Any:
        called.append("current factory")
        raise AssertionError("historical guard consulted a current factory")

    class NoInspection:
        def __getattribute__(self, _name: str) -> Any:
            raise AssertionError("unsupported reload inspected argument")

    monkeypatch.setattr(guard, "_build_initial_profile", forbidden)
    monkeypatch.setattr(gr1, "paper_guard_snapshot", forbidden)
    with prior._no_new_loader_or_clock_reads():
        assert owner.capture().activation == original
        duplicate = owner._activate_initial_native()
        assert duplicate.status is guard.PaperGuardInitialStatus.ORIGINAL_DUPLICATE
        assert duplicate.activation == original
        closed = owner.close(guard.PaperGuardCloseReason.CALLER_CLOSED)
        assert owner.close(guard.PaperGuardCloseReason.CALLER_CLOSED).closure == closed.closure
        assert (
            owner.reload(NoInspection(), payload=NoInspection())
            is guard.PaperGuardReloadStatus.UNSUPPORTED
        )
        after = owner._activate_initial_native()
        assert after.status is guard.PaperGuardInitialStatus.ORIGINAL_DUPLICATE
        assert after.activation == original
        assert owner.capture().availability is guard.PaperGuardAvailability.CLOSED
        assert owner.capture().activation == original
    assert called == []


@pytest.mark.parametrize(
    "attack",
    [
        "load_profile",
        "load_cutset",
        "profile_event",
        "profile_map",
        "owner_dispatch",
        "owner_field",
    ],
)
def test_original_guard_prepare_rejects_mutated_inner_evidence_without_donor_call(
    attack: str,
    observed_bundles: list[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    args, _transport = prior._args()
    injected, called = [], []

    def donor(*_args: Any, **_kwargs: Any) -> Any:
        called.append(attack)
        raise AssertionError("changed owner implementation was invoked")

    def mutate(frame: FrameType, prepared: Any) -> None:
        owner = frame.f_locals["owner"]
        load = owner._load
        assert load is not None
        assert load.profile is not None
        injected.append(attack)
        if attack == "load_profile":
            object.__setattr__(load, "profile", prepared.public_payload.profile)
        elif attack == "load_cutset":
            object.__setattr__(load, "identity_links", ())
            object.__setattr__(load.producer, "_guard_profile", prepared.public_payload.profile)
        elif attack == "profile_event":
            object.__setattr__(
                load.profile.event, "host_utc_ns", load.profile.event.host_utc_ns + 1
            )
        elif attack == "profile_map":
            object.__setattr__(load.profile.ceilings, "f_v", {VenueId.BINANCE: D(".0006")})
        elif attack == "owner_dispatch":
            object.__setattr__(owner, "_dispatch", donor)
        else:
            monkeypatch.setattr(guard.PaperGuardOwner, "_book", property(donor), raising=False)

    with monkeypatch.context() as patch:
        monkeypatch = patch
        with (
            _on_return(guard._prepare_guard_activation, mutate),
            pytest.raises((PaperConfigurationUnavailable, guard.PaperGuardUnavailable)),
        ):
            asyncio.run(native.build_virtual_account_runtime(**args))
    assert injected == [attack]
    assert called == []
    assert len(observed_bundles) == 1
    repository = observed_bundles[0].repository
    current = repository._capture_root().books[RiskBook.PAPER].virtual.guard
    assert type(current).__name__ != "_GuardActive"
    assert repository.virtual_account(RiskBook.PAPER).capture() is not None


def test_fresh_active_guard_becomes_unavailable_when_only_configuration_closes() -> None:
    args, _transport = prior._args()
    runtime = asyncio.run(native.build_virtual_account_runtime(**args))
    owner, repository = _owner(runtime), runtime.clock_bundle.repository
    original = owner.capture().activation
    assert original is not None
    assert owner.capture().availability is guard.PaperGuardAvailability.ACTIVE
    configuration = runtime.configuration
    assert configuration is not None
    before = repository._capture_root()
    with prior._no_new_loader_or_clock_reads():
        configuration.close(PaperConfigCloseReason.SOURCE_CHANGED)
        current = owner.capture()
        assert current.availability is guard.PaperGuardAvailability.UNAVAILABLE
        assert current.reason is guard.PaperGuardUnavailableReason.CONFIG_CLOSED
        assert current.activation == original
        with pytest.raises(guard.PaperGuardUnavailable):
            owner.ceilings()
        with pytest.raises(guard.PaperGuardUnavailable):
            owner.facts()
    after = repository._capture_root()
    before_virtual, after_virtual = (
        before.books[RiskBook.PAPER].virtual,
        after.books[RiskBook.PAPER].virtual,
    )
    assert type(before_virtual) is _OwnedVirtual
    assert type(after_virtual) is _OwnedVirtual
    assert after_virtual.guard is before_virtual.guard
    assert after.books[RiskBook.PAPER].states is before.books[RiskBook.PAPER].states
    assert after.books[RiskBook.PAPER].ledger is before.books[RiskBook.PAPER].ledger
    assert after.books[RiskBook.PAPER].cash_holds is before.books[RiskBook.PAPER].cash_holds


@pytest.mark.parametrize(
    "attack",
    [
        "event",
        "band",
        "ceiling_map",
        "venue_step",
        "fast_step",
        "facts",
        "configuration",
        "genesis",
    ],
)
def test_each_outward_owned_guard_graph_is_detached_from_source_and_historical_copies(
    attack: str,
) -> None:
    args, _transport = prior._args()
    runtime = asyncio.run(native.build_virtual_account_runtime(**args))
    owner = _owner(runtime)
    outward = owner.capture().activation
    assert outward is not None
    before = repr(owner.capture().activation)
    original_configuration = repr(runtime.configuration_view)
    original_genesis = repr(runtime.account.capture())
    payload, profile = outward.payload, outward.payload.profile
    if attack == "event":
        object.__setattr__(profile.event, "host_utc_ns", 0)
    elif attack == "band":
        object.__setattr__(profile.ceilings.band_tol_bps, "min_ticks", 99)
    elif attack == "ceiling_map":
        object.__setattr__(profile.ceilings, "f_v", {VenueId.BINANCE: D(9)})
    elif attack == "venue_step":
        object.__setattr__(profile.steps.venues[VenueId.BINANCE], "daily_loss", D(".99"))
    elif attack == "fast_step":
        object.__setattr__(profile.steps.fast, "fast", D(".99"))
    elif attack == "facts":
        object.__setattr__(payload.facts.venues[VenueId.BINANCE], "equity_guard_usd", D(0))
    elif attack == "configuration":
        payload.configuration.payload.risk_selection.configured_limits.__dict__["max_leverage"] = 49
    else:
        object.__setattr__(payload.genesis.genesis.paper_account, "facts_seq", 900)
    with prior._no_new_loader_or_clock_reads():
        assert repr(owner.capture().activation) == before
        assert repr(runtime.configuration_view) == original_configuration
        assert repr(runtime.account.capture()) == original_genesis
        duplicate = owner._activate_initial_native()
        assert repr(duplicate.activation) == before


def test_same_owner_reentrant_contender_does_not_retire_the_original_attempt() -> None:
    args, _transport = prior._args()
    contenders = []

    def contend(frame: FrameType, _prepared: Any) -> None:
        owner = frame.f_locals["owner"]
        repository = owner._repository
        before_root, before_token = repository._capture_root(), owner._attempt_token
        assert before_token is not None
        result = owner._activate_initial_native()
        assert result.status is guard.PaperGuardInitialStatus.UNAVAILABLE
        assert result.activation is None
        assert repository._capture_root() is before_root
        assert owner._attempt_token is before_token
        contenders.append(result)

    with _on_return(guard._prepare_guard_activation, contend):
        runtime = asyncio.run(native.build_virtual_account_runtime(**args))
    assert len(contenders) == 1
    assert _owner(runtime).capture().availability is guard.PaperGuardAvailability.ACTIVE


def test_actual_own_guard_close_wins_before_initial_publication(
    observed_bundles: list[Any],
) -> None:
    args, transport = prior._args()
    closed = []

    def close(frame: FrameType, _prepared: Any) -> None:
        owner = frame.f_locals["owner"]
        repository = owner._repository
        before = repository._capture_root()
        view = owner.close(guard.PaperGuardCloseReason.CALLER_CLOSED)
        winner = repository._capture_root()
        assert view.availability is guard.PaperGuardAvailability.CLOSED
        assert view.activation is None
        assert view.closure is not None
        assert winner.head == before.head
        assert winner.clock is before.clock
        assert winner.market is before.market
        assert winner.books[RiskBook.PAPER].states is before.books[RiskBook.PAPER].states
        assert winner.books[RiskBook.PAPER].ledger is before.books[RiskBook.PAPER].ledger
        assert winner.books[RiskBook.PAPER].cash_holds is before.books[RiskBook.PAPER].cash_holds
        assert (
            winner.books[RiskBook.PAPER].virtual.config
            is before.books[RiskBook.PAPER].virtual.config
        )
        closed.append((owner, winner, view.closure))

    with (
        _on_return(guard._prepare_guard_activation, close),
        pytest.raises(guard.PaperGuardUnavailable),
    ):
        asyncio.run(native.build_virtual_account_runtime(**args))
    assert len(closed) == len(observed_bundles) == 1
    owner, winner, original_closure = closed[0]
    repository = observed_bundles[0].repository
    assert repository._capture_root() is winner
    with prior._no_new_loader_or_clock_reads():
        current = owner.capture()
        assert current.availability is guard.PaperGuardAvailability.CLOSED
        assert current.activation is None
        assert current.closure == original_closure
        assert owner.close(guard.PaperGuardCloseReason.CALLER_CLOSED).closure == original_closure
        result = owner._activate_initial_native()
        assert result.status is guard.PaperGuardInitialStatus.CLOSED
        assert result.activation is None
        assert repository._capture_root() is winner
        with pytest.raises(guard.PaperGuardUnavailable):
            owner.ceilings()
        with pytest.raises(guard.PaperGuardUnavailable):
            owner.facts()
    assert len(transport.requests) == 1
    assert transport.closed is False


@pytest.mark.parametrize("target", ["origin", "base"])
def test_real_loader_return_rejects_inherited_guard_initializer_shadow_before_use(
    target: str,
    observed_bundles: list[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    args, transport = prior._args()
    kind = GuardOrigin if target == "origin" else _GuardInput
    assert "__init__" not in kind.__dict__
    injected, called = [], []

    def donor(*_args: Any, **_kwargs: Any) -> None:
        called.append(target)
        raise AssertionError("shadowed inherited initializer was invoked")

    def inject(_frame: FrameType, _settings: Any) -> None:
        injected.append(target)
        patch.setattr(kind, "__init__", donor, raising=False)

    with (
        monkeypatch.context() as patch,
        _on_return(build_settings, inject),
        pytest.raises(
            PaperConfigurationUnavailable, match="native configuration implementation changed"
        ),
    ):
        asyncio.run(native.build_virtual_account_runtime(**args))
    assert injected == [target]
    assert called == []
    assert observed_bundles == []
    assert transport.requests == []
    assert transport.closed is False
    assert "__init__" not in kind.__dict__


def _same_bundle_market(
    bundle: BinanceClockBundle,
) -> tuple[BinanceMarketSource, MarketHub, FakeStreamTransport]:
    """Bind real native producers; no task or I/O is started."""
    clock = bundle._clock
    assert type(clock) is SystemClock
    source = build_binance_market_source(bundle)
    streams = FakeStreamTransport(clock)
    parts = HubParts(
        transport=streams,
        catalog=BinanceStreamCatalog(),
        decoder=BinanceStreamDecoder(),
        rest=bundle.metered_rest,
        clock_service=bundle.service,
        clock=clock,
        waiter=AsyncioWaiter(clock),
        jitter=FixedJitter(1.0),
        rate_sink=RecordingSink(),
        candles=None,
        source_writer=source.writer,
    )
    hub = MarketHub(
        parts,
        HubConfig(
            settings=make_settings(),
            policy=make_policy(),
            origins=ORIGINS,
            history=make_history_settings(),
        ),
    )
    source.bind(hub)
    assert hub.candles is not None
    frame = source.reader.capture()
    assert frame is not None
    assert frame.series_source is MarketSeriesSource.NATIVE
    assert frame.series == ()
    assert frame.quality is None
    assert streams.connect_attempts == 0
    assert streams.sessions == []
    return source, hub, streams


def _assert_only_market_changed(before: Any, after: Any) -> None:
    """Prove all seven Root fields: only the genuine market sibling changed."""
    assert after is not before
    assert after.market is not before.market
    assert after.head == before.head
    assert after.books is before.books
    assert after.receipts is before.receipts
    assert after.contexts is before.contexts
    assert after.records is before.records
    assert after.clock is before.clock


def test_actual_market_only_publication_before_guard_cas_preserves_the_winner(
    observed_bundles: list[Any],
) -> None:
    args, transport = prior._args()
    worlds = []
    winners = []

    def attach(_frame: FrameType, bundle: Any) -> None:
        assert type(bundle) is BinanceClockBundle
        worlds.append(_same_bundle_market(bundle))

    def publish(frame: FrameType, _prepared: Any) -> None:
        repository = frame.f_locals["owner"]._repository
        source, hub, _streams = worlds[0]
        before = repository._capture_root()
        hub.set_candle_source(None)
        after = repository._capture_root()
        _assert_only_market_changed(before, after)
        market = source.reader.capture()
        assert market is not None
        assert market.series_source is MarketSeriesSource.ABSENT
        assert market.series == ()
        assert market.quality is None
        winners.append(after)

    with (
        _on_return(native._NativePaperConfiguration._build_bundle, attach),
        _on_return(guard._prepare_guard_activation, publish),
        pytest.raises(guard.PaperGuardUnavailable),
    ):
        asyncio.run(native.build_virtual_account_runtime(**args))
    assert len(worlds) == len(winners) == len(observed_bundles) == 1
    repository = observed_bundles[0].repository
    latest, winner = repository._capture_root(), winners[0]
    # The original finally retires the failed attempt in its own guard slot.
    # That control publication must retain the winning market and all finance.
    assert latest is not winner
    assert latest.market is winner.market
    assert latest.head == winner.head
    assert latest.receipts is winner.receipts
    assert latest.contexts is winner.contexts
    assert latest.records is winner.records
    assert latest.clock is winner.clock
    book, winning_book = latest.books[RiskBook.PAPER], winner.books[RiskBook.PAPER]
    assert book.revision == winning_book.revision
    assert book.states is winning_book.states
    assert book.ledger is winning_book.ledger
    assert book.cash_holds is winning_book.cash_holds
    assert book.virtual.config is winning_book.virtual.config
    owner = repository.paper_guard(RiskBook.PAPER)
    assert owner is not None
    current = owner.capture()
    assert current.availability is guard.PaperGuardAvailability.UNAVAILABLE
    assert current.reason is guard.PaperGuardUnavailableReason.ATTEMPT_FAILED
    assert current.activation is None
    with pytest.raises(guard.PaperGuardUnavailable):
        owner.facts()
    assert worlds[0][2].connect_attempts == 0
    assert worlds[0][2].sessions == []
    assert len(transport.requests) == 1
    assert transport.closed is False


def test_actual_market_only_publication_after_activation_keeps_guard_current() -> None:
    args, transport = prior._args()
    runtime = asyncio.run(native.build_virtual_account_runtime(**args))
    repository, owner = runtime.clock_bundle.repository, _owner(runtime)
    original = owner.capture()
    assert original.availability is guard.PaperGuardAvailability.ACTIVE
    assert original.activation is not None
    source, hub, streams = _same_bundle_market(runtime.clock_bundle)
    before = repository._capture_root()
    with prior._no_new_loader_or_clock_reads():
        hub.set_candle_source(None)
        after = repository._capture_root()
        _assert_only_market_changed(before, after)
        market = source.reader.capture()
        assert market is not None
        assert market.series_source is MarketSeriesSource.ABSENT
        assert market.series == ()
        assert market.quality is None
        current = owner.capture()
        assert current.availability is guard.PaperGuardAvailability.ACTIVE
        assert current.reason is None
        assert current.activation == original.activation
        assert owner.ceilings() == original.activation.payload.profile.ceilings
        assert repository._capture_root() is after
    # Follows D3 (R11-C3): facts() reads the owned clock, so it is checked outside the block.
    original_facts = original.activation.payload.facts
    current_facts = owner.facts()
    assert current_facts.as_of_ns >= original_facts.as_of_ns
    assert current_facts == dataclasses.replace(original_facts, as_of_ns=current_facts.as_of_ns)
    assert repository._capture_root() is after
    assert streams.connect_attempts == 0
    assert streams.sessions == []
    assert len(transport.requests) == 1
    assert transport.closed is False
