"""Linux actual native-loader/SystemClock custody controls; cache candidate only.

Root must adopt this API/source/test scope before tracked creation or execution.
No fcntl stub/implicit Windows skip and no fake successful source/clock authority.
"""

import asyncio
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from decimal import Decimal
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, Literal

import pytest
from pydantic import BaseModel

import trader.config.keys as config_keys
import trader_domain.paper_config as paper_domain
import trader_domain.risk_limits as risk_limits_module
from tests.unit.binance_read.scripted import ScriptedTransport, response
from tests.unit.config.support import GOVERNOR, HUMAN, SYSTEM, row, valid_bootstrap
from tests.unit.ctl.virtual_account_support import GenesisClock, pending_world
from tests.unit.risk.test_memory_store import _close, _close_case
from trader.adapters.base.transport import Deadlines, HttpRequest, HttpResponse
from trader.adapters.binance import BinanceReadSettings
from trader.adapters.binance.adapter import default_budgets
from trader.admin.ctl import virtual_account as native
from trader.admin.ctl.clock_service import BinanceClockBundle
from trader.config.errors import ConfigError
from trader.config.keys import PAPER_FEE_MAKER_RATE, PAPER_FEE_TAKER_RATE
from trader.config.settings import build_settings
from trader.config.vocab import ActorKind, KeyClass
from trader.risk import paper_config as custody
from trader.risk.memory_store import Committed
from trader.risk.paper_config import (
    PaperConfigInitialStatus,
    PaperConfigurationOwner,
    PaperConfigurationUnavailable,
)
from trader.risk.virtual_account import VirtualGenesisUnavailable
from trader_domain.candles import Timeframe
from trader_domain.clock import (
    NS_PER_MS,
    NS_PER_S,
    ClockOffsetPolicy,
    ClockOffsetState,
    OffsetReason,
    SystemClock,
)
from trader_domain.clock_plan import ClockDependency, check_clock_plan, compile_clock_plan
from trader_domain.contract_family import ContractFamily
from trader_domain.paper_config import (
    PAPER_RISK_KEYS,
    PaperConfigAvailability,
    PaperConfigCloseReason,
    PaperConfigReloadStatus,
    PaperConfigUnavailableReason,
    copy_paper_risk_controls,
    copy_paper_risk_selection,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_limits import (
    LIMIT_KEYS,
    LimitOrdering,
    LimitSetStatus,
    RiskLimitSet,
    RiskMethod,
)

if TYPE_CHECKING:
    from trader.config.rows import ConfigRow

D = Decimal
TIME_PATH = "/fapi/v1/time"

type ProfileEvent = Literal["call", "return", "c_call", "c_return", "c_exception"]


@dataclass
class NativeTimeTransport:
    """Existing HTTP seam only; trusted local clock remains exact original SystemClock."""

    clock: SystemClock
    offset_ms: int = 0
    minimum_rtt_ns: int = 0
    requests: list[HttpRequest] = field(default_factory=list)
    deadlines: list[Deadlines] = field(default_factory=list)
    closed: bool = False

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        assert request.path == TIME_PATH
        assert not any(name.lower() == "x-mbx-apikey" for name, _ in request.headers)
        self.requests.append(request)
        self.deadlines.append(deadlines)
        if self.minimum_rtt_ns:
            elapsed = asyncio.Event()
            handle = asyncio.get_running_loop().call_later(
                self.minimum_rtt_ns / NS_PER_S, elapsed.set
            )
            try:
                await elapsed.wait()
            finally:
                handle.cancel()
        server_ms = SystemClock.now_utc_ns(self.clock) // NS_PER_MS + self.offset_ms
        return response({"serverTime": server_ms})

    async def aclose(self) -> None:
        self.closed = True


def _args(
    *, rows: tuple[Any, ...] = (), book: RiskBook = RiskBook.PAPER, offset_ms: int = 0
) -> tuple[dict[str, Any], NativeTimeTransport]:
    clock = SystemClock()
    transport = NativeTimeTransport(clock, offset_ms=offset_ms)
    args = {
        "bootstrap": valid_bootstrap(),
        "rows": rows,
        "transport": transport,
        "clock": clock,
        "budgets": default_budgets(
            BinanceReadSettings(futures_origin="https://genesis.example.invalid"), clock
        ),
        "book": book,
    }
    return args, transport


@pytest.fixture
def observed_bundles() -> Iterator[list[Any]]:
    """Observe the original constructor return without replacing factory/class identity."""
    original_kind = BinanceClockBundle
    original_code = original_kind.__init__.__code__
    created = []
    previous = sys.getprofile()

    def profile(frame: Any, event: ProfileEvent, argument: Any) -> None:
        if event == "return" and frame.f_code is original_code:
            bundle = frame.f_locals["self"]
            assert type(bundle) is original_kind
            # This is the real original constructor's successful return; the
            # observer cannot donate readiness or alter any producer function.
            if vars(bundle).get("_ready") is True:
                created.append(bundle)
        if previous is not None:
            previous(frame, event, argument)

    sys.setprofile(profile)
    try:
        yield created
    finally:
        sys.setprofile(previous)


def _configuration(runtime: native.VirtualAccountRuntime) -> PaperConfigurationOwner:
    owner = runtime.configuration
    assert owner is not None
    return owner


def _root(repository: Any) -> Any:
    return repository._capture_root()


def _publish_actual_reducing_audit(repository: Any) -> Committed:
    """Use existing real commit path; donate no account/state/clock to config custody."""
    case = _close_case(book=RiskBook.PAPER)
    snapshot = repository.read(RiskBook.PAPER)
    assert snapshot is not None
    assert case[0].book is RiskBook.PAPER
    assert case[3].scope in tuple(state.scope for state in snapshot.states)
    unit = _close(repository, case)
    assert unit.state_updates == ()
    assert unit.reservation_spec is None
    result = repository.commit(unit)
    assert isinstance(result, Committed)
    assert not result.duplicate
    return result


@contextmanager
def _no_new_loader_or_clock_reads() -> Iterator[None]:
    """Observe original functions; no clock/provider replacement creates authority."""
    observed = []
    codes = {
        build_settings.__code__,
        SystemClock.read_bracket.__code__,
        SystemClock.now_utc_ns.__code__,
        SystemClock.monotonic_ns.__code__,
    }
    previous = sys.getprofile()

    def profile(frame: Any, event: ProfileEvent, argument: Any) -> None:
        if event == "call" and frame.f_code in codes:
            observed.append(frame.f_code.co_name)
        elif (
            event == "c_call"
            and getattr(argument, "__module__", None) == "time"
            and getattr(argument, "__name__", None) in {"time_ns", "monotonic_ns"}
        ):
            observed.append("native time primitive")
        if previous is not None:
            previous(frame, event, argument)

    sys.setprofile(profile)
    try:
        yield
    finally:
        sys.setprofile(previous)
        assert observed == []


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION])
def test_default_activation_retains_actual_clock_and_model_origins(book: RiskBook) -> None:
    args, transport = _args(book=book)
    runtime = asyncio.run(native.build_virtual_account_runtime(**args))
    repository = runtime.clock_bundle.repository
    assert runtime.configuration is repository.paper_configuration(book)
    view = _configuration(runtime).capture()
    assert view.availability is PaperConfigAvailability.ACTIVE
    assert runtime.configuration_view == view
    activation = view.activation
    assert activation is not None
    selection = activation.payload.selection
    assert selection.book is book
    assert selection.source_kind == "PAPER_CONFIGURED_MODEL"
    assert selection.maker_rate.as_tuple() == D("0.0002").as_tuple()
    assert selection.taker_rate.as_tuple() == D("0.0005").as_tuple()
    for origin in (selection.maker_origin, selection.taker_origin):
        assert origin.source == "REGISTRY_DEFAULT"
        assert origin.selected_version == 0
        assert origin.history == ()
        assert origin.selected_history_index is None
    final = activation.final_time
    assert final.monotonic_before_ns <= final.monotonic_after_ns
    assert final.activation_utc_ns == final.host_utc_ns + activation.payload.selected_offset_ns
    assert activation.payload.activation_time_basis == "LOCAL_CONFIG_EFFECT"
    assert activation.payload.exchange_rate_observed_at_utc_ns is None
    assert runtime.genesis == runtime.account.capture()
    assert [request.path for request in transport.requests] == [TIME_PATH]
    assert not transport.closed


def test_real_loader_preserves_old_json_history_and_selects_latest_rate_independently() -> None:
    older = row(PAPER_FEE_MAKER_RATE, "  older text is not JSON; retain literally  ", actor=HUMAN)
    latest = row(
        PAPER_FEE_MAKER_RATE,
        '"0.0012500"',
        version=2,
        actor=SYSTEM,
        rationale="  supplied metadata  ",
        evidence_refs=("source:literal",),
    )
    args, _transport = _args(rows=(latest, older))
    runtime = asyncio.run(native.build_virtual_account_runtime(**args))
    activation = _configuration(runtime).capture().activation
    assert activation is not None
    selection = activation.payload.selection
    assert selection.maker_rate.as_tuple() == D("0.0012500").as_tuple()
    assert selection.taker_rate.as_tuple() == D("0.0005").as_tuple()
    origin = selection.maker_origin
    assert origin.source == "CONFIG_ROW"
    assert origin.selected_version == latest.version
    assert origin.selected_history_index == 0
    assert tuple(record.value_json for record in origin.history) == (
        latest.value_json,
        older.value_json,
    )
    assert origin.history[0].actor_kind == "SYSTEM"
    assert origin.history[0].rationale == latest.rationale
    assert origin.history[0].evidence_refs == latest.evidence_refs
    assert selection.taker_origin.source == "REGISTRY_DEFAULT"


@pytest.mark.parametrize("attack", ["selected-json", "old-actor", "gap", "unrelated-key"])
def test_whole_genuine_loader_failure_cannot_fallback_or_activate(attack: str) -> None:
    rows: tuple[ConfigRow, ...]
    if attack == "selected-json":
        rows = (row(PAPER_FEE_MAKER_RATE, "bad selected JSON"),)
    elif attack == "old-actor":
        rows = (
            row(PAPER_FEE_MAKER_RATE, '"0.001"', actor=GOVERNOR),
            row(PAPER_FEE_MAKER_RATE, '"0.002"', version=2),
        )
    elif attack == "gap":
        rows = (row(PAPER_FEE_TAKER_RATE, '"0.001"', version=2),)
    else:
        rows = (
            row(PAPER_FEE_MAKER_RATE, '"0.001"'),
            row(PAPER_FEE_TAKER_RATE, '"0.002"', name="unregistered.unrelated"),
        )
    args, transport = _args(rows=rows)
    with pytest.raises(ConfigError):
        asyncio.run(native.build_virtual_account_runtime(**args))
    assert transport.requests == []
    assert not transport.closed


def test_manual_native_genesis_succeeds_with_unavailable_configuration() -> None:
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
    owner = runtime.clock_bundle.repository.paper_configuration(RiskBook.PAPER)
    assert owner is not None
    assert owner is runtime.configuration
    view = owner.capture()
    assert view.availability is PaperConfigAvailability.UNAVAILABLE
    assert view.unavailable_reason is PaperConfigUnavailableReason.UNSUPPORTED_CLOCK
    assert view.activation is None


@pytest.mark.parametrize("race", ["clock", "financial", "close"])
def test_genuine_publication_after_preparation_keeps_winner_and_never_rebases(
    race: str,
    monkeypatch: pytest.MonkeyPatch,
    observed_bundles: list[Any],
) -> None:
    args, transport = _args()
    created = observed_bundles
    original = custody._prepare_config_activation
    winners = []

    def prepare(owner: Any) -> Any:
        prepared = original(owner)
        repository = created[0].repository
        if race == "clock":
            repository.clock_source().invalidate()
        elif race == "financial":
            assert isinstance(_publish_actual_reducing_audit(repository), Committed)
        else:
            owner.close(PaperConfigCloseReason.SOURCE_CHANGED)
        winners.append(_root(repository))
        return prepared

    monkeypatch.setattr(custody, "_prepare_config_activation", prepare)
    with pytest.raises(PaperConfigurationUnavailable):
        asyncio.run(native.build_virtual_account_runtime(**args))
    repository = created[0].repository
    current_root, winner = _root(repository), winners[0]
    for name in ("head", "receipts", "contexts", "records", "clock", "market"):
        assert getattr(current_root, name) is getattr(winner, name)
    current_book, winner_book = current_root.books[RiskBook.PAPER], winner.books[RiskBook.PAPER]
    assert current_book.revision == winner_book.revision
    for name in ("states", "ledger", "cash_holds"):
        assert getattr(current_book, name) is getattr(winner_book, name)
    assert current_book.virtual.receipt is winner_book.virtual.receipt
    view = repository.paper_configuration(RiskBook.PAPER).capture()
    assert view.activation is None
    if race == "close":
        assert current_root is winner
        assert view.availability is PaperConfigAvailability.CLOSED
    else:
        assert view.availability is PaperConfigAvailability.UNAVAILABLE
        assert view.unavailable_reason is PaperConfigUnavailableReason.ATTEMPT_FAILED
    assert repository.virtual_account(RiskBook.PAPER).capture() is not None
    assert not transport.closed


def test_class_primitive_substitution_after_preparation_is_rejected_before_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    args, _transport = _args()
    original = custody._prepare_config_activation
    called = []

    def substituted(_clock: SystemClock) -> Any:
        called.append(True)
        raise AssertionError("substituted primitive must not execute")

    def prepare(owner: Any) -> Any:
        prepared = original(owner)
        monkeypatch.setattr(SystemClock, "read_bracket", substituted)
        return prepared

    monkeypatch.setattr(custody, "_prepare_config_activation", prepare)
    with pytest.raises(PaperConfigurationUnavailable):
        asyncio.run(native.build_virtual_account_runtime(**args))
    assert called == []


def test_capture_duplicate_close_reload_never_renew_time_or_inspect_values() -> None:
    args, transport = _args()
    runtime = asyncio.run(native.build_virtual_account_runtime(**args))
    owner = _configuration(runtime)
    original = owner.capture().activation
    requests = tuple(transport.requests)

    class NoInspection:
        def __getattribute__(self, _name: str) -> Any:
            raise AssertionError("unsupported reload inspected supplied object")

    with _no_new_loader_or_clock_reads():
        duplicate = owner._activate_initial_native()
        assert duplicate.status is PaperConfigInitialStatus.ORIGINAL_DUPLICATE
        assert duplicate.activation == original
        closed = owner.close(PaperConfigCloseReason.SOURCE_CHANGED)
        again = owner.close(PaperConfigCloseReason.SOURCE_LOST)
        assert again.closure == closed.closure
        assert (
            owner.reload(NoInspection(), payload=NoInspection())
            is PaperConfigReloadStatus.UNSUPPORTED
        )
        after_close = owner._activate_initial_native()
        assert after_close.status is PaperConfigInitialStatus.ORIGINAL_DUPLICATE
        assert after_close.activation == original
        assert owner.capture().availability is PaperConfigAvailability.CLOSED
    assert owner.capture().activation == original
    assert tuple(transport.requests) == requests


def test_postinstall_real_clock_and_financial_publications_keep_historical_active_custody() -> None:
    async def scenario() -> None:
        args, transport = _args()
        runtime = await native.build_virtual_account_runtime(**args)
        owner, repository = _configuration(runtime), runtime.clock_bundle.repository
        assert owner is not None
        original = owner.capture().activation
        original_coordinate = owner.capture().current_coordinate
        repository.clock_source().invalidate()
        assert owner.capture().availability is PaperConfigAvailability.ACTIVE
        await runtime.clock_bundle.service.refresh_once()
        assert isinstance(_publish_actual_reducing_audit(repository), Committed)
        with _no_new_loader_or_clock_reads():
            current = owner.capture()
        assert current.availability is PaperConfigAvailability.ACTIVE
        assert current.activation == original
        assert current.current_coordinate.revision > original_coordinate.revision
        assert len(transport.requests) > 1

    asyncio.run(scenario())


def test_outward_activation_mutation_cannot_change_owned_selection_or_final_evidence() -> None:
    args, _transport = _args()
    runtime = asyncio.run(native.build_virtual_account_runtime(**args))
    original = _configuration(runtime).capture().activation
    outward = _configuration(runtime).capture().activation
    assert original is not None
    assert outward is not None
    object.__setattr__(outward.payload.selection, "maker_rate", D("1"))
    object.__setattr__(outward.final_time, "activation_utc_ns", 0)
    assert _configuration(runtime).capture().activation == original


def test_genuine_no_trade_alarm_can_date_local_custody_without_entry_health() -> None:
    args, _transport = _args(offset_ms=2_000)
    runtime = asyncio.run(native.build_virtual_account_runtime(**args))
    activation = _configuration(runtime).capture().activation
    assert activation is not None
    assert activation.payload.reference_state is ClockOffsetState.NO_TRADE
    assert OffsetReason.OFFSET_ALARM in activation.payload.reference_reasons
    assert activation.final_time.uncertainty_after_ns < (
        activation.payload.clock_snapshot.policy.max_uncertainty_ms * NS_PER_MS
    )


def test_lost_caller_response_recovers_only_original_installed_activation(
    observed_bundles: list[Any],
) -> None:
    args, transport = _args()
    created = observed_bundles

    class LostCallerResponseError(Exception):
        pass

    def invoke_and_discard_response() -> None:
        # Honest caller-side lost response simulation: all native work actually
        # completed. No fabricated successful terminal or installation is used.
        asyncio.run(native.build_virtual_account_runtime(**args))
        raise LostCallerResponseError

    with pytest.raises(LostCallerResponseError):
        invoke_and_discard_response()
    owner = created[0].repository.paper_configuration(RiskBook.PAPER)
    original = owner.capture().activation
    requests = tuple(transport.requests)
    with _no_new_loader_or_clock_reads():
        recovered = owner._activate_initial_native()
    assert recovered.status is PaperConfigInitialStatus.ORIGINAL_DUPLICATE
    assert recovered.activation == original
    assert tuple(transport.requests) == requests


def test_old_runtime_dto_constructor_does_not_create_loader_registration() -> None:
    world = pending_world()
    committed = world.initialize()
    runtime = native.VirtualAccountRuntime(
        clock_bundle=world.bundle,
        account=world.owner,
        genesis=committed.receipt,
    )
    assert runtime.configuration is None
    assert runtime.configuration_view is None


def test_concurrent_initial_loser_reads_nothing_and_cannot_retire_original_winner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    args, _transport = _args()
    original = custody._prepare_config_activation
    entered: list[PaperConfigurationOwner] = []

    def prepare(owner: Any) -> Any:
        assert entered == [], "concurrent loser entered expensive/source preparation"
        entered.append(owner)
        with _no_new_loader_or_clock_reads():
            loser = owner._activate_initial_native()
        assert loser.status is PaperConfigInitialStatus.UNAVAILABLE
        assert loser.unavailable_reason is PaperConfigUnavailableReason.NOT_ACTIVATED
        return original(owner)

    monkeypatch.setattr(custody, "_prepare_config_activation", prepare)
    runtime = asyncio.run(native.build_virtual_account_runtime(**args))
    assert _configuration(runtime).capture().availability is PaperConfigAvailability.ACTIVE
    assert entered == [runtime.configuration]


def test_actual_pre_swap_payload_copy_exception_retires_attempt_without_erasing_genesis(
    monkeypatch: pytest.MonkeyPatch,
    observed_bundles: list[Any],
) -> None:
    args, transport = _args()
    created = observed_bundles

    class CopyFailureError(Exception):
        pass

    def fail_copy(_original: Any) -> Any:
        raise CopyFailureError

    monkeypatch.setattr(custody, "_copy_activation_payload", fail_copy)
    with pytest.raises(CopyFailureError):
        asyncio.run(native.build_virtual_account_runtime(**args))
    repository = created[0].repository
    assert repository.virtual_account(RiskBook.PAPER).capture() is not None
    assert repository.clock_source().capture().snapshot.samples
    owner = repository.paper_configuration(RiskBook.PAPER)
    view = owner.capture()
    assert view.activation is None
    assert view.unavailable_reason is PaperConfigUnavailableReason.ATTEMPT_FAILED
    assert not transport.closed


def test_close_return_copy_failure_cannot_reopen_actual_published_closure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    args, _transport = _args()
    runtime = asyncio.run(native.build_virtual_account_runtime(**args))
    owner = _configuration(runtime)
    original = owner.capture().activation

    class CloseCopyFailureError(Exception):
        pass

    def fail_copy(_original: Any) -> Any:
        raise CloseCopyFailureError

    with monkeypatch.context() as patch:
        patch.setattr(custody, "_copy_view", fail_copy)
        with pytest.raises(CloseCopyFailureError), _no_new_loader_or_clock_reads():
            owner.close(PaperConfigCloseReason.SOURCE_CHANGED)
    closed = owner.capture()
    assert closed.availability is PaperConfigAvailability.CLOSED
    assert closed.activation == original
    assert closed.closure is not None
    assert closed.closure.reason is PaperConfigCloseReason.SOURCE_CHANGED


def test_actual_non_signing_initial_probe_can_match_math_but_has_no_config_authority(
    observed_bundles: list[Any],
) -> None:
    """Weaker initial/genesis control; not independent post-genesis signer-guard coverage."""
    args, transport = _args()
    transport.minimum_rtt_ns = (
        2 * ClockOffsetPolicy().max_uncertainty_ms * NS_PER_MS + 100 * NS_PER_MS
    )
    with pytest.raises(VirtualGenesisUnavailable):
        asyncio.run(native.build_virtual_account_runtime(**args))
    bundle = observed_bundles[0]
    repository = bundle.repository
    snapshot = repository.clock_source().capture().snapshot
    reading = SystemClock.read_bracket(args["clock"])
    observed = snapshot.project_bracket(
        host_utc_ns=reading.host_utc_ns,
        monotonic_before_ns=reading.monotonic_before_ns,
        monotonic_after_ns=reading.monotonic_after_ns,
    )
    assert not observed.before.estimate.usable_for_signing
    assert not observed.after.estimate.usable_for_signing
    plan = compile_clock_plan(
        snapshot, reference=reading, dependency=ClockDependency.SELECTED_BRANCH
    )
    match = check_clock_plan(plan, reading=reading)
    assert isinstance(match, tuple)
    assert match[2] >= snapshot.policy.max_uncertainty_ms * NS_PER_MS
    assert repository.virtual_account(RiskBook.PAPER).capture() is None
    assert repository.paper_configuration(RiskBook.PAPER) is None
    assert not transport.closed


def test_class_field_descriptor_injection_after_preparation_is_rejected_without_getter(
    monkeypatch: pytest.MonkeyPatch,
    observed_bundles: list[Any],
) -> None:
    args, _transport = _args()
    original = custody._prepare_config_activation
    invoked = []

    def substituted(_instance: Any) -> Any:
        invoked.append(True)
        raise AssertionError("a substituted native field descriptor must not execute")

    def prepare(owner: Any) -> Any:
        prepared = original(owner)
        kind = type(observed_bundles[0].repository.clock_source())
        monkeypatch.setattr(kind, "_clock", property(substituted), raising=False)
        return prepared

    monkeypatch.setattr(custody, "_prepare_config_activation", prepare)
    with pytest.raises(PaperConfigurationUnavailable):
        asyncio.run(native.build_virtual_account_runtime(**args))
    assert invoked == []


@pytest.mark.parametrize("donation", ["fake-producer", "lambda-validator", "cloned-composition"])
def test_actual_load_registration_rejects_fake_native_producer_or_lambda_validator(
    donation: str,
    observed_bundles: list[Any],
) -> None:
    """Corrupt only a genuine completed load record; never fabricate positive custody."""
    args, _transport = _args()
    original_load_kind = custody._NativePaperConfigLoad
    original_code = original_load_kind.__init__.__code__
    previous = sys.getprofile()
    changed = []
    callback_calls = []

    def observe(frame: Any, event: ProfileEvent, argument: Any) -> None:
        if event == "return" and frame.f_code is original_code:
            load = frame.f_locals["self"]
            assert type(load) is original_load_kind
            if donation == "fake-producer":
                object.__setattr__(load, "producer", object())
            elif donation == "lambda-validator":
                # This callback replaces actual bound validation as a negative
                # donor attack. Every other value came from genuine factory work.
                object.__setattr__(load, "validate", lambda: callback_calls.append(True))
            else:
                # Equal immutable fields do not grant canonical composition identity.
                cloned = replace(load.composition)
                assert cloned == load.composition
                assert cloned is not load.composition
                object.__setattr__(load, "composition", cloned)
            changed.append(load)
        if previous is not None:
            previous(frame, event, argument)

    sys.setprofile(observe)
    try:
        with pytest.raises(PaperConfigurationUnavailable):
            asyncio.run(native.build_virtual_account_runtime(**args))
    finally:
        sys.setprofile(previous)
    assert changed
    assert callback_calls == []
    repository = observed_bundles[0].repository
    assert repository.virtual_account(RiskBook.PAPER).capture() is not None
    assert repository.paper_configuration(RiskBook.PAPER) is None


@pytest.mark.parametrize("target", ["module-constant", "load-record"])
def test_composition_identity_substitution_after_preparation_cannot_activate(
    target: str,
    monkeypatch: pytest.MonkeyPatch,
    observed_bundles: list[Any],
) -> None:
    args, transport = _args()
    original_prepare = custody._prepare_config_activation

    def prepare(owner: Any) -> Any:
        prepared = original_prepare(owner)
        canonical = native._NATIVE_COMPOSITION
        cloned = replace(canonical)
        assert cloned == canonical
        assert cloned is not canonical
        if target == "module-constant":
            monkeypatch.setattr(native, "_NATIVE_COMPOSITION", cloned)
        else:
            load = owner._load
            assert load is not None
            assert load.composition is canonical
            object.__setattr__(load, "composition", cloned)
        return prepared

    monkeypatch.setattr(custody, "_prepare_config_activation", prepare)
    with pytest.raises(PaperConfigurationUnavailable):
        asyncio.run(native.build_virtual_account_runtime(**args))
    repository = observed_bundles[0].repository
    assert repository.virtual_account(RiskBook.PAPER).capture() is not None
    owner = repository.paper_configuration(RiskBook.PAPER)
    assert owner is not None
    view = owner.capture()
    assert view.availability is PaperConfigAvailability.UNAVAILABLE
    assert view.activation is None
    assert view.unavailable_reason is PaperConfigUnavailableReason.ATTEMPT_FAILED
    assert not transport.closed


@pytest.mark.parametrize("cutset", ["empty-links", "reduced-tables"])
def test_postprepare_cutset_replacement_cannot_hide_actual_field_substitution(
    cutset: str,
    monkeypatch: pytest.MonkeyPatch,
    observed_bundles: list[Any],
) -> None:
    args, _transport = _args()
    original_prepare = custody._prepare_config_activation
    invoked = []

    def substituted(_instance: Any) -> Any:
        invoked.append(True)
        raise AssertionError("substituted controller field must not execute")

    def prepare(owner: Any) -> Any:
        prepared = original_prepare(owner)
        load = owner._load
        assert load is not None
        kind = type(observed_bundles[0].repository.clock_source())
        monkeypatch.setattr(kind, "_clock", property(substituted), raising=False)
        if cutset == "empty-links":
            object.__setattr__(load, "identity_links", ())
        else:
            # Nonempty native-shaped tables still lack the original clock graph.
            producer_guards = tuple(
                row for row in load.identity_storages if row.owner is load.producer
            )
            assert len(producer_guards) == 1
            object.__setattr__(load, "identity_storages", producer_guards)
            object.__setattr__(
                load,
                "identity_links",
                (
                    custody._NativeIdentityLink(
                        storage=vars(load.producer), name="invocation", expected=load.invocation
                    ),
                ),
            )
        return prepared

    monkeypatch.setattr(custody, "_prepare_config_activation", prepare)
    with pytest.raises(PaperConfigurationUnavailable):
        asyncio.run(native.build_virtual_account_runtime(**args))
    assert invoked == []
    repository = observed_bundles[0].repository
    assert repository.virtual_account(RiskBook.PAPER).capture() is not None
    owner = repository.paper_configuration(RiskBook.PAPER)
    assert owner is not None
    view = owner.capture()
    assert view.availability is PaperConfigAvailability.UNAVAILABLE
    assert view.activation is None
    assert view.unavailable_reason is PaperConfigUnavailableReason.ATTEMPT_FAILED


@pytest.mark.parametrize(
    "dispatch",
    ["class-register", "class-activate", "instance-register", "instance-activate"],
)
def test_actual_transport_owner_dispatch_substitution_cannot_return_false_ready(
    dispatch: str,
    monkeypatch: pytest.MonkeyPatch,
    observed_bundles: list[Any],
) -> None:
    args, transport = _args()
    original_send = transport.send
    invoked = []
    changed = []

    def donated(*_args: Any, **_kwargs: Any) -> Any:
        invoked.append(True)
        return SimpleNamespace(status=PaperConfigInitialStatus.INSTALLED)

    with monkeypatch.context() as mutation:

        async def send(request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
            repository = observed_bundles[0].repository
            owner = repository._paper_configurations[RiskBook.PAPER]
            assert type(owner) is PaperConfigurationOwner
            method = (
                "_register_native" if dispatch.endswith("register") else "_activate_initial_native"
            )
            target = PaperConfigurationOwner if dispatch.startswith("class") else owner
            mutation.setattr(target, method, donated)
            changed.append(owner)
            return await original_send(request, deadlines)

        mutation.setattr(transport, "send", send)
        with pytest.raises(PaperConfigurationUnavailable):
            asyncio.run(native.build_virtual_account_runtime(**args))
    assert changed
    assert invoked == []
    assert len(transport.requests) == 1
    assert not transport.closed
    repository = observed_bundles[0].repository
    assert repository.virtual_account(RiskBook.PAPER).capture() is None
    assert repository.paper_configuration(RiskBook.PAPER) is None


@pytest.mark.parametrize(
    "field_name",
    [
        "_repository",
        "_book",
        "_shells",
        "_core_guards",
        "_control_guards",
        "_core_check",
        "_dispatch",
        "__dict__",
    ],
)
def test_actual_transport_owner_stable_storage_cannot_be_donated(
    field_name: str,
    monkeypatch: pytest.MonkeyPatch,
    observed_bundles: list[Any],
) -> None:
    args, transport = _args()
    original_send = transport.send
    changed = []
    invoked = []

    def donated(*_args: Any, **_kwargs: Any) -> bool:
        invoked.append(True)
        return True

    with monkeypatch.context() as mutation:

        async def send(request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
            owner = observed_bundles[0].repository._paper_configurations[RiskBook.PAPER]
            if field_name == "__dict__":
                replacement: Any = dict(vars(owner))
                assert replacement is not vars(owner)
            elif field_name in ("_core_guards", "_control_guards"):
                replacement = ()
            elif field_name == "_core_check":
                replacement = donated
            else:
                replacement = object()
            mutation.setattr(owner, field_name, replacement)
            changed.append(owner)
            return await original_send(request, deadlines)

        mutation.setattr(transport, "send", send)
        with pytest.raises(PaperConfigurationUnavailable):
            asyncio.run(native.build_virtual_account_runtime(**args))
    assert changed
    assert invoked == []
    assert len(transport.requests) == 1
    assert not transport.closed
    repository = observed_bundles[0].repository
    assert repository.virtual_account(RiskBook.PAPER).capture() is None
    assert repository.paper_configuration(RiskBook.PAPER) is None


@pytest.mark.parametrize("scope", ["class", "instance"])
@pytest.mark.parametrize(
    "helper", ["_prepare", "_registered_in", "_publish_initial", "_historical_result", "_retire"]
)
def test_actual_initial_owner_helper_substitution_never_executes_even_if_it_would_restore_identity(
    scope: str,
    helper: str,
    monkeypatch: pytest.MonkeyPatch,
    observed_bundles: list[Any],
) -> None:
    args, transport = _args()
    original_prepare = custody._prepare_config_activation
    invoked = []
    changed = []

    with monkeypatch.context() as mutation:

        def prepare(owner: Any) -> Any:
            before_canonical = helper in ("_prepare", "_registered_in")
            prepared = None if before_canonical else original_prepare(owner)
            target = PaperConfigurationOwner if scope == "class" else owner
            original = getattr(target, helper)

            def donated(*_args: Any, **_kwargs: Any) -> Any:
                invoked.append(True)
                # A final identity check alone must not be the only fence: a
                # donated function can restore the original before returning.
                if scope == "class":
                    mutation.setattr(target, helper, original)
                else:
                    delattr(target, helper)
                return SimpleNamespace(status=PaperConfigInitialStatus.INSTALLED)

            mutation.setattr(target, helper, donated)
            changed.append(owner)
            return original_prepare(owner) if before_canonical else prepared

        mutation.setattr(custody, "_prepare_config_activation", prepare)
        with pytest.raises(PaperConfigurationUnavailable):
            asyncio.run(native.build_virtual_account_runtime(**args))
    assert changed
    assert invoked == []
    assert not transport.closed
    repository = observed_bundles[0].repository
    assert repository.virtual_account(RiskBook.PAPER).capture() is not None
    owner = repository.paper_configuration(RiskBook.PAPER)
    assert owner is not None
    view = owner.capture()
    assert view.availability is PaperConfigAvailability.UNAVAILABLE
    assert view.activation is None


@pytest.mark.parametrize(
    "helper", ["_prepare", "_registered_in", "_publish_initial", "_historical_result", "_retire"]
)
def test_historical_duplicate_uses_held_helpers_without_source_or_clock_checks(
    helper: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    args, _transport = _args()
    runtime = asyncio.run(native.build_virtual_account_runtime(**args))
    owner = _configuration(runtime)
    activation = owner.capture().activation
    assert activation is not None
    original_activate = PaperConfigurationOwner._activate_initial_native
    invoked = []

    def donated(*_args: Any, **_kwargs: Any) -> Any:
        invoked.append(True)
        raise AssertionError("historical duplicate must use original held helpers")

    with monkeypatch.context() as mutation:
        mutation.setattr(owner, helper, donated)
        with _no_new_loader_or_clock_reads():
            duplicate = original_activate(owner)
    assert invoked == []
    assert duplicate.status is PaperConfigInitialStatus.ORIGINAL_DUPLICATE
    assert duplicate.activation == activation


def test_actual_transport_graph_validate_shadow_never_executes_or_restores_itself(
    monkeypatch: pytest.MonkeyPatch,
    observed_bundles: list[Any],
) -> None:
    args, transport = _args()
    original_send = transport.send
    original_graph_kind = native._NativeClockGraph
    original_code = original_graph_kind.__init__.__code__
    previous = sys.getprofile()
    graphs = []
    invoked = []
    changed = []

    def observe(frame: Any, event: ProfileEvent, argument: Any) -> None:
        if event == "return" and frame.f_code is original_code:
            graph = frame.f_locals["self"]
            assert type(graph) is original_graph_kind
            graphs.append(graph)
        if previous is not None:
            previous(frame, event, argument)

    with monkeypatch.context() as mutation:

        async def send(request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
            assert len(graphs) == 1
            graph = graphs[0]

            def donated() -> None:
                invoked.append(True)
                # A later identity check would miss this restoration.
                delattr(graph, "validate")

            mutation.setattr(graph, "validate", donated)
            changed.append(graph)
            return await original_send(request, deadlines)

        mutation.setattr(transport, "send", send)
        sys.setprofile(observe)
        try:
            with pytest.raises(PaperConfigurationUnavailable):
                asyncio.run(native.build_virtual_account_runtime(**args))
        finally:
            sys.setprofile(previous)
    assert changed
    assert invoked == []
    assert len(transport.requests) == 1
    assert not transport.closed
    repository = observed_bundles[0].repository
    assert repository.virtual_account(RiskBook.PAPER).capture() is None
    assert repository.paper_configuration(RiskBook.PAPER) is None


@pytest.mark.parametrize("donation", ["cloned-dispatch", "donor-publish"])
def test_original_dispatch_metadata_cannot_be_replaced_during_actual_loader_completion(
    donation: str,
    monkeypatch: pytest.MonkeyPatch,
    observed_bundles: list[Any],
) -> None:
    args, transport = _args()
    original_load_code = native._BUILD_SETTINGS_NATIVE.__code__
    previous = sys.getprofile()
    changed = []
    invoked = []

    def donated(*_args: Any, **_kwargs: Any) -> Any:
        invoked.append(True)
        return SimpleNamespace(status=PaperConfigInitialStatus.INSTALLED)

    with monkeypatch.context() as mutation:

        def observe(frame: Any, event: ProfileEvent, argument: Any) -> None:
            if event == "return" and frame.f_code is original_load_code:
                original = custody._OWNER_DISPATCH_NATIVE
                replacement = (
                    replace(original)
                    if donation == "cloned-dispatch"
                    else replace(original, publish=donated)
                )
                assert replacement is not original
                mutation.setattr(custody, "_OWNER_DISPATCH_NATIVE", replacement)
                changed.append(replacement)
            if previous is not None:
                previous(frame, event, argument)

        sys.setprofile(observe)
        try:
            with pytest.raises(
                PaperConfigurationUnavailable,
                match=r"^native configuration implementation changed$",
            ):
                asyncio.run(native.build_virtual_account_runtime(**args))
        finally:
            sys.setprofile(previous)
    assert len(changed) == 1
    assert invoked == []
    assert transport.requests == []
    assert not transport.closed
    # The original guard rejects the changed dispatch before constructing a bundle.
    assert observed_bundles == []


def test_canonical_prepare_rejects_self_restoring_dispatch_core_before_invocation(
    monkeypatch: pytest.MonkeyPatch,
    observed_bundles: list[Any],
) -> None:
    args, transport = _args()
    original_prepare = custody._prepare_config_activation
    original_dispatch = custody._OWNER_DISPATCH_NATIVE
    invoked = []
    changed = []

    with monkeypatch.context() as mutation:

        def donated(*_args: Any, **_kwargs: Any) -> bool:
            invoked.append(True)
            # Current-global identity checks after this callback would miss it.
            mutation.setattr(custody, "_OWNER_DISPATCH_NATIVE", original_dispatch)
            return True

        def prepare(owner: Any) -> Any:
            replacement = replace(original_dispatch, core=donated)
            assert replacement is not original_dispatch
            mutation.setattr(custody, "_OWNER_DISPATCH_NATIVE", replacement)
            changed.append(replacement)
            return original_prepare(owner)

        mutation.setattr(custody, "_prepare_config_activation", prepare)
        with pytest.raises(PaperConfigurationUnavailable):
            asyncio.run(native.build_virtual_account_runtime(**args))
    assert changed
    assert invoked == []
    assert not transport.closed
    repository = observed_bundles[0].repository
    assert repository.virtual_account(RiskBook.PAPER).capture() is not None
    owner = repository.paper_configuration(RiskBook.PAPER)
    assert owner is not None
    view = owner.capture()
    assert view.availability is PaperConfigAvailability.UNAVAILABLE
    assert view.activation is None


def test_postprepare_owner_core_checker_donor_cannot_execute_during_retirement(
    monkeypatch: pytest.MonkeyPatch,
    observed_bundles: list[Any],
) -> None:
    args, transport = _args()
    original_prepare = custody._prepare_config_activation
    invoked = []
    changed = []

    with monkeypatch.context() as mutation:

        def prepare(owner: Any) -> Any:
            prepared = original_prepare(owner)
            original_core = owner._core_check

            def donated(*_args: Any, **_kwargs: Any) -> bool:
                invoked.append(True)
                mutation.setattr(owner, "_core_check", original_core)
                return True

            mutation.setattr(owner, "_core_check", donated)
            changed.append(owner)
            return prepared

        mutation.setattr(custody, "_prepare_config_activation", prepare)
        with pytest.raises(PaperConfigurationUnavailable):
            asyncio.run(native.build_virtual_account_runtime(**args))
    assert changed
    assert invoked == []
    assert not transport.closed
    repository = observed_bundles[0].repository
    assert repository.virtual_account(RiskBook.PAPER).capture() is not None
    owner = repository.paper_configuration(RiskBook.PAPER)
    assert owner is not None
    view = owner.capture()
    assert view.availability is PaperConfigAvailability.UNAVAILABLE
    assert view.activation is None


@pytest.mark.parametrize("operation", ["capture", "close", "duplicate"])
def test_historical_control_uses_original_core_without_invoking_replaced_owner_checker(
    operation: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    args, _transport = _args()
    runtime = asyncio.run(native.build_virtual_account_runtime(**args))
    owner = _configuration(runtime)
    original_activate = PaperConfigurationOwner._activate_initial_native
    invoked = []

    def donated(*_args: Any, **_kwargs: Any) -> bool:
        invoked.append(True)
        raise AssertionError("historical control must use original core checker")

    with monkeypatch.context() as mutation:
        mutation.setattr(owner, "_core_check", donated)
        with _no_new_loader_or_clock_reads():
            if operation == "capture":
                assert owner.capture().availability is PaperConfigAvailability.ACTIVE
            elif operation == "close":
                assert (
                    owner.close(PaperConfigCloseReason.SOURCE_LOST).availability
                    is PaperConfigAvailability.CLOSED
                )
            else:
                assert (
                    original_activate(owner).status is PaperConfigInitialStatus.ORIGINAL_DUPLICATE
                )
    assert invoked == []


@pytest.mark.parametrize("field_name", ["_core_guards", "_repository", "__getattribute__"])
def test_canonical_owner_class_field_substitution_is_rejected_before_any_getter(
    field_name: str,
    monkeypatch: pytest.MonkeyPatch,
    observed_bundles: list[Any],
) -> None:
    args, transport = _args()
    original_prepare = custody._prepare_config_activation
    invoked = []
    changed = []

    with monkeypatch.context() as mutation:

        def donated(*_args: Any, **_kwargs: Any) -> Any:
            invoked.append(True)
            raise AssertionError("owner native class field getter must not execute")

        def prepare(owner: Any) -> Any:
            replacement = donated if field_name == "__getattribute__" else property(donated)
            mutation.setattr(PaperConfigurationOwner, field_name, replacement, raising=False)
            changed.append(field_name)
            return original_prepare(owner)

        mutation.setattr(custody, "_prepare_config_activation", prepare)
        with pytest.raises(PaperConfigurationUnavailable):
            asyncio.run(native.build_virtual_account_runtime(**args))
    assert changed
    assert invoked == []
    assert not transport.closed
    repository = observed_bundles[0].repository
    assert repository.virtual_account(RiskBook.PAPER).capture() is not None
    owner = repository.paper_configuration(RiskBook.PAPER)
    assert owner is not None
    view = owner.capture()
    assert view.availability is PaperConfigAvailability.UNAVAILABLE
    assert view.activation is None


def test_original_native_finish_retires_actual_source_without_executing_replaced_method(
    monkeypatch: pytest.MonkeyPatch,
    observed_bundles: list[Any],
) -> None:
    args, transport = _args()
    original_prepare = custody._prepare_config_activation
    invoked = []
    changed = []

    def donated(_source: Any) -> None:
        invoked.append(True)

    with monkeypatch.context() as mutation:

        def prepare(owner: Any) -> Any:
            prepared = original_prepare(owner)
            mutation.setattr(native._NativePaperConfiguration, "finish", donated)
            changed.append(owner)
            return prepared

        mutation.setattr(custody, "_prepare_config_activation", prepare)
        with pytest.raises(PaperConfigurationUnavailable):
            asyncio.run(native.build_virtual_account_runtime(**args))
    assert changed
    assert invoked == []
    assert not transport.closed
    repository = observed_bundles[0].repository
    assert repository.virtual_account(RiskBook.PAPER).capture() is not None
    owner = repository.paper_configuration(RiskBook.PAPER)
    assert owner is not None
    load = owner._load
    assert load is not None
    producer = load.producer
    assert type(producer) is native._NativePaperConfiguration
    assert producer.alive is False
    assert producer.stage == "ENDED"
    assert owner.capture().activation is None


@pytest.mark.parametrize("target", ["__setattr__", "alive", "stage"])
def test_original_native_finalizer_bypasses_postprepare_setter_and_field_descriptors(
    target: str,
    monkeypatch: pytest.MonkeyPatch,
    observed_bundles: list[Any],
) -> None:
    args, transport = _args()
    original_prepare = custody._prepare_config_activation
    original_kind = native._NativePaperConfiguration
    original_descriptor = original_kind.__dict__["__dict__"]
    invoked = []
    storages = []

    with monkeypatch.context() as mutation:

        def donated(*_args: Any, **_kwargs: Any) -> Any:
            invoked.append(True)
            raise AssertionError("retirement must not dispatch replaced native storage access")

        def prepare(owner: Any) -> Any:
            prepared = original_prepare(owner)
            producer = owner._load.producer
            assert type(producer) is original_kind
            storage = original_descriptor.__get__(producer, original_kind)
            assert type(storage) is dict
            storages.append(storage)
            replacement = donated if target == "__setattr__" else property(donated, donated)
            mutation.setattr(original_kind, target, replacement, raising=False)
            return prepared

        mutation.setattr(custody, "_prepare_config_activation", prepare)
        with pytest.raises(PaperConfigurationUnavailable):
            asyncio.run(native.build_virtual_account_runtime(**args))
    assert invoked == []
    assert len(storages) == 1
    assert storages[0]["alive"] is False
    assert storages[0]["stage"] == "ENDED"
    assert not transport.closed
    repository = observed_bundles[0].repository
    assert repository.virtual_account(RiskBook.PAPER).capture() is not None
    owner = repository.paper_configuration(RiskBook.PAPER)
    assert owner is not None
    assert owner.capture().activation is None


def test_actual_native_projection_binds_original_risk_models_and_eight_control_units() -> None:
    args, transport = _args()
    runtime = asyncio.run(native.build_virtual_account_runtime(**args))
    owner = _configuration(runtime)
    activation = owner.capture().activation
    assert activation is not None
    risk = activation.payload.risk_selection
    assert risk.book is activation.payload.selection.book is RiskBook.PAPER
    assert risk.source_kind == "PAPER_CONFIGURED_MODEL"
    assert risk.configured_limits.status is LimitSetStatus.REGISTRY_DEFAULT
    assert type(risk.configured_limits) is RiskLimitSet
    assert type(risk.method) is RiskMethod
    assert tuple(origin.key for origin in risk.origins) == PAPER_RISK_KEYS
    assert all(origin.selected_version == 0 and origin.history == () for origin in risk.origins)
    assert all(origin.source == "REGISTRY_DEFAULT" for origin in risk.origins)
    assert risk.method.stats_timeframe is Timeframe.H1
    raw_timeframe = next(
        origin for origin in risk.origins if origin.key == "risk.inv.stats_timeframe"
    )
    assert type(raw_timeframe.default_value) is str
    assert raw_timeframe.default_value == "1h"
    assert risk.method.verdict_max_age_ms == 3000
    controls = risk.controls
    assert controls.facts_max_age_ns == 10_000 * NS_PER_MS
    assert controls.authority_margin_ns == 2000 * NS_PER_MS
    assert controls.fence_margin.as_tuple() == D("0.02").as_tuple()
    assert controls.depth_snapshot_max_age_ns == 5000 * NS_PER_MS
    assert controls.instrument_max_age_ns == 3_600_000 * NS_PER_MS
    assert controls.account_max_age_ns == 10_000 * NS_PER_MS
    assert controls.execution_verdict_max_age_ns == 15_000 * NS_PER_MS
    assert controls.intent_ttl_ns == 60 * NS_PER_S
    load = owner._load
    assert load is not None
    producer = load.producer
    assert type(producer) is native._NativePaperConfiguration
    original = load.risk_selection
    assert risk is not original
    assert risk.configured_limits is not original.configured_limits
    assert risk.method is not original.method
    assert risk.configured_limits.to_values() == {
        name: producer.settings.values[name] for name in LIMIT_KEYS
    }
    assert activation.payload.exchange_rate_observed_at_utc_ns is None
    assert len(transport.requests) == 1


@pytest.mark.parametrize("case", ["equal-default-limit", "human-guard", "system-control"])
def test_actual_native_risk_status_distinguishes_limit_rows_from_other_control_metadata(
    case: str,
) -> None:
    keys = config_keys
    if case == "equal-default-limit":
        key = keys.RISK_MAX_OPEN_POSITIONS
        rows = (row(key, str(key.default.value), actor=HUMAN),)
    elif case == "human-guard":
        key = keys.RISK_GUARD_FACTS_MAX_AGE_MS
        rows = (row(key, "4000", actor=HUMAN),)
    else:
        key = keys.EXEC_INTENT_TTL_S
        rows = (row(key, "90", actor=SYSTEM),)
    args, _transport = _args(rows=rows)
    runtime = asyncio.run(native.build_virtual_account_runtime(**args))
    activation = _configuration(runtime).capture().activation
    assert activation is not None
    risk = activation.payload.risk_selection
    expected = (
        LimitSetStatus.USER_SET
        if case == "equal-default-limit"
        else LimitSetStatus.REGISTRY_DEFAULT
    )
    assert risk.configured_limits.status is expected
    assert risk.configured_limits.status is not LimitSetStatus.LIVE_CONFIRMED
    origin = next(origin for origin in risk.origins if origin.key == key.name)
    assert origin.source == "CONFIG_ROW"
    assert origin.selected_version == 1
    assert origin.history[0].actor_kind == ("SYSTEM" if case == "system-control" else "HUMAN")
    if case == "equal-default-limit":
        assert risk.configured_limits.max_open_positions == key.default.value
    elif case == "human-guard":
        assert risk.controls.facts_max_age_ns == 4000 * NS_PER_MS
    else:
        assert risk.controls.intent_ttl_ns == 90 * NS_PER_S


@pytest.mark.parametrize(
    "case", ["system-limit", "system-guard", "old-system-limit", "class-c-row"]
)
def test_actual_loader_rejects_unsupported_risk_history_before_bundle_or_projection(
    case: str,
    observed_bundles: list[Any],
) -> None:
    keys = config_keys
    rows: tuple[ConfigRow, ...]
    if case == "system-limit":
        rows = (row(keys.RISK_MAX_OPEN_POSITIONS, "6", actor=SYSTEM),)
    elif case == "system-guard":
        rows = (row(keys.RISK_GUARD_FACTS_MAX_AGE_MS, "3000", actor=SYSTEM),)
    elif case == "old-system-limit":
        rows = (
            row(keys.RISK_MAX_OPEN_POSITIONS, "6", actor=SYSTEM),
            row(keys.RISK_MAX_OPEN_POSITIONS, "5", version=2, actor=HUMAN),
        )
    else:
        rows = (row(keys.RISK_INV_STATS_TIMEFRAME, '"1h"', actor=HUMAN),)
    args, transport = _args(rows=rows)
    with pytest.raises(ConfigError):
        asyncio.run(native.build_virtual_account_runtime(**args))
    assert observed_bundles == []
    assert transport.requests == []
    assert not transport.closed


def _donate_direct_validator_field(
    mutation: pytest.MonkeyPatch, target: str, donated: Callable[..., Any]
) -> None:
    owners = {
        "family-known-property": (ContractFamily, "is_known"),
        "family-value-property": (ContractFamily, "value"),
        "ordering-rule-property": (LimitOrdering, "rule"),
        "ordering-smaller-property": (LimitOrdering, "smaller"),
        "ordering-larger-property": (LimitOrdering, "larger"),
    }
    owner, field = owners[target]
    mutation.setattr(owner, field, property(donated), raising=False)


def _donate_risk_factory_or_helper(
    mutation: pytest.MonkeyPatch, target: str, donated: Callable[..., Any]
) -> None:
    if target == "limits-factory":
        mutation.setattr(RiskLimitSet, "from_values", classmethod(donated))
    elif target == "method-factory":
        mutation.setattr(RiskMethod, "from_values", classmethod(donated))
    elif target == "model-validate":
        mutation.setattr(BaseModel, "model_validate", classmethod(donated))
    elif target == "intermediate-model-validate":
        mutation.setattr(
            risk_limits_module._Limits,
            "model_validate",
            classmethod(donated),
            raising=False,
        )
    elif target == "intermediate-field-shadow":
        mutation.setattr(
            risk_limits_module._Limits,
            "max_open_positions",
            property(donated),
            raising=False,
        )
    elif target == "fraction-constructor":
        mutation.setattr(risk_limits_module, "Fraction", donated)
    elif target in (
        "family-known-property",
        "family-value-property",
        "ordering-rule-property",
        "ordering-smaller-property",
        "ordering-larger-property",
    ):
        _donate_direct_validator_field(mutation, target, donated)
    elif target == "ewma-helper":
        mutation.setattr(risk_limits_module, "ewma_lambda_for", donated)
    else:
        mutation.setattr(paper_domain, "_risk_decimal", donated)


@pytest.mark.parametrize(
    "target",
    [
        "limits-factory",
        "method-factory",
        "model-validate",
        "ewma-helper",
        "domain-copier-helper",
        "intermediate-model-validate",
        "intermediate-field-shadow",
        "fraction-constructor",
        "family-known-property",
        "family-value-property",
        "ordering-rule-property",
        "ordering-smaller-property",
        "ordering-larger-property",
    ],
)
def test_actual_loader_return_cannot_donate_risk_factory_or_internal_helper(
    target: str,
    monkeypatch: pytest.MonkeyPatch,
    observed_bundles: list[Any],
) -> None:
    args, transport = _args()
    code = native._BUILD_SETTINGS_NATIVE.__code__
    previous = sys.getprofile()
    changed = []
    called = []

    def donated(*_args: Any, **_kwargs: Any) -> Any:
        called.append(True)
        return object()

    with monkeypatch.context() as mutation:

        def observe(frame: Any, event: ProfileEvent, argument: Any) -> None:
            if event == "return" and frame.f_code is code:
                _donate_risk_factory_or_helper(mutation, target, donated)
                changed.append(target)
            if previous is not None:
                previous(frame, event, argument)

        sys.setprofile(observe)
        try:
            with pytest.raises(PaperConfigurationUnavailable):
                asyncio.run(native.build_virtual_account_runtime(**args))
        finally:
            sys.setprofile(previous)
    assert changed == [target]
    assert called == []
    assert observed_bundles == []
    assert transport.requests == []
    assert not transport.closed


def _equal_decimal_with_extra_zero(value: Decimal) -> Decimal:
    sign, digits, exponent = value.as_tuple()
    assert type(exponent) is int
    copied = Decimal((sign, (*digits, 0), exponent - 1))
    assert copied == value
    assert copied.as_tuple() != value.as_tuple()
    return copied


def _mutate_actual_prepared_risk(owner: Any, attack: str) -> None:
    load = owner._load
    risk = load.risk_selection
    if attack == "load-pointer":
        object.__setattr__(load, "risk_selection", copy_paper_risk_selection(risk))
    elif attack == "model-dict":
        object.__setattr__(risk.configured_limits, "__dict__", dict(vars(risk.configured_limits)))
    elif attack == "model-decimal":
        values = vars(risk.configured_limits)
        values["max_risk_per_trade_fraction"] = _equal_decimal_with_extra_zero(
            values["max_risk_per_trade_fraction"]
        )
    elif attack == "family-decimal":
        values = vars(risk.configured_limits.families[0])
        values["max_risk_fraction"] = _equal_decimal_with_extra_zero(values["max_risk_fraction"])
    elif attack == "controls-pointer":
        object.__setattr__(risk, "controls", copy_paper_risk_controls(risk.controls))
    elif attack == "controls-slot":
        object.__setattr__(
            risk.controls,
            "fence_margin",
            _equal_decimal_with_extra_zero(risk.controls.fence_margin),
        )
    else:
        origin = next(origin for origin in risk.origins if type(origin.default_value) is Decimal)
        object.__setattr__(
            origin, "default_value", _equal_decimal_with_extra_zero(origin.default_value)
        )


@pytest.mark.parametrize(
    "attack",
    [
        "load-pointer",
        "model-dict",
        "model-decimal",
        "family-decimal",
        "controls-pointer",
        "controls-slot",
        "origin-slot",
    ],
)
def test_actual_postprepare_risk_field_change_rejects_before_another_clock_read(
    attack: str,
    monkeypatch: pytest.MonkeyPatch,
    observed_bundles: list[Any],
) -> None:
    args, transport = _args()
    original_prepare = custody._prepare_config_activation
    clock_code = custody._READ_BRACKET.__code__
    previous = sys.getprofile()
    clock_reads = []
    at_mutation = []

    def observe(frame: Any, event: ProfileEvent, argument: Any) -> None:
        if event == "call" and frame.f_code is clock_code:
            clock_reads.append(True)
        if previous is not None:
            previous(frame, event, argument)

    with monkeypatch.context() as mutation:

        def prepare(owner: Any) -> Any:
            prepared = original_prepare(owner)
            at_mutation.append(len(clock_reads))
            _mutate_actual_prepared_risk(owner, attack)
            return prepared

        mutation.setattr(custody, "_prepare_config_activation", prepare)
        sys.setprofile(observe)
        try:
            with pytest.raises(PaperConfigurationUnavailable):
                asyncio.run(native.build_virtual_account_runtime(**args))
        finally:
            sys.setprofile(previous)
    assert len(at_mutation) == 1
    assert len(clock_reads) == at_mutation[0]
    assert len(transport.requests) == 1
    assert not transport.closed
    repository = observed_bundles[0].repository
    assert repository.virtual_account(RiskBook.PAPER).capture() is not None
    owner = repository.paper_configuration(RiskBook.PAPER)
    assert owner is not None
    view = owner.capture()
    assert view.availability is PaperConfigAvailability.UNAVAILABLE
    assert view.activation is None


def test_actual_risk_payload_public_models_and_family_leaves_do_not_alias_owned_data() -> None:
    args, _transport = _args()
    runtime = asyncio.run(native.build_virtual_account_runtime(**args))
    owner = _configuration(runtime)
    original = owner.capture().activation
    outward = owner.capture().activation
    assert original is not None
    assert outward is not None
    left, right = original.payload.risk_selection, outward.payload.risk_selection
    assert left is not right
    assert left.configured_limits is not right.configured_limits
    assert left.method is not right.method
    assert all(
        a is not b
        for a, b in zip(
            left.configured_limits.families, right.configured_limits.families, strict=True
        )
    )
    vars(right.configured_limits)["max_open_positions"] = True
    vars(right.method)["verdict_max_age_ms"] = -1
    vars(right.configured_limits.families[0])["max_risk_fraction"] = D("1")
    assert owner.capture().activation == original
    assert type(left.configured_limits.max_open_positions) is int
    assert left.method.verdict_max_age_ms == 3000


@pytest.mark.parametrize(
    "target",
    [
        "limits-factory",
        "method-factory",
        "model-validate",
        "projector",
        "allocator-alias",
        "dict-descriptor-alias",
        "fields-set-descriptor-alias",
        "extra-descriptor-alias",
        "private-descriptor-alias",
    ],
)
def test_historical_risk_capture_close_duplicate_do_not_call_current_source_factories(
    target: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    args, _transport = _args()
    runtime = asyncio.run(native.build_virtual_account_runtime(**args))
    owner = _configuration(runtime)
    original = owner.capture().activation
    assert original is not None
    activate = PaperConfigurationOwner._activate_initial_native
    called = []

    def donated(*_args: Any, **_kwargs: Any) -> Any:
        called.append(True)
        raise AssertionError("historical private copy must not call current source factory")

    with monkeypatch.context() as mutation:
        if target == "limits-factory":
            mutation.setattr(RiskLimitSet, "from_values", classmethod(donated))
        elif target == "method-factory":
            mutation.setattr(RiskMethod, "from_values", classmethod(donated))
        elif target == "model-validate":
            mutation.setattr(
                risk_limits_module._Limits,
                "model_validate",
                classmethod(donated),
                raising=False,
            )
        elif target == "projector":
            mutation.setattr(native, "_RISK_SELECTION_NATIVE", donated)
        else:
            aliases = {
                "allocator-alias": "_MODEL_ALLOCATOR",
                "dict-descriptor-alias": "_BASE_MODEL_DICT_DESCRIPTOR",
                "fields-set-descriptor-alias": "_BASE_MODEL_FIELDS_SET_DESCRIPTOR",
                "extra-descriptor-alias": "_BASE_MODEL_EXTRA_DESCRIPTOR",
                "private-descriptor-alias": "_BASE_MODEL_PRIVATE_DESCRIPTOR",
            }
            mutation.setattr(paper_domain, aliases[target], donated)
        with _no_new_loader_or_clock_reads():
            captured = owner.capture()
            duplicate = activate(owner)
            closed = owner.close(PaperConfigCloseReason.SOURCE_LOST)
            duplicate_after_close = activate(owner)
    assert called == []
    assert captured.activation == original
    assert duplicate.status is PaperConfigInitialStatus.ORIGINAL_DUPLICATE
    assert duplicate.activation == original
    assert closed.availability is PaperConfigAvailability.CLOSED
    assert duplicate_after_close.status is PaperConfigInitialStatus.ORIGINAL_DUPLICATE
    assert duplicate_after_close.activation == original
    assert owner.capture().availability is PaperConfigAvailability.CLOSED


def test_actual_native_risk_history_keeps_original_order_and_only_parses_latest_json() -> None:
    key = config_keys.RISK_MAX_OPEN_POSITIONS
    rows = (
        row(key, str(key.default.value), version=2, actor=HUMAN),
        row(key, "not-json-historical-value", actor=HUMAN),
    )
    args, transport = _args(rows=rows)
    runtime = asyncio.run(native.build_virtual_account_runtime(**args))
    activation = _configuration(runtime).capture().activation
    assert activation is not None
    risk = activation.payload.risk_selection
    origin = next(item for item in risk.origins if item.key == key.name)
    assert risk.configured_limits.status is LimitSetStatus.USER_SET
    assert risk.configured_limits.max_open_positions == key.default.value
    assert origin.selected_version == 2
    assert origin.selected_history_index == 0
    assert tuple(item.version for item in origin.history) == (2, 1)
    assert tuple(item.value_json for item in origin.history) == (
        str(key.default.value),
        "not-json-historical-value",
    )
    assert len(transport.requests) == 1


def test_actual_native_eight_control_overrides_keep_units_and_zero_authority_margin() -> None:
    rows = (
        row(config_keys.RISK_GUARD_FACTS_MAX_AGE_MS, "4001", actor=HUMAN),
        row(config_keys.RISK_GUARD_AUTHORITY_MARGIN_MS, "0", actor=HUMAN),
        row(config_keys.RISK_GUARD_FENCE_MARGIN, '"0.030"', actor=HUMAN),
        row(config_keys.DATA_MAX_AGE_DEPTH_SNAPSHOT_MS, "5002", actor=SYSTEM),
        row(config_keys.DATA_MAX_AGE_INSTRUMENT_SPEC_MS, "3600003", actor=SYSTEM),
        row(config_keys.RECON_ACCOUNT_MAX_AGE_MS, "10004", actor=SYSTEM),
        row(config_keys.EXEC_RISK_MAX_VERDICT_AGE_MS, "5005", actor=SYSTEM),
        row(config_keys.EXEC_INTENT_TTL_S, "61", actor=SYSTEM),
    )
    args, _transport = _args(rows=rows)
    runtime = asyncio.run(native.build_virtual_account_runtime(**args))
    activation = _configuration(runtime).capture().activation
    assert activation is not None
    risk = activation.payload.risk_selection
    controls = risk.controls
    assert controls.facts_max_age_ns == 4001 * NS_PER_MS
    assert controls.authority_margin_ns == 0
    assert controls.fence_margin.as_tuple() == D("0.030").as_tuple()
    assert controls.depth_snapshot_max_age_ns == 5002 * NS_PER_MS
    assert controls.instrument_max_age_ns == 3_600_003 * NS_PER_MS
    assert controls.account_max_age_ns == 10_004 * NS_PER_MS
    assert controls.execution_verdict_max_age_ns == 5005 * NS_PER_MS
    assert controls.intent_ttl_ns == 61 * NS_PER_S
    assert risk.method.verdict_max_age_ms == 3000
    assert risk.configured_limits.status is LimitSetStatus.REGISTRY_DEFAULT


@pytest.mark.parametrize("field", ["rule", "smaller", "larger"])
def test_actual_loader_return_ordering_record_mutation_rejects_before_factories(
    field: str, observed_bundles: list[Any]
) -> None:
    args, transport = _args()
    ordering = risk_limits_module.HARD_LIMIT_ORDERINGS[0]
    original = object.__getattribute__(ordering, field)
    replacement = original + 100 if type(original) is int else original + ".changed"
    previous = sys.getprofile()
    code = native._BUILD_SETTINGS_NATIVE.__code__
    changed = []

    def observe(frame: Any, event: ProfileEvent, argument: Any) -> None:
        if event == "return" and frame.f_code is code:
            object.__setattr__(ordering, field, replacement)
            changed.append(field)
        if previous is not None:
            previous(frame, event, argument)

    sys.setprofile(observe)
    try:
        with pytest.raises(PaperConfigurationUnavailable):
            asyncio.run(native.build_virtual_account_runtime(**args))
    finally:
        sys.setprofile(previous)
        object.__setattr__(ordering, field, original)
    assert changed == [field]
    assert object.__getattribute__(ordering, field) is original
    assert observed_bundles == []
    assert transport.requests == []
    assert not transport.closed


@pytest.mark.parametrize("kind", [ActorKind, KeyClass], ids=["actor-kind", "key-class"])
@pytest.mark.parametrize("field", ["value", "__getattribute__"])
def test_actual_loader_return_risk_origin_enum_dispatch_cannot_donate_metadata(
    kind: type[ActorKind] | type[KeyClass],
    field: str,
    monkeypatch: pytest.MonkeyPatch,
    observed_bundles: list[Any],
) -> None:
    rows = (
        row(
            config_keys.RISK_MAX_OPEN_POSITIONS,
            str(config_keys.RISK_MAX_OPEN_POSITIONS.default.value),
            actor=HUMAN,
        ),
        row(config_keys.EXEC_INTENT_TTL_S, "90", actor=SYSTEM),
    )
    args, transport = _args(rows=rows)
    code = native._BUILD_SETTINGS_NATIVE.__code__
    previous = sys.getprofile()
    changed: list[str] = []
    called: list[bool] = []

    with monkeypatch.context() as mutation:

        def donated(member: object, name: str = "value") -> object:
            called.append(True)
            mutation.undo()
            return object.__getattribute__(member, name)

        def observe(frame: Any, event: ProfileEvent, argument: Any) -> None:
            if event == "return" and frame.f_code is code:
                replacement = property(donated) if field == "value" else donated
                mutation.setattr(kind, field, replacement, raising=False)
                changed.append(field)
            if previous is not None:
                previous(frame, event, argument)

        sys.setprofile(observe)
        try:
            with pytest.raises(
                PaperConfigurationUnavailable,
                match="native configuration implementation changed",
            ):
                asyncio.run(native.build_virtual_account_runtime(**args))
        finally:
            sys.setprofile(previous)
    assert changed == [field]
    assert called == []
    assert observed_bundles == []
    assert transport.requests == []
    assert not transport.closed
