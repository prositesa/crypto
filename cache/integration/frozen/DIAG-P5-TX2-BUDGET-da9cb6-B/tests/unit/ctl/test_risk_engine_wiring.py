"""The risk composition root on the native virtual runtime (task R11-C6; P4:1119, 476).

``build_risk_engine`` wires RiskEngine and the C5 RiskCollector from the settings over the
runtime's own account, configured fees, virtual guard, synthetic brackets and owned clock;
``policy_terms_from_settings`` reads every Phase 4 key a decision uses; ``risk_release_sha256``
is decision D8. Linux: the native factory imports fcntl, and no platform skip hides that.

The hub's projections, the operating facts and Stage A are the entry fixture retimed to the
runtime's own corrected time (their producers are R12's and later). The rig also injects the
fixture's leverage bound and states the fixture's unkeyed terms, so these tests keep proving the
injected path; the production defaults (the book's ``PaperLeverageBound``, gap G1, and decision
D13's terms, gap G2) are proven at the end of this module and, together, in
test_paper_engine_end_to_end.py.
"""

import asyncio
import hashlib
import shutil
from dataclasses import dataclass, fields, replace
from decimal import Decimal
from pathlib import Path
from types import MappingProxyType
from typing import Any

import pytest

import trader.risk as risk_package
from tests.conftest import PROJECT_ROOT
from tests.unit.config.support import HUMAN, SYSTEM, row, valid_bootstrap
from tests.unit.config.test_risk_keys import LIMIT_NAMES, PHASE_4_NAMES
from tests.unit.ctl import test_paper_config_wiring as wiring
from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.fakes import (
    FakeIntegritySource,
    FakeOperatingReader,
    FakeOutcomeReader,
    StaticLeverage,
    venue_sources_of,
)
from tests.unit.risk.family_support import FamilyCase
from tests.unit.risk.gate_support import retimed_entry_case
from tests.unit.risk.input_support import make_outcome
from tests.unit.risk.test_collector import FixedStageA, _collect, _collector, _repository, _terms
from tests.unit.risk.test_determinism import golden_case
from tests.unit.risk.test_engine_app import _preview
from trader.admin.ctl import virtual_account as native
from trader.admin.ctl.virtual_account import (
    D13_ENTRY_SLIPPAGE_BPS,
    D13_INTEGRITY_ENABLED,
    D13_STOP_SLIPPAGE_BPS,
    D13_TIER_TABLE_MAX_AGE_MS,
    RISK_ENGINE_VERSION,
    RISK_RELEASE_SOURCES,
    UnkeyedTerms,
    VirtualAccountRuntime,
    build_risk_engine,
    policy_terms_from_settings,
    risk_release_sha256,
    unkeyed_terms_from_settings,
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
from trader.risk.paper_leverage import PaperLeverageBound
from trader_domain.contract_family import ContractFamily
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import (
    GuardLeverageBound,
    GuardSource,
    IntegrityFact,
    synthetic_paper_table,
)
from trader_domain.risk_intent import LiveStage, RiskBook, TradeIntent
from trader_domain.risk_limits import METHOD_KEYS, LimitSetStatus, RiskLimitSet, RiskMethod
from trader_domain.risk_records import content_hash
from trader_domain.risk_stats import clusters
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.venues import VenueId

D = Decimal
BOOK = RiskBook.SIMULATION
BOOKS = (RiskBook.SIMULATION, RiskBook.PAPER)
BINANCE = VenueId.BINANCE
APPROVED = {VerdictDecision.APPROVED, VerdictDecision.APPROVED_CLIPPED}
SOURCE_ROOT = PROJECT_ROOT / "src"
MS, S = 1_000_000, 1_000_000_000


def _runtime(rows: tuple[ConfigRow, ...] = (), book: RiskBook = BOOK) -> VirtualAccountRuntime:
    """The native runtime of ``book`` and ``rows`` (the real loader, SystemClock)."""
    args, _transport = wiring._args(rows=rows, book=book)
    return asyncio.run(native.build_virtual_account_runtime(**args))


def _settings(rows: tuple[ConfigRow, ...] = ()) -> Settings:
    """The settings the native factory loads from the same bootstrap and ``rows``."""
    return build_settings(valid_bootstrap(), rows)


@pytest.fixture(scope="module")
def runtime() -> VirtualAccountRuntime:
    return _runtime()


@pytest.fixture(scope="module")
def paper_runtime() -> VirtualAccountRuntime:
    return _runtime(book=RiskBook.PAPER)


@pytest.fixture(params=BOOKS, ids=[book.value for book in BOOKS])
def book_runtime(request: pytest.FixtureRequest) -> VirtualAccountRuntime:
    """The SIMULATION runtime, then the PAPER one (the factory's default book)."""
    name = "runtime" if request.param is RiskBook.SIMULATION else "paper_runtime"
    built = request.getfixturevalue(name)
    assert type(built) is VirtualAccountRuntime
    assert built.genesis.book is request.param
    return built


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
    """One entry of the runtime's book and the injected ports that answer it at its time."""

    case: FamilyCase
    intent: TradeIntent
    unkeyed: UnkeyedTerms
    ports: dict[str, Any]


def _rig(runtime: VirtualAccountRuntime, base: FamilyCase | None = None) -> Rig:
    """The entry fixture (or the flat manual PAPER case ``base``) retimed to the runtime's own
    corrected time, in the runtime's book; Stage A reads that same owned clock (it pins the
    moment); the injected leverage bound is the fixture's."""
    book = runtime.genesis.book
    clock = RepositoryClock(runtime.clock_bundle.repository)
    moment = clock.now_utc_ns()
    assert moment is not None
    paper = retimed_entry_case(
        entry_case() if base is None else base, now_utc_ns=moment - moment % 1_000_000
    )
    intent = paper[0].model_copy(update={"book": book})
    inputs = paper[1].model_copy(update={"book": book})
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


def _collector_of(engine: RiskEngine) -> RiskCollector:
    collector = engine._source
    assert type(collector) is RiskCollector
    return collector


def _packet(
    runtime: VirtualAccountRuntime, engine: RiskEngine, intent: TradeIntent
) -> PreviewPacket:
    snapshot = runtime.clock_bundle.repository.read(intent.book)
    assert snapshot is not None
    return asyncio.run(_collector_of(engine).collect(intent, snapshot.stamp))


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


def _with_cluster_rho(case: FamilyCase, rho: Decimal) -> FamilyCase:
    """``case`` under a method whose ``risk.inv.cluster_rho`` is ``rho`` (the derived graph is
    computed under the same method, as L0 requires) with the book terms' clusters at it."""
    policy, derived = case[5], case[4]
    method = policy.method.model_copy(update={"cluster_rho": rho})
    derived = replace(derived, cvar_model=replace(derived.cvar_model, method=method))
    terms = replace(policy.book_terms, clusters=clusters(derived.cvar_model.matrix, threshold=rho))
    return (*case[:4], derived, replace(policy, method=method, book_terms=terms))


@pytest.mark.parametrize(
    ("rho", "expected"),
    [(D("0.60"), (("BTC", "ETH"), ("XRP",))), (D("0.85"), (("BTC",), ("ETH",), ("XRP",)))],
    ids=["registry-0.60", "above-btc-eth-0.85"],
)
def test_the_collected_clusters_are_cut_at_the_terms_own_cluster_rho(
    rho: Decimal, expected: tuple[tuple[str, ...], ...]
) -> None:
    """The collector cuts the Stage A matrix at ``terms.method.cluster_rho``, not at the
    registry's .60: BTC and ETH (rho .8) are one cluster at .60 and two at .85. Each partition
    is the one L0 recomputes, so neither entry is refused STATS_UNAVAILABLE."""
    case = _with_cluster_rho(golden_case(), rho)
    policy = case[5]
    configured = _terms(replace(policy, book_terms=replace(policy.book_terms, clusters=())))
    assert configured.book_terms.clusters == ()
    repository = _repository(case)
    collector = _collector(repository, case, terms=configured)
    packet = _collect(repository, collector, case[0])
    assert packet.policy is not None
    assert packet.policy.book_terms.clusters == expected
    answer = _preview(repository, collector, case[0])
    assert answer.verdict.decision in APPROVED, answer.verdict.reason_codes
    assert RiskCode.STATS_UNAVAILABLE not in answer.verdict.reason_codes


def test_the_settings_keys_become_the_terms_in_their_units(defaults: Settings) -> None:
    """Milliseconds and seconds become nanoseconds; the method is RiskMethod.from_values of the
    same settings; the fixed terms are the closed or neutral ones the docstring names."""
    get = defaults.get
    unkeyed = _rig_free_unkeyed()
    terms = policy_terms_from_settings(defaults, unkeyed=unkeyed)
    assert terms.intent_ttl_ns == get(keys.EXEC_INTENT_TTL_S) * S == 60 * S
    assert terms.verdict_max_age_ns == get(keys.EXEC_RISK_MAX_VERDICT_AGE_MS) * MS == 30_000 * MS
    assert terms.max_guard_age_ns == get(keys.RISK_GUARD_FACTS_MAX_AGE_MS) * MS == 10_000 * MS
    assert terms.authority_margin_ns == get(keys.RISK_GUARD_AUTHORITY_MARGIN_MS) * MS
    assert terms.fence_margin == get(keys.RISK_GUARD_FENCE_MARGIN) == D("0.02")
    assert terms.book_terms.max_account_age_ns == get(keys.RECON_ACCOUNT_MAX_AGE_MS) * MS
    assert terms.book_terms.max_price_age_ns == unkeyed.max_price_age_ns == 7 * S
    gates = terms.gate_policy
    assert gates is not None
    assert gates.instrument_max_age_ns == get(keys.DATA_MAX_AGE_INSTRUMENT_SPEC_MS) * MS
    assert gates.depth_snapshot_max_age_ns == get(keys.DATA_MAX_AGE_DEPTH_SNAPSHOT_MS) * MS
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


# --- changing one key changes its own term and the policy hash -------------------------------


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


def _term_values(settings: Settings) -> dict[str, object]:
    """Every term of the settings' PolicyTerms by its path; the book terms and the gate policy
    are spread into their own fields (``book_terms.max_account_age_ns``, ...)."""
    terms = policy_terms_from_settings(settings, unkeyed=_rig_free_unkeyed())
    values: dict[str, object] = {}
    for item in fields(PolicyTerms):
        value = getattr(terms, item.name)
        if item.name in ("book_terms", "gate_policy"):
            assert value is not None
            values.update(
                {f"{item.name}.{inner.name}": getattr(value, inner.name) for inner in fields(value)}
            )
        else:
            values[item.name] = value
    return values


ROW_CHANGES: tuple[tuple[AnyKey, str, str, object], ...] = (
    (keys.EXEC_INTENT_TTL_S, "61", "intent_ttl_ns", 61 * S),
    (keys.EXEC_RISK_MAX_VERDICT_AGE_MS, "5001", "verdict_max_age_ns", 5001 * MS),
    (keys.RISK_GUARD_FACTS_MAX_AGE_MS, "3001", "max_guard_age_ns", 3001 * MS),
    (keys.RISK_GUARD_AUTHORITY_MARGIN_MS, "2001", "authority_margin_ns", 2001 * MS),
    (keys.RISK_GUARD_FENCE_MARGIN, '"0.03"', "fence_margin", D("0.03")),
    (keys.RECON_ACCOUNT_MAX_AGE_MS, "10001", "book_terms.max_account_age_ns", 10001 * MS),
    (
        keys.DATA_MAX_AGE_INSTRUMENT_SPEC_MS,
        "3600001",
        "gate_policy.instrument_max_age_ns",
        3600001 * MS,
    ),
    # rule 10: at most the verdict age, which is 5000 too by default (a swap would not show)
    (
        keys.DATA_MAX_AGE_DEPTH_SNAPSHOT_MS,
        "4999",
        "gate_policy.depth_snapshot_max_age_ns",
        4999 * MS,
    ),
)


@pytest.mark.parametrize(
    ("key", "text", "path", "value"), ROW_CHANGES, ids=[key.name for key, *_ in ROW_CHANGES]
)
def test_changing_one_control_key_changes_the_policy_hash(
    defaults: Settings, key: AnyKey, text: str, path: str, value: object
) -> None:
    """Each class-H key the terms read, changed by one HUMAN row, changes exactly its own term,
    to the row's value in nanoseconds, and with it the policy hash."""
    changed = _settings((row(key, text, actor=HUMAN),))
    assert changed.version_of(key) == 1
    before, after = _term_values(defaults), _term_values(changed)
    assert {name for name in before if before[name] != after[name]} == {path}
    assert after[path] == value
    assert type(after[path]) is type(value)
    assert _policy_hash(changed) != _policy_hash(defaults)
    assert _policy_hash(_settings()) == _policy_hash(defaults)  # the hash is a function of them


def _another(value: object) -> object:
    """A different valid value of a method constant: one more for a count, half a ratio."""
    if type(value) is int:
        return value + 1
    assert type(value) is Decimal
    return value / 2


def _with_value(settings: Settings, name: str, value: object) -> Settings:
    """``settings`` rebuilt with one value changed (a class-C constant takes no row)."""
    return Settings(
        bootstrap=settings.bootstrap,
        values=MappingProxyType({**settings.values, name: value}),
        versions=settings.versions,
    )


METHOD_NAMES = sorted(name for name in METHOD_KEYS if name != "risk.inv.stats_timeframe")
"""Every method constant but the timeframe, whose one valid value is 1h."""


@pytest.mark.parametrize("name", METHOD_NAMES)
def test_changing_one_method_constant_changes_the_policy_hash(
    defaults: Settings, name: str
) -> None:
    """A class-C constant takes no row (a software release changes it), so the settings are
    rebuilt with one value changed: the method, and with it the policy hash, follow it."""
    changed = _with_value(defaults, name, _another(defaults.values[name]))
    terms = policy_terms_from_settings(changed, unkeyed=_rig_free_unkeyed())
    assert getattr(terms.method, METHOD_KEYS[name]) == changed.values[name]
    assert terms.funding_intervals == terms.method.funding_intervals
    assert _policy_hash(changed) != _policy_hash(defaults)


OTHER_SETTINGS: tuple[tuple[AnyKey, str], ...] = (
    (keys.PAPER_STARTING_EQUITY_USD, '"25000"'),
    (keys.PAPER_FEE_TAKER_RATE, '"0.0004"'),
    (keys.PAPER_FEE_MAKER_RATE, '"0.0001"'),
    (keys.RISK_MAX_OPEN_POSITIONS, "7"),
    (keys.EXEC_INTENT_TTL_S, "61"),
)


def test_every_non_limit_phase_4_key_is_changed_by_a_test_here() -> None:
    """K8's companion: K8 finds a read of each key in production code, and each key that is no
    hard limit (the limits reach the terms through RiskLimitSet.from_values and its content
    hash) is changed by a test of this module, so its read reaches a decision term. The
    timeframe is the one exception: its one valid value is 1h."""
    changed = {key.name for key, *_ in ROW_CHANGES}
    changed |= {key.name for key, _ in OTHER_SETTINGS if key.name.startswith("paper.")}
    changed |= set(METHOD_NAMES) | {"risk.inv.stats_timeframe"}
    assert changed == set(PHASE_4_NAMES) - set(LIMIT_NAMES)


# --- one configuration, never two --------------------------------------------------------------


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


def test_a_runtime_built_from_other_method_constants_is_refused(
    runtime: VirtualAccountRuntime, defaults: Settings
) -> None:
    """Settings whose one method constant differs from the runtime's (another release) agree
    with it on every key with a row, and are still refused: the method is matched too."""
    name = "risk.inv.cvar_alpha"
    changed = _with_value(defaults, name, _another(defaults.values[name]))
    rig = _rig(runtime)
    with pytest.raises(ValueError, match="built from other settings"):
        _engine(changed, runtime, rig)


def test_settings_with_a_limit_row_the_runtime_lacks_are_refused(
    runtime: VirtualAccountRuntime, defaults: Settings
) -> None:
    """A HUMAN row that sets a hard limit to its default value leaves the content hash as it is
    but makes the set USER_SET; the runtime loaded without that row holds REGISTRY_DEFAULT, so
    the statuses differ and the settings are another configuration."""
    current = defaults.get(keys.RISK_MAX_OPEN_POSITIONS)
    settings = _settings((row(keys.RISK_MAX_OPEN_POSITIONS, str(current), actor=HUMAN),))
    same = RiskLimitSet.from_values(settings.values, status=LimitSetStatus.USER_SET)
    default = RiskLimitSet.from_values(defaults.values, status=LimitSetStatus.REGISTRY_DEFAULT)
    assert same.content_hash == default.content_hash
    rig = _rig(runtime)
    with pytest.raises(ValueError, match="built from other settings"):
        _engine(settings, runtime, rig)


def _configured_limits(runtime: VirtualAccountRuntime) -> RiskLimitSet:
    """The hard limits of the runtime's configured model (its own status included)."""
    configuration = runtime.configuration
    assert configuration is not None
    selection = configuration.risk_selection()
    assert selection is not None
    return selection.configured_limits


def test_a_runtime_and_settings_of_the_same_rows_compose_and_carry_their_limits() -> None:
    """The same HUMAN limit rows in both: the engine composes, and its limit set is the user's,
    equal to the runtime's configured limits (another hash than the defaults, USER_SET); the
    SYSTEM paper rows are read the same way."""
    rows = (
        row(keys.RISK_MAX_OPEN_POSITIONS, "7", actor=HUMAN),
        row(keys.RISK_MAX_RISK_PER_TRADE_FRACTION, '"0.004"', actor=HUMAN),
        row(keys.PAPER_STARTING_EQUITY_USD, '"25000"', actor=SYSTEM),
    )
    runtime = _runtime(rows)
    settings = _settings(rows)
    rig = _rig(runtime)
    collector = _collector_of(_engine(settings, runtime, rig))
    limits = collector._offline
    assert limits.max_open_positions == 7
    assert limits.max_risk_per_trade_fraction == D("0.004")
    assert limits.status is LimitSetStatus.USER_SET
    configured = _configured_limits(runtime)
    assert limits == configured
    assert limits.content_hash == configured.content_hash
    default = RiskLimitSet.from_values(_settings().values, status=LimitSetStatus.REGISTRY_DEFAULT)
    assert limits.content_hash != default.content_hash
    assert runtime.genesis.genesis.starting_equity_usd == D(25000)
    # Another value of the same limit is USER_SET too: only the content hash tells them apart.
    other = _settings((row(keys.RISK_MAX_OPEN_POSITIONS, "6", actor=HUMAN), *rows[1:]))
    with pytest.raises(ValueError, match="built from other settings"):
        _engine(other, runtime, rig)


def test_a_non_limit_row_keeps_the_registry_default_status() -> None:
    """Rows of a paper key and of a control are no limit rows: the set stays REGISTRY_DEFAULT,
    as the runtime's configured limits are, and the verdict says so."""
    rows = (
        row(keys.PAPER_STARTING_EQUITY_USD, '"25000"', actor=SYSTEM),
        row(keys.EXEC_INTENT_TTL_S, "61", actor=HUMAN),
    )
    runtime = _runtime(rows)
    settings = _settings(rows)
    rig = _rig(runtime)
    engine = _engine(settings, runtime, rig)
    limits = _collector_of(engine)._offline
    assert limits.status is LimitSetStatus.REGISTRY_DEFAULT
    assert limits == _configured_limits(runtime)
    verdict = asyncio.run(engine.dry_run(rig.intent)).verdict
    assert verdict.decision in APPROVED, verdict.reason_codes
    assert verdict.limit_set_status is LimitSetStatus.REGISTRY_DEFAULT


def test_a_runtime_without_an_active_configured_model_is_refused(
    runtime: VirtualAccountRuntime, defaults: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = _rig(runtime)
    repository = runtime.clock_bundle.repository
    monkeypatch.setattr(repository, "paper_configuration", lambda _book: None)
    with pytest.raises(PaperConfigurationUnavailable, match="no active configured model"):
        _engine(defaults, runtime, rig)


# --- the runtime's own ports and the injected ones ------------------------------------------------


def test_the_engine_reads_the_runtimes_own_sources_and_the_owned_listings_by_default(
    book_runtime: VirtualAccountRuntime, defaults: Settings
) -> None:
    """Without an injected listing the instruments are the owned native risk listings of the
    runtime's own market source; the account, fees, guard, brackets and clock are the
    runtime's; each injected port sits in its own slot; Binance is the one venue; the limits
    and terms are the settings'. The guard and the leverage bound are keyed by the runtime's
    own book, so a PAPER entry is APPROVED as a SIMULATION one is."""
    runtime = book_runtime
    book = runtime.genesis.book
    rig = _rig(runtime)
    ports = {name: port for name, port in rig.ports.items() if name != "instruments"}
    engine = build_risk_engine(defaults, runtime, unkeyed=rig.unkeyed, **ports)
    repository = runtime.clock_bundle.repository
    assert engine._repository is repository
    collector = _collector_of(engine)
    assert tuple(collector._venues) == (BINANCE,)
    venue = collector._venues[BINANCE]
    assert venue.account is runtime.account
    assert venue.fees is runtime.configuration
    assert type(venue.instruments) is OwnedInstruments
    assert venue.instruments._controller is repository.market_source()
    assert type(venue.brackets) is SyntheticBrackets
    assert venue.brackets._instruments is venue.instruments
    for name in ("quotes", "funding", "status", "candles", "depth", "sessions", "integrity"):
        assert getattr(venue, name) is rig.ports[name], name
    assert collector._operating is rig.ports["operating"]
    assert collector._stage_a is rig.ports["stage_a"]
    assert collector._outcomes is None
    assert type(collector._clock) is RepositoryClock
    assert collector._clock._repository is repository
    guards = collector._guards
    assert dict(guards.virtual or {}) == {book: runtime.guard}
    assert dict(guards.virtual_leverage or {}) == {book: rig.ports["leverage"]}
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
    verdict = asyncio.run(_engine(defaults, runtime, rig).dry_run(rig.intent)).verdict
    assert verdict.book is book
    assert verdict.decision in APPROVED, verdict.reason_codes


def test_the_injected_outcomes_reach_the_loss_chasing_rule(
    runtime: VirtualAccountRuntime, defaults: Settings
) -> None:
    """The injected OutcomeReader is the collector's: two recent losses of the same instrument
    in this book, each risking less than the entry, make it a loss chase (INV_LOSS_CHASING),
    where the same entry without them is APPROVED (the dry-run test above)."""
    rig = _rig(runtime)
    now = rig.case[1].now_utc_ns
    losses = tuple(
        make_outcome(
            trade_ref=f"trd_{index:026d}",
            book=BOOK,
            symbol=rig.intent.symbol,
            venue=rig.intent.venue,
            quantity=D("0.0005"),
            risk_fraction=D("0.00001"),
            r_net=D(-1),
            pnl_net=D("-0.1"),
            opened_utc_ns=now - 120 * S + index,
            closed_utc_ns=now - 60 * S + index,
        )
        for index in (2, 1)
    )
    reader = FakeOutcomeReader(losses)
    engine = build_risk_engine(defaults, runtime, unkeyed=rig.unkeyed, outcomes=reader, **rig.ports)
    assert _collector_of(engine)._outcomes is reader
    verdict = asyncio.run(engine.dry_run(rig.intent)).verdict
    assert verdict.decision is VerdictDecision.REJECTED
    assert verdict.reason_codes == (RiskCode.INV_LOSS_CHASING,)


@pytest.mark.parametrize("flagged", [False, True], ids=["clean", "flagged"])
def test_an_active_integrity_gate_reads_the_injected_integrity_port(
    runtime: VirtualAccountRuntime, defaults: Settings, flagged: bool
) -> None:
    """With the integrity gate on (the caller's stated policy), the entry is judged on the
    injected port's fact: APPROVED on a fresh clean one, REJECTED on a flagged one."""
    rig = _rig(runtime)
    active = replace(rig.unkeyed, integrity_enabled=True, integrity_max_age_ns=8 * S)
    fact = IntegrityFact(
        symbol=rig.intent.symbol, flagged=flagged, as_of_utc_ns=rig.case[1].now_utc_ns
    )
    ports = {**rig.ports, "integrity": FakeIntegritySource({rig.intent.instrument_key: fact})}
    engine = build_risk_engine(defaults, runtime, unkeyed=active, **ports)
    verdict = asyncio.run(engine.dry_run(rig.intent)).verdict
    if flagged:
        assert verdict.decision is VerdictDecision.REJECTED
        assert RiskCode.CALC_FAILURE in verdict.reason_codes
    else:
        assert verdict.decision in APPROVED, verdict.reason_codes


def test_an_unknown_unkeyed_age_closes_its_gate(
    runtime: VirtualAccountRuntime, defaults: Settings
) -> None:
    """A None age is unknown, never open: without an operating-facts age the entry closes."""
    rig = _rig(runtime)
    unknown = replace(rig.unkeyed, operating_max_age_ns=None)
    engine = build_risk_engine(defaults, runtime, unkeyed=unknown, **rig.ports)
    answer = asyncio.run(engine.dry_run(rig.intent))
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert RiskCode.CALC_FAILURE in answer.verdict.reason_codes


INEXACT: dict[str, object] = {
    "max_price_age_ns": True,
    "stop_slippage_bps": 0.0,
    "entry_slippage_bps": 1.5,
    "operating_max_age_ns": "10",
    "bracket_max_age_ns": True,
    "schedule_max_age_ns": 1.0,
    "integrity_enabled": 0,
    "integrity_max_age_ns": "1",
}
"""One inexact value for each unkeyed term."""


@pytest.mark.parametrize("field", sorted(INEXACT))
def test_unkeyed_terms_and_the_root_refuse_inexact_values(
    runtime: VirtualAccountRuntime, defaults: Settings, field: str
) -> None:
    good = _rig_free_unkeyed()
    assert set(INEXACT) == {item.name for item in fields(UnkeyedTerms)}
    given = {item.name: getattr(good, item.name) for item in fields(UnkeyedTerms)}
    with pytest.raises(TypeError, match="unkeyed terms"):
        UnkeyedTerms(**{**given, field: INEXACT[field]})
    with pytest.raises(TypeError, match="exact Settings and UnkeyedTerms"):
        policy_terms_from_settings(defaults.values, unkeyed=good)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="exact Settings and UnkeyedTerms"):
        policy_terms_from_settings(defaults, unkeyed=object())  # type: ignore[arg-type]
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


def test_the_release_identity_refuses_split_source_trees(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """By default both packages must come from one tree: trader.risk imported from elsewhere
    would name a release whose sources are not the running ones."""
    elsewhere = tmp_path / "other" / "trader" / "risk" / "__init__.py"
    monkeypatch.setattr(risk_package, "__file__", str(elsewhere))
    with pytest.raises(ValueError, match="different source trees"):
        risk_release_sha256()


def test_the_built_engine_binds_the_release_identity_of_its_sources(defaults: Settings) -> None:
    """Decision D8: the root passes ``risk_release_sha256()`` as the engine's release, so the
    composed engine's executable answer binds a decision context; without the release every
    evaluate would be refused CALC_FAILURE (R11-C7). A fresh runtime: the module one ages
    while the other tests run, and an executable answer needs current facts."""
    runtime = _runtime()
    rig = _rig(runtime)
    engine = _engine(defaults, runtime, rig)
    assert engine._release == risk_release_sha256()
    answer = asyncio.run(engine.evaluate(rig.intent))
    assert answer.verdict.decision in APPROVED, answer.verdict.reason_codes
    assert answer.verdict.dry_run is False
    assert answer.approval is not None


# --- gap G1: the book's own virtual leverage bound -----------------------------------------------


def test_without_an_injected_bound_the_book_reads_its_own_virtual_bound(
    book_runtime: VirtualAccountRuntime, defaults: Settings
) -> None:
    """``leverage`` omitted: the root wires the book's PaperLeverageBound over the runtime's own
    guard, the SAME synthetic brackets the venue gives L0 and the SAME owned clock the
    collector pins with. The collected policy carries its answer, judged at the pin: the
    synthetic USD-M crypto table's highest rate .05 (it covers every order of that table),
    that table's sha256, L_max 50 (the offline LEVERAGE ceiling); the entry is APPROVED."""
    runtime = book_runtime
    book = runtime.genesis.book
    rig = _rig(runtime)
    ports = {name: port for name, port in rig.ports.items() if name != "leverage"}
    engine = build_risk_engine(defaults, runtime, unkeyed=rig.unkeyed, **ports)
    collector = _collector_of(engine)
    bounds = dict(collector._guards.virtual_leverage or {})
    assert list(bounds) == [book]
    source = bounds[book]
    assert type(source) is PaperLeverageBound
    assert source._book is book
    assert source._guard is runtime.guard
    assert source._brackets is collector._venues[BINANCE].brackets
    assert source._clock is collector._clock
    packet = _packet(runtime, engine, rig.intent)
    assert packet.policy is not None
    bound = packet.policy.guard_leverage
    assert bound is not None
    table = synthetic_paper_table(rig.intent.instrument_key, ContractFamily.CRYPTO_PERPETUAL)
    assert table is not None
    assert (bound.key, bound.m_eff, bound.max_leverage) == (
        rig.intent.instrument_key,
        D("0.050"),
        50,
    )
    assert bound.bracket_sha256 == content_hash(table)
    assert 0 <= packet.inputs.now_utc_ns - bound.as_of_utc_ns <= collector._terms.max_guard_age_ns
    verdict = asyncio.run(engine.dry_run(rig.intent)).verdict
    assert verdict.decision in APPROVED, verdict.reason_codes


def test_one_engine_reads_its_bound_afresh_for_each_collect(
    runtime: VirtualAccountRuntime, defaults: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One engine serves many decisions with its ONE PaperLeverageBound, so every collect reads
    it anew. The owned clock (the collector's, the bound's and Stage A's RepositoryClock) is
    moved 1 s on for the second collect: its bound carries that later reading, judged at its own
    pin, so it never ages out (``risk.guard.facts_max_age_ms`` 10 s) while the engine lives."""
    rig = _rig(runtime)
    ports = {name: port for name, port in rig.ports.items() if name != "leverage"}
    engine = build_risk_engine(defaults, runtime, unkeyed=rig.unkeyed, **ports)
    offset = [0]
    owned = RepositoryClock.now_utc_ns

    def moved(clock: RepositoryClock) -> int | None:
        reading = owned(clock)
        return None if reading is None else reading + offset[0]

    monkeypatch.setattr(RepositoryClock, "now_utc_ns", moved)
    first = _packet(runtime, engine, rig.intent)
    offset[0] = S
    second = _packet(runtime, engine, rig.intent)
    age = _collector_of(engine)._terms.max_guard_age_ns
    bounds: list[GuardLeverageBound] = []
    for packet in (first, second):
        assert packet.policy is not None
        bound = packet.policy.guard_leverage
        assert bound is not None
        assert 0 <= packet.inputs.now_utc_ns - bound.as_of_utc_ns <= age
        bounds.append(bound)
    assert bounds[1].as_of_utc_ns - bounds[0].as_of_utc_ns >= S
    assert bounds[1].model_copy(update={"as_of_utc_ns": bounds[0].as_of_utc_ns}) == bounds[0]


def test_a_runtime_without_a_registered_guard_builds_a_closed_engine(
    runtime: VirtualAccountRuntime, defaults: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A guard owner not registered in the current root (``paper_guard`` None) gives no guard
    and no derived bound: the engine is still built, and it closes every entry (CALC_FAILURE,
    the guard source unknown), never a default guard or bound."""
    rig = _rig(runtime)
    monkeypatch.setattr(runtime.clock_bundle.repository, "paper_guard", lambda _book: None)
    assert runtime.guard is None
    ports = {name: port for name, port in rig.ports.items() if name != "leverage"}
    engine = build_risk_engine(defaults, runtime, unkeyed=rig.unkeyed, **ports)
    guards = _collector_of(engine)._guards
    assert dict(guards.virtual or {}) == {}
    assert dict(guards.virtual_leverage or {}) == {}
    packet = _packet(runtime, engine, rig.intent)
    assert packet.policy is not None
    assert (packet.policy.guard, packet.policy.guard_leverage) == (None, None)
    verdict = asyncio.run(engine.dry_run(rig.intent)).verdict
    assert verdict.decision is VerdictDecision.REJECTED
    assert RiskCode.CALC_FAILURE in verdict.reason_codes


# --- gap G2: decision D13, the unkeyed terms from the settings ------------------------------------

D13_DEFAULTS: tuple[tuple[AnyKey, int], ...] = (
    (keys.DATA_MAX_AGE_MARK_MS, 4000),
    (keys.DATA_MAX_AGE_MARK_REST_MS, 6000),
    (keys.RECON_ACCOUNT_MAX_AGE_MS, 10_000),
    # risk.guard.facts_max_age_ms: 10_000 since GUARD-AGE-10S-20261121, pinned by name in
    # tests/unit/config/test_risk_keys.py OTHER_DEFAULTS.
    (keys.DATA_MAX_AGE_INSTRUMENT_SPEC_MS, 3_600_000),
)
"""The registry defaults of the keys D13 reads, stated (milliseconds)."""


def test_decision_d13_gives_each_unkeyed_term_from_its_keys_or_its_constant(
    defaults: Settings,
) -> None:
    """From the default settings: the price age is the shorter mark age (4 s, not the REST
    6 s), the operating age the shorter of the account and the guard-facts ages (10 s each since
    GUARD-AGE-10S-20261121; 3 s before), the
    schedule age the instrument metadata age (1 h) and the bracket age the shorter of it and
    the guard's tier-table age (1 h too), the slippages 20 and 15 bps, the integrity gate
    inactive with no age. Omitting ``unkeyed`` is stating exactly these."""
    for key, value in D13_DEFAULTS:
        assert defaults.get(key) == value, key.name
    terms = unkeyed_terms_from_settings(defaults)
    assert terms == UnkeyedTerms(
        max_price_age_ns=4000 * MS,
        stop_slippage_bps=D(20),
        entry_slippage_bps=D(15),
        operating_max_age_ns=10_000 * MS,
        bracket_max_age_ns=3_600_000 * MS,
        schedule_max_age_ns=3_600_000 * MS,
        integrity_enabled=False,
        integrity_max_age_ns=None,
    )
    assert type(terms.stop_slippage_bps) is Decimal
    assert type(terms.entry_slippage_bps) is Decimal
    assert policy_terms_from_settings(defaults) == policy_terms_from_settings(
        defaults, unkeyed=terms
    )
    stated = policy_terms_from_settings(defaults, unkeyed=_rig_free_unkeyed())
    assert stated != policy_terms_from_settings(defaults)  # a stated term still wins


def _d13_values(settings: Settings) -> dict[str, object]:
    """``_term_values`` of the settings' D13 terms (no stated unkeyed term)."""
    terms = policy_terms_from_settings(settings)
    values: dict[str, object] = {}
    for item in fields(PolicyTerms):
        value = getattr(terms, item.name)
        if item.name in ("book_terms", "gate_policy"):
            values.update(
                {f"{item.name}.{inner.name}": getattr(value, inner.name) for inner in fields(value)}
            )
        else:
            values[item.name] = value
    return values


PRICE, OPERATING = "book_terms.max_price_age_ns", "gate_policy.operating_max_age_ns"
BRACKET, SCHEDULE = "gate_policy.bracket_max_age_ns", "gate_policy.schedule_max_age_ns"
D13_ROWS: tuple[tuple[str, AnyKey, str, dict[str, object]], ...] = (
    ("mark-shorter", keys.DATA_MAX_AGE_MARK_MS, "3999", {PRICE: 3999 * MS}),
    ("rest-shorter", keys.DATA_MAX_AGE_MARK_REST_MS, "3500", {PRICE: 3500 * MS}),
    ("rest-longer", keys.DATA_MAX_AGE_MARK_REST_MS, "6001", {}),
    (
        "account-shorter",
        keys.RECON_ACCOUNT_MAX_AGE_MS,
        "2999",
        {"book_terms.max_account_age_ns": 2999 * MS, OPERATING: 2999 * MS},
    ),
    (
        "account-longer",
        keys.RECON_ACCOUNT_MAX_AGE_MS,
        "10001",
        {"book_terms.max_account_age_ns": 10001 * MS},
    ),
    (
        "facts",
        keys.RISK_GUARD_FACTS_MAX_AGE_MS,
        "2999",
        {"max_guard_age_ns": 2999 * MS, OPERATING: 2999 * MS},
    ),
    (
        "instrument-shorter",
        keys.DATA_MAX_AGE_INSTRUMENT_SPEC_MS,
        "1800000",
        {
            "gate_policy.instrument_max_age_ns": 1_800_000 * MS,
            BRACKET: 1_800_000 * MS,
            SCHEDULE: 1_800_000 * MS,
        },
    ),
    (
        "instrument-longer",
        keys.DATA_MAX_AGE_INSTRUMENT_SPEC_MS,
        "21600000",
        {"gate_policy.instrument_max_age_ns": 21_600_000 * MS, SCHEDULE: 21_600_000 * MS},
    ),
)
"""One HUMAN row per case and the terms it moves. A metadata age above the guard's 1 h leaves
the bracket age at ``D13_TIER_TABLE_MAX_AGE_MS``: no native table the guard calls stale."""


@pytest.mark.parametrize(
    ("key", "text", "changed"), [row[1:] for row in D13_ROWS], ids=[row[0] for row in D13_ROWS]
)
def test_each_key_d13_reads_moves_exactly_the_terms_it_governs(
    defaults: Settings, key: AnyKey, text: str, changed: dict[str, object]
) -> None:
    """One HUMAN row of a key D13 reads changes exactly its own terms, to the shorter age where
    two bounds meet: a longer REST mark age or account age leaves them as they were, and a
    longer metadata age leaves the bracket age at the guard's 1 h."""
    settings = _settings((row(key, text, actor=HUMAN),))
    before, after = _d13_values(defaults), _d13_values(settings)
    assert {name: after[name] for name in before if before[name] != after[name]} == changed
    for name, value in changed.items():
        assert type(after[name]) is type(value), name


def test_the_d13_constants_are_the_numbers_of_the_offline_ceiling_copy(
    runtime: VirtualAccountRuntime,
) -> None:
    """The two slippage constants are the guard's own numbers in the runtime's offline ceiling
    view: 10^4 x its stop allowance a, and its smallest family entry cap; the integrity gate is
    the plan's inactive default (P4:1548); the tier-table age is the safe box's fixed
    INSTRUMENTS_MAX_AGE_S 3600 (si-design G7), stated."""
    guard = runtime.guard
    assert guard is not None
    view = guard.ceilings()
    assert view.slippage_allowance * 10_000 == D13_STOP_SLIPPAGE_BPS == D(20)
    assert min(view.max_slippage_bps.values()) == D13_ENTRY_SLIPPAGE_BPS == D(15)
    assert D13_INTEGRITY_ENABLED is False
    assert D13_TIER_TABLE_MAX_AGE_MS == 3600 * 1000


def test_decision_d13_refuses_settings_it_cannot_read(defaults: Settings) -> None:
    with pytest.raises(TypeError, match="exact Settings"):
        unkeyed_terms_from_settings(defaults.values)  # type: ignore[arg-type]
    for key, _value in D13_DEFAULTS:
        changed = _with_value(defaults, key.name, str(defaults.get(key)))
        with pytest.raises(PaperConfigurationUnavailable, match="original integer"):
            unkeyed_terms_from_settings(changed)
        with pytest.raises(PaperConfigurationUnavailable, match="original integer"):
            policy_terms_from_settings(changed)
