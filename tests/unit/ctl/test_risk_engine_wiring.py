"""The risk composition root on the native virtual runtime (task R11-C6; P4:1119, 476).

``build_risk_engine`` wires RiskEngine and the C5 RiskCollector from the settings over the
runtime's own account, configured fees, virtual guard, synthetic brackets and owned clock;
``policy_terms_from_settings`` reads every Phase 4 key a decision uses; ``risk_release_sha256``
is decision D8. Linux: the native factory imports fcntl, and no platform skip hides that.

The hub's projections, the operating facts, Stage A and the leverage bound are the entry fixture
retimed to the runtime's own corrected time (their producers are R12's and later); the terms no
key governs are the fixture's, stated explicitly (``UnkeyedTerms``).
"""

import asyncio
import hashlib
import shutil
from dataclasses import dataclass, fields
from decimal import Decimal
from pathlib import Path
from types import MappingProxyType
from typing import Any

import pytest

from tests.conftest import PROJECT_ROOT
from tests.unit.config.support import HUMAN, SYSTEM, row, valid_bootstrap
from tests.unit.ctl import test_paper_config_wiring as wiring
from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.fakes import FakeOperatingReader, StaticLeverage, venue_sources_of
from tests.unit.risk.family_support import FamilyCase
from tests.unit.risk.gate_support import retimed_entry_case
from tests.unit.risk.test_collector import FixedStageA
from trader.admin.ctl import virtual_account as native
from trader.admin.ctl.virtual_account import (
    RISK_ENGINE_VERSION,
    RISK_RELEASE_SOURCES,
    UnkeyedTerms,
    VirtualAccountRuntime,
    build_risk_engine,
    policy_terms_from_settings,
    risk_release_sha256,
)
from trader.config import keys
from trader.config.registry import AnyKey
from trader.config.rows import ConfigRow
from trader.config.settings import Settings, build_settings
from trader.risk.engine import PreviewPacket, RiskEngine
from trader.risk.inputs import (
    OwnedInstruments,
    PolicyTerms,
    RepositoryClock,
    RiskCollector,
    SyntheticBrackets,
)
from trader.risk.paper_config import PaperConfigurationUnavailable
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import GuardSource
from trader_domain.risk_intent import LiveStage, RiskBook, TradeIntent
from trader_domain.risk_limits import METHOD_KEYS, LimitSetStatus, RiskLimitSet, RiskMethod
from trader_domain.risk_stats import clusters
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.venues import VenueId

D = Decimal
BOOK = RiskBook.SIMULATION
BINANCE = VenueId.BINANCE
APPROVED = {VerdictDecision.APPROVED, VerdictDecision.APPROVED_CLIPPED}
SOURCE_ROOT = PROJECT_ROOT / "src"


def _runtime(rows: tuple[ConfigRow, ...] = ()) -> VirtualAccountRuntime:
    """The native SIMULATION runtime of ``rows`` (the real loader, SystemClock)."""
    args, _transport = wiring._args(rows=rows, book=BOOK)
    return asyncio.run(native.build_virtual_account_runtime(**args))


def _settings(rows: tuple[ConfigRow, ...] = ()) -> Settings:
    """The settings the native factory loads from the same bootstrap and ``rows``."""
    return build_settings(valid_bootstrap(), rows)


@pytest.fixture(scope="module")
def runtime() -> VirtualAccountRuntime:
    return _runtime()


@pytest.fixture(scope="module")
def defaults() -> Settings:
    return _settings()


def _unkeyed(case: FamilyCase) -> UnkeyedTerms:
    """The fixture policy's terms that no key governs, stated explicitly."""
    policy = case[5]
    gates = policy.gate_policy
    assert gates is not None
    return UnkeyedTerms(
        max_price_age_ns=policy.book_terms.max_price_age_ns,
        stop_slippage_bps=policy.stop_slippage_bps,
        entry_slippage_bps=policy.entry_slippage_bps,
        operating_max_age_ns=gates.operating_max_age_ns,
        bracket_max_age_ns=gates.bracket_max_age_ns,
        schedule_max_age_ns=gates.schedule_max_age_ns,
        integrity_enabled=gates.integrity_enabled,
        integrity_max_age_ns=gates.integrity_max_age_ns,
    )


@dataclass(frozen=True)
class Rig:
    """One SIMULATION entry and the injected ports that answer it at the runtime's time."""

    case: FamilyCase
    intent: TradeIntent
    unkeyed: UnkeyedTerms
    ports: dict[str, Any]


def _rig(runtime: VirtualAccountRuntime) -> Rig:
    """The entry fixture retimed to the runtime's own corrected time; Stage A reads that same
    owned clock (it pins the moment); the leverage bound is the fixture's (no producer yet)."""
    clock = RepositoryClock(runtime.clock_bundle.repository)
    moment = clock.now_utc_ns()
    assert moment is not None
    paper = retimed_entry_case(entry_case(), now_utc_ns=moment - moment % 1_000_000)
    intent = paper[0].model_copy(update={"book": BOOK})
    inputs = paper[1].model_copy(update={"book": BOOK})
    case: FamilyCase = (intent, inputs, *paper[2:])
    sources = venue_sources_of(inputs, BINANCE, paper[5].funding)
    bound = paper[5].guard_leverage
    assert bound is not None
    ports: dict[str, Any] = {
        "operating": FakeOperatingReader(inputs.operating, inputs.global_quality),
        "quotes": sources.quotes,
        "funding": sources.funding,
        "status": sources.status,
        "candles": sources.candles,
        "depth": sources.depth,
        "sessions": sources.sessions,
        "instruments": sources.instruments,
        "integrity": sources.integrity,
        "stage_a": FixedStageA(
            derived=case[4],
            mappings=inputs.coin_mappings,
            method=paper[5].method,
            now_utc_ns=inputs.now_utc_ns,
            clock=clock,
        ),
        "leverage": StaticLeverage({bound.key: bound}),
    }
    return Rig(case, intent, _unkeyed(case), ports)


def _engine(settings: Settings, runtime: VirtualAccountRuntime, rig: Rig) -> RiskEngine:
    return build_risk_engine(settings, runtime, unkeyed=rig.unkeyed, **rig.ports)


def _collector(engine: RiskEngine) -> RiskCollector:
    collector = engine._source
    assert type(collector) is RiskCollector
    return collector


def _packet(
    runtime: VirtualAccountRuntime, engine: RiskEngine, intent: TradeIntent
) -> PreviewPacket:
    snapshot = runtime.clock_bundle.repository.read(BOOK)
    assert snapshot is not None
    return asyncio.run(_collector(engine).collect(intent, snapshot.stamp))


# --- the engine from the default settings ---------------------------------------------------


def test_the_engine_built_from_the_default_settings_dry_runs_one_simulation_entry(
    runtime: VirtualAccountRuntime, defaults: Settings
) -> None:
    """The production wiring end to end: the runtime's account, configured fees and virtual
    guard, the settings' terms and limits; the entry is APPROVED as a preview, with no payload,
    under the default limit set and this composition's engine label."""
    rig = _rig(runtime)
    engine = _engine(defaults, runtime, rig)
    answer = asyncio.run(engine.dry_run(rig.intent))
    verdict = answer.verdict
    assert verdict.book is BOOK
    assert verdict.decision in APPROVED, verdict.reason_codes
    assert answer.approval is None
    assert verdict.dry_run is True
    assert verdict.reservation_id is None
    limits = RiskLimitSet.from_values(defaults.values, status=LimitSetStatus.REGISTRY_DEFAULT)
    assert verdict.limit_set_hash == limits.content_hash
    assert verdict.limit_set_status is LimitSetStatus.REGISTRY_DEFAULT
    assert verdict.engine_version == RISK_ENGINE_VERSION


def test_the_collected_policy_is_the_settings_terms_with_the_entrys_own_statistics(
    runtime: VirtualAccountRuntime, defaults: Settings
) -> None:
    """Every settings-derived term reaches the policy; the book terms take the stress moves and
    the clusters of this collection's Stage A graph (L0 refuses STATS_UNAVAILABLE otherwise);
    the guard is the runtime's own virtual guard and the fees its configured model."""
    rig = _rig(runtime)
    engine = _engine(defaults, runtime, rig)
    terms = policy_terms_from_settings(defaults, unkeyed=rig.unkeyed)
    packet = _packet(runtime, engine, rig.intent)
    policy = packet.policy
    assert policy is not None
    derived = rig.case[4]
    assert terms.book_terms.stress_moves == {}
    assert dict(policy.book_terms.stress_moves) == dict(derived.stress_moves)
    assert policy.book_terms.clusters == clusters(
        derived.cvar_model.matrix, threshold=terms.method.cluster_rho
    )
    assert policy.book_terms.max_account_age_ns == terms.book_terms.max_account_age_ns
    assert policy.book_terms.max_price_age_ns == rig.unkeyed.max_price_age_ns
    for name in (
        "method",
        "intent_ttl_ns",
        "verdict_max_age_ns",
        "max_guard_age_ns",
        "authority_margin_ns",
        "stop_slippage_bps",
        "entry_slippage_bps",
        "funding_intervals",
        "live_stage",
        "downward_multipliers",
        "fence_margin",
        "fast",
        "engine_version",
        "gate_policy",
    ):
        assert getattr(policy, name) == getattr(terms, name), name
    assert packet.limits is not None
    assert (
        packet.limits.content_hash
        == RiskLimitSet.from_values(
            defaults.values, status=LimitSetStatus.REGISTRY_DEFAULT
        ).content_hash
    )
    configuration = runtime.configuration
    guard = runtime.guard
    assert configuration is not None
    assert guard is not None
    activation = configuration.capture().activation
    assert activation is not None
    assert policy.paper_fee_selection == activation.payload.selection
    assert policy.guard_origin is not None
    assert (policy.guard_origin.book, policy.guard_origin.source) == (
        BOOK,
        GuardSource.VIRTUAL_ACCOUNT,
    )
    assert policy.ceiling == guard.ceilings()


def test_the_settings_keys_become_the_terms_in_their_units(defaults: Settings) -> None:
    """Milliseconds and seconds become nanoseconds; the method is RiskMethod.from_values of the
    same settings; the fixed terms are the closed or neutral ones the docstring names."""
    get = defaults.get
    ms, s = 1_000_000, 1_000_000_000
    unkeyed = _rig_free_unkeyed()
    terms = policy_terms_from_settings(defaults, unkeyed=unkeyed)
    assert terms.intent_ttl_ns == get(keys.EXEC_INTENT_TTL_S) * s == 60 * s
    assert terms.verdict_max_age_ns == get(keys.EXEC_RISK_MAX_VERDICT_AGE_MS) * ms == 5000 * ms
    assert terms.max_guard_age_ns == get(keys.RISK_GUARD_FACTS_MAX_AGE_MS) * ms == 3000 * ms
    assert terms.authority_margin_ns == get(keys.RISK_GUARD_AUTHORITY_MARGIN_MS) * ms
    assert terms.fence_margin == get(keys.RISK_GUARD_FENCE_MARGIN) == D("0.02")
    assert terms.book_terms.max_account_age_ns == get(keys.RECON_ACCOUNT_MAX_AGE_MS) * ms
    assert terms.book_terms.max_price_age_ns == unkeyed.max_price_age_ns == 7 * s
    gates = terms.gate_policy
    assert gates is not None
    assert gates.instrument_max_age_ns == get(keys.DATA_MAX_AGE_INSTRUMENT_SPEC_MS) * ms
    assert gates.depth_snapshot_max_age_ns == get(keys.DATA_MAX_AGE_DEPTH_SNAPSHOT_MS) * ms
    assert gates.fee_max_age_ns is None  # the virtual book's fees are its configured model
    assert (
        gates.operating_max_age_ns,
        gates.bracket_max_age_ns,
        gates.schedule_max_age_ns,
        gates.integrity_enabled,
        gates.integrity_max_age_ns,
    ) == (9_000_000_000, None, 11_000_000_000, True, 8_000_000_000)
    assert terms.method == RiskMethod.from_values(defaults.values)
    assert terms.funding_intervals == defaults.values["risk.inv.funding_intervals"]
    assert (terms.stop_slippage_bps, terms.entry_slippage_bps) == (D(1), D(15))
    assert (terms.live_stage, terms.fast, terms.downward_multipliers) == (
        LiveStage.CONTROLLED,
        False,
        (),
    )
    assert (terms.venue_terms, terms.canary_other_venues) == (None, None)
    assert type(terms) is PolicyTerms


def _rig_free_unkeyed() -> UnkeyedTerms:
    """Unkeyed terms that differ from each other and from every keyed term, so a term taken
    from the wrong place shows."""
    return UnkeyedTerms(
        max_price_age_ns=7_000_000_000,
        stop_slippage_bps=D(1),
        entry_slippage_bps=D(15),
        operating_max_age_ns=9_000_000_000,
        bracket_max_age_ns=None,
        schedule_max_age_ns=11_000_000_000,
        integrity_enabled=True,
        integrity_max_age_ns=8_000_000_000,
    )


# --- changing one key changes the policy hash ------------------------------------------------


def _policy_hash(settings: Settings) -> str:
    terms = policy_terms_from_settings(settings, unkeyed=_rig_free_unkeyed())
    return terms.policy(
        funding=(),
        reference_equity=None,
        gate_codes=(),
        ceiling=None,
        guard=None,
        guard_origin=None,
        guard_leverage=None,
    ).policy_hash


ROW_CHANGES: tuple[tuple[AnyKey, str], ...] = (
    (keys.EXEC_INTENT_TTL_S, "61"),
    (keys.EXEC_RISK_MAX_VERDICT_AGE_MS, "5001"),
    (keys.RISK_GUARD_FACTS_MAX_AGE_MS, "3001"),
    (keys.RISK_GUARD_AUTHORITY_MARGIN_MS, "2001"),
    (keys.RISK_GUARD_FENCE_MARGIN, '"0.03"'),
    (keys.RECON_ACCOUNT_MAX_AGE_MS, "10001"),
    (keys.DATA_MAX_AGE_INSTRUMENT_SPEC_MS, "3600001"),
    (keys.DATA_MAX_AGE_DEPTH_SNAPSHOT_MS, "4999"),  # rule 10: at most the verdict age
)


@pytest.mark.parametrize(("key", "text"), ROW_CHANGES, ids=[key.name for key, _ in ROW_CHANGES])
def test_changing_one_control_key_changes_the_policy_hash(
    defaults: Settings, key: AnyKey, text: str
) -> None:
    """Each class-H key the terms read, changed by one HUMAN row, gives another policy hash."""
    changed = _settings((row(key, text, actor=HUMAN),))
    assert changed.version_of(key) == 1
    assert _policy_hash(changed) != _policy_hash(defaults)
    assert _policy_hash(_settings()) == _policy_hash(defaults)  # the hash is a function of them


def _another(value: object) -> object:
    """A different valid value of a method constant: one more for a count, half a ratio."""
    if type(value) is int:
        return value + 1
    assert type(value) is Decimal
    return value / 2


METHOD_NAMES = sorted(name for name in METHOD_KEYS if name != "risk.inv.stats_timeframe")
"""Every method constant but the timeframe, whose one valid value is 1h."""


@pytest.mark.parametrize("name", METHOD_NAMES)
def test_changing_one_method_constant_changes_the_policy_hash(
    defaults: Settings, name: str
) -> None:
    """A class-C constant takes no row (a software release changes it), so the settings are
    rebuilt with one value changed: the method, and with it the policy hash, follow it."""
    values = {**defaults.values, name: _another(defaults.values[name])}
    changed = Settings(
        bootstrap=defaults.bootstrap,
        values=MappingProxyType(values),
        versions=defaults.versions,
    )
    terms = policy_terms_from_settings(changed, unkeyed=_rig_free_unkeyed())
    assert getattr(terms.method, METHOD_KEYS[name]) == values[name]
    assert terms.funding_intervals == terms.method.funding_intervals
    assert _policy_hash(changed) != _policy_hash(defaults)


# --- one configuration, never two --------------------------------------------------------------

OTHER_SETTINGS: tuple[tuple[AnyKey, str], ...] = (
    (keys.PAPER_STARTING_EQUITY_USD, '"25000"'),
    (keys.PAPER_FEE_TAKER_RATE, '"0.0004"'),
    (keys.PAPER_FEE_MAKER_RATE, '"0.0001"'),
    (keys.RISK_MAX_OPEN_POSITIONS, "7"),
    (keys.EXEC_INTENT_TTL_S, "61"),
)


@pytest.mark.parametrize(
    ("key", "text"), OTHER_SETTINGS, ids=[key.name for key, _ in OTHER_SETTINGS]
)
def test_a_runtime_built_from_other_settings_is_refused(
    runtime: VirtualAccountRuntime, key: AnyKey, text: str
) -> None:
    """The paper equity and fees, a hard limit and a control the runtime was NOT loaded with
    are refused: one preview never mixes two configurations."""
    rig = _rig(runtime)
    with pytest.raises(ValueError, match="built from other settings"):
        _engine(_settings((row(key, text, actor=HUMAN),)), runtime, rig)


def test_a_runtime_and_settings_of_the_same_rows_compose_and_carry_their_limits() -> None:
    """The same HUMAN limit row in both: the engine composes, and its limit set is the user's
    (USER_SET, another hash than the defaults); the SYSTEM paper rows are read the same way."""
    rows = (
        row(keys.RISK_MAX_OPEN_POSITIONS, "7", actor=HUMAN),
        row(keys.PAPER_STARTING_EQUITY_USD, '"25000"', actor=SYSTEM),
    )
    runtime = _runtime(rows)
    settings = _settings(rows)
    rig = _rig(runtime)
    collector = _collector(_engine(settings, runtime, rig))
    limits = collector._offline
    assert limits.max_open_positions == 7
    assert limits.status is LimitSetStatus.USER_SET
    default = RiskLimitSet.from_values(_settings().values, status=LimitSetStatus.REGISTRY_DEFAULT)
    assert limits.content_hash != default.content_hash
    assert runtime.genesis.genesis.starting_equity_usd == D(25000)


def test_a_runtime_without_an_active_configured_model_is_refused(
    runtime: VirtualAccountRuntime, defaults: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = _rig(runtime)
    repository = runtime.clock_bundle.repository
    monkeypatch.setattr(repository, "paper_configuration", lambda _book: None)
    with pytest.raises(PaperConfigurationUnavailable, match="no active configured model"):
        _engine(defaults, runtime, rig)


# --- the runtime's own ports ---------------------------------------------------------------------


def test_the_engine_reads_the_runtimes_own_sources_and_the_owned_listings_by_default(
    runtime: VirtualAccountRuntime, defaults: Settings
) -> None:
    """Without an injected listing the instruments are the owned native risk listings of the
    runtime's own market source; the account, fees, guard, brackets and clock are the
    runtime's; Binance is the one venue; the limits and terms are the settings'."""
    rig = _rig(runtime)
    ports = {name: port for name, port in rig.ports.items() if name != "instruments"}
    engine = build_risk_engine(defaults, runtime, unkeyed=rig.unkeyed, **ports)
    repository = runtime.clock_bundle.repository
    assert engine._repository is repository
    collector = _collector(engine)
    assert tuple(collector._venues) == (BINANCE,)
    venue = collector._venues[BINANCE]
    assert venue.account is runtime.account
    assert venue.fees is runtime.configuration
    assert type(venue.instruments) is OwnedInstruments
    assert venue.instruments._controller is repository.market_source()
    assert type(venue.brackets) is SyntheticBrackets
    assert venue.brackets._instruments is venue.instruments
    assert type(collector._clock) is RepositoryClock
    assert collector._clock._repository is repository
    guards = collector._guards
    assert dict(guards.virtual or {}) == {BOOK: runtime.guard}
    assert dict(guards.virtual_leverage or {}) == {BOOK: rig.ports["leverage"]}
    assert guards.live_ceilings is None
    assert guards.live_facts is None
    assert collector._terms == policy_terms_from_settings(defaults, unkeyed=rig.unkeyed)
    assert (
        collector._offline.content_hash
        == RiskLimitSet.from_values(
            defaults.values, status=LimitSetStatus.REGISTRY_DEFAULT
        ).content_hash
    )
    assert collector._authorization is None  # a virtual book never reads LIVE consent


def test_an_unknown_unkeyed_age_closes_its_gate(
    runtime: VirtualAccountRuntime, defaults: Settings
) -> None:
    """A None age is unknown, never open: without an operating-facts age the entry closes."""
    rig = _rig(runtime)
    unknown = UnkeyedTerms(
        max_price_age_ns=rig.unkeyed.max_price_age_ns,
        stop_slippage_bps=rig.unkeyed.stop_slippage_bps,
        entry_slippage_bps=rig.unkeyed.entry_slippage_bps,
        operating_max_age_ns=None,
        bracket_max_age_ns=rig.unkeyed.bracket_max_age_ns,
        schedule_max_age_ns=rig.unkeyed.schedule_max_age_ns,
        integrity_enabled=rig.unkeyed.integrity_enabled,
        integrity_max_age_ns=rig.unkeyed.integrity_max_age_ns,
    )
    engine = build_risk_engine(defaults, runtime, unkeyed=unknown, **rig.ports)
    answer = asyncio.run(engine.dry_run(rig.intent))
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert RiskCode.CALC_FAILURE in answer.verdict.reason_codes


@pytest.mark.parametrize(
    "field",
    ["max_price_age_ns", "stop_slippage_bps", "operating_max_age_ns", "integrity_enabled"],
)
def test_unkeyed_terms_and_the_root_refuse_inexact_values(
    runtime: VirtualAccountRuntime, defaults: Settings, field: str
) -> None:
    good = _rig_free_unkeyed()
    wrong: dict[str, object] = {
        "max_price_age_ns": True,
        "stop_slippage_bps": 0.0,
        "operating_max_age_ns": "10",
        "integrity_enabled": 0,
    }
    given = {item.name: getattr(good, item.name) for item in fields(UnkeyedTerms)}
    with pytest.raises(TypeError, match="unkeyed terms"):
        UnkeyedTerms(**{**given, field: wrong[field]})
    with pytest.raises(TypeError, match="exact Settings"):
        policy_terms_from_settings(defaults.values, unkeyed=good)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="exact Settings"):
        build_risk_engine(defaults, object(), unkeyed=good, **_rig(runtime).ports)  # type: ignore[arg-type]


# --- decision D8: the release identity -----------------------------------------------------------


def _copy_sources(target: Path) -> None:
    for folder, pattern in RISK_RELEASE_SOURCES:
        (target / folder).mkdir(parents=True)
        for path in (SOURCE_ROOT / folder).glob(pattern):
            shutil.copyfile(path, target / folder / path.name)


def _oracle(root: Path) -> str:
    """The identity recomputed here: each file's path, length and bytes in path order."""
    paths = sorted(
        (path.relative_to(root).as_posix(), path)
        for path in [
            *(root / "trader_domain").glob("risk_*.py"),
            *(root / "trader" / "risk").glob("*.py"),
        ]
    )
    digest = hashlib.sha256()
    for name, path in paths:
        data = path.read_bytes()
        digest.update(f"{name}\0{len(data)}\0".encode())
        digest.update(data)
    return digest.hexdigest()


def test_the_release_identity_names_the_risk_sources_of_the_running_tree() -> None:
    identity = risk_release_sha256()
    assert len(identity) == 64
    assert int(identity, 16) >= 0
    assert identity == _oracle(SOURCE_ROOT) == risk_release_sha256(SOURCE_ROOT)
    assert RISK_RELEASE_SOURCES == (("trader_domain", "risk_*.py"), ("trader/risk", "*.py"))


def test_the_release_identity_follows_every_risk_source_byte_and_nothing_else(
    tmp_path: Path,
) -> None:
    root = tmp_path / "src"
    _copy_sources(root)
    original = risk_release_sha256(root)
    assert original == risk_release_sha256()  # the copy is the same release
    (root / "trader_domain" / "candles.py").write_bytes(b"# not a risk source\n")
    (root / "trader" / "risk" / "notes.txt").write_bytes(b"not python\n")
    assert risk_release_sha256(root) == original
    engine = root / "trader" / "risk" / "engine.py"
    text = engine.read_bytes()
    engine.write_bytes(text + b"\n")
    assert risk_release_sha256(root) != original
    engine.write_bytes(text)
    assert risk_release_sha256(root) == original
    book = root / "trader_domain" / "risk_book.py"
    book.rename(root / "trader_domain" / "risk_book2.py")
    assert risk_release_sha256(root) != original  # a renamed file is another release


def test_the_release_identity_refuses_a_tree_without_risk_sources(tmp_path: Path) -> None:
    (tmp_path / "trader_domain").mkdir()
    (tmp_path / "trader" / "risk").mkdir(parents=True)
    (tmp_path / "trader" / "risk" / "engine.py").write_bytes(b"")
    with pytest.raises(ValueError, match="no risk_"):
        risk_release_sha256(tmp_path)
