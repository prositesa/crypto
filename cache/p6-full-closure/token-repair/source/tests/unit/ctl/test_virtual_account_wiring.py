"""Linux native bootstrap/config lineage, actual probe and one-root genesis.

This module intentionally imports the real Linux production wiring. The parent
selects its supported OS leg explicitly; no fcntl stub or platform skip hides
the existing Windows limitation. No network or filesystem config is consumed.
"""

import asyncio
import inspect
import sys
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

import pytest

from tests.unit.binance_read.scripted import ScriptedTransport, response
from tests.unit.config.support import GOVERNOR, HUMAN, SYSTEM, bootstrap_text, row, valid_bootstrap
from tests.unit.ctl.virtual_account_support import MS, GenesisClock, run
from tests.unit.risk.test_memory_store import _close, _close_case
from trader.adapters.binance import BinanceReadSettings
from trader.adapters.binance.adapter import default_budgets
from trader.admin.ctl import virtual_account as native
from trader.admin.ctl.clock_service import BinanceClockBundle
from trader.config.bootstrap import BootstrapConfig, parse_bootstrap
from trader.config.errors import ConfigError
from trader.config.keys import PAPER_STARTING_EQUITY_USD
from trader.config.rows import ConfigRow
from trader.risk.memory_store import Committed
from trader.risk.virtual_account import VirtualAccount, VirtualGenesisUnavailable
from trader_domain.clock import TimeSourceError
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId
from trader_domain.virtual_account import virtual_account_state

D = Decimal
TIME = "/fapi/v1/time"

type ProfileEvent = Literal["call", "return", "c_call", "c_return", "c_exception"]


def _args(*, rows: tuple[ConfigRow, ...] = (), book: RiskBook = RiskBook.PAPER) -> dict[str, Any]:
    clock = GenesisClock()
    transport = ScriptedTransport(clock, uplink_ns=10 * MS, downlink_ns=10 * MS)
    transport.respond_time()
    return {
        "bootstrap": valid_bootstrap(),
        "rows": rows,
        "transport": transport,
        "clock": clock,
        "budgets": default_budgets(
            BinanceReadSettings(futures_origin="https://genesis.example.invalid"), clock
        ),
        "book": book,
    }


@pytest.fixture
def observed_bundles() -> Iterator[list[BinanceClockBundle]]:
    """Observe the genuine original constructor; never replace source identity."""
    actual = BinanceClockBundle
    original_code = actual.__init__.__code__
    created: list[BinanceClockBundle] = []
    previous = sys.getprofile()

    def observe(frame: Any, event: ProfileEvent, argument: Any) -> None:
        if event == "return" and frame.f_code is original_code:
            bundle = frame.f_locals["self"]
            if type(bundle) is actual and vars(bundle).get("_ready") is True:
                created.append(bundle)
        if previous is not None:
            previous(frame, event, argument)

    sys.setprofile(observe)
    try:
        yield created
    finally:
        sys.setprofile(previous)


def _owner(bundle: BinanceClockBundle) -> VirtualAccount:
    owner = bundle.repository.virtual_account(RiskBook.PAPER)
    assert owner is not None
    return owner


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION])
def test_native_registered_default_is_one_scalar_one_bundle_and_actual_clock(
    book: RiskBook,
    observed_bundles: list[BinanceClockBundle],
) -> None:
    args = _args(book=book)
    created = observed_bundles
    result = run(native.build_virtual_account_runtime(**args))
    assert len(created) == 1
    assert result.clock_bundle is created[0]
    bundle, receipt = result.clock_bundle, result.genesis
    assert result.account is bundle.repository.virtual_account(book)
    assert result.account.capture() == receipt
    assert receipt.genesis.starting_equity_usd == 10_000
    assert receipt.seed_origin.key == "paper.starting_equity_usd"
    assert receipt.seed_origin.source == "REGISTRY_DEFAULT"
    assert receipt.seed_origin.version == 0
    assert receipt.seed_origin.row_timestamp_utc_ns is None
    assert receipt.seed_origin.actor_kind is None
    assert len(receipt.genesis.account.pools) == 1
    assert receipt.genesis.account.pools[0].available_balance == 10_000
    assert len(receipt.genesis.paper_account.venues) == 1
    assert len(receipt.genesis.states) == 2
    snapshot = bundle.repository.read(book)
    assert snapshot is not None
    assert snapshot.states == receipt.genesis.states
    # The ephemeral read is the flat genesis restamped at the owned clock (D3).
    account = result.account.account(book, VenueId.BINANCE)
    assert account is not None
    assert account.as_of_utc_ns >= receipt.genesis.as_of_utc_ns
    assert account == virtual_account_state(receipt.genesis, (), account.as_of_utc_ns)
    assert account.model_copy(update={"as_of_utc_ns": receipt.genesis.as_of_utc_ns}) == (
        receipt.genesis.account
    )
    assert args["transport"].paths() == [TIME]
    assert not args["transport"].closed
    assert len(receipt.clock_snapshot.samples) == 1
    assert receipt.after.revision == 1
    assert receipt.before.revision == 0
    assert bundle.repository.is_durable() is False


@pytest.mark.parametrize("actor", [HUMAN, SYSTEM])
def test_real_row_loader_binds_exact_selected_capital_version_actor_and_timestamp(
    actor: Any,
) -> None:
    original = row(PAPER_STARTING_EQUITY_USD, '"25000.125"', actor=actor)
    args = _args(rows=(original,))
    result = run(native.build_virtual_account_runtime(**args))
    receipt = result.genesis
    assert receipt.genesis.starting_equity_usd == D("25000.125")
    assert receipt.genesis.account.pools[0].wallet_balance == D("25000.125")
    assert receipt.seed_origin.source == "CONFIG_ROW"
    assert receipt.seed_origin.version == original.version == 1
    assert receipt.seed_origin.row_timestamp_utc_ns == original.ts_utc_ns
    assert receipt.seed_origin.actor_kind == actor.kind.value
    assert receipt.genesis.paper_account.venues[0].nav_units == D("25000.125")
    # This is not a live guard/source certificate; there is no guard donation API.
    assert result.clock_bundle.repository._capture_root().records == ()


@pytest.mark.parametrize(
    "attack",
    [
        "missing-bootstrap",
        "missing-nested-default",
        "extra-bootstrap",
        "port-bool",
        "paths-string",
        "row-version-bool",
        "row-time-bool",
        "missing-row-default",
        "row-extra",
        "actor-string",
        "missing-actor-default",
        "actor-extra",
        "rows-list",
    ],
)
def test_original_bootstrap_rows_and_actor_graphs_fail_before_bundle_or_probe(  # noqa: C901, PLR0912 - one independent corruption per parameter
    attack: str,
    observed_bundles: list[BinanceClockBundle],
) -> None:
    original = row(PAPER_STARTING_EQUITY_USD, '"25000"', actor=HUMAN.model_copy(deep=True))
    args = _args(rows=(original,))
    bootstrap = args["bootstrap"]
    if attack == "missing-bootstrap":
        del bootstrap.__dict__["release"]
        bootstrap.__pydantic_fields_set__.discard("release")
    elif attack == "missing-nested-default":
        del bootstrap.dashboard.__dict__["port"]
        bootstrap.dashboard.__pydantic_fields_set__.discard("port")
    elif attack == "extra-bootstrap":
        bootstrap.__dict__["invented"] = "value"
    elif attack == "port-bool":
        bootstrap.dashboard.__dict__["port"] = True
    elif attack == "paths-string":
        bootstrap.__dict__["paths"] = "/data"
    elif attack == "row-version-bool":
        original.__dict__["version"] = True
    elif attack == "row-time-bool":
        original.__dict__["ts_utc_ns"] = True
    elif attack == "missing-row-default":
        del original.__dict__["rationale"]
        original.__pydantic_fields_set__.discard("rationale")
    elif attack == "row-extra":
        original.__dict__["unregistered"] = 1
    elif attack == "actor-string":
        original.actor.__dict__["kind"] = "HUMAN"
    elif attack == "missing-actor-default":
        del original.actor.__dict__["role"]
        original.actor.__pydantic_fields_set__.discard("role")
    elif attack == "actor-extra":
        original.actor.__dict__["unregistered"] = 1
    else:
        args["rows"] = [original]
    created = observed_bundles
    with pytest.raises((TypeError, ValueError, ConfigError)):
        run(native.build_virtual_account_runtime(**args))
    assert created == []
    assert args["transport"].requests == []
    assert args["clock"].trace == []
    assert not args["transport"].closed


@pytest.mark.parametrize(
    ("value", "actor", "version"),
    [
        ('"0"', HUMAN, 1),
        ('"-1"', HUMAN, 1),
        ("true", HUMAN, 1),
        ('"25000"', GOVERNOR, 1),
        ('"25000"', HUMAN, 2),
    ],
)
def test_invalid_selected_capital_or_row_authority_does_not_fallback_to_default(
    value: str,
    actor: Any,
    version: int,
    observed_bundles: list[BinanceClockBundle],
) -> None:
    args = _args(rows=(row(PAPER_STARTING_EQUITY_USD, value, actor=actor, version=version),))
    created = observed_bundles
    with pytest.raises((TypeError, ValueError, ConfigError)):
        run(native.build_virtual_account_runtime(**args))
    assert created == []
    assert args["transport"].requests == []


@pytest.mark.parametrize("book", [RiskBook.LIVE, RiskBook.BACKTEST, "PAPER", None])
def test_native_scope_rejects_unsupported_book_before_configuration_or_io(
    book: Any,
    observed_bundles: list[BinanceClockBundle],
) -> None:
    args = _args()
    args["book"] = book
    created = observed_bundles
    with pytest.raises((TypeError, ValueError)):
        run(native.build_virtual_account_runtime(**args))
    assert created == []
    assert args["clock"].trace == []


def test_public_factory_has_only_original_inputs_not_donated_accounts_or_observations() -> None:
    parameters = inspect.signature(native.build_virtual_account_runtime).parameters
    required = {"bootstrap", "rows", "transport", "clock", "budgets", "book"}
    assert set(parameters) == required | {"static_positions"}
    assert all(parameters[name].default is inspect.Parameter.empty for name in required)
    assert parameters["static_positions"].default == ()
    assert all(
        parameter.kind is inspect.Parameter.KEYWORD_ONLY for parameter in parameters.values()
    )


def test_physical_probe_error_returns_no_ready_result_and_does_not_close_borrowed_transport(
    observed_bundles: list[BinanceClockBundle],
) -> None:
    args = _args()
    args["transport"].on(TIME, response(b"", status=503))
    created = observed_bundles
    with pytest.raises(TimeSourceError):
        run(native.build_virtual_account_runtime(**args))
    assert len(created) == 1
    assert args["transport"].paths() == [TIME]
    assert _owner(created[0]).capture() is None
    assert created[0].repository.clock_source().capture().snapshot.samples == ()
    assert not args["transport"].closed


def test_cancelled_actual_provider_await_has_no_ready_result_or_borrowed_cleanup(
    observed_bundles: list[BinanceClockBundle],
) -> None:
    args = _args()
    created = observed_bundles

    async def scenario() -> None:
        args["transport"].hold = asyncio.Event()
        task = asyncio.create_task(native.build_virtual_account_runtime(**args))
        await args["transport"].arrived.wait()
        assert len(created) == 1
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert _owner(created[0]).capture() is None
        assert not args["transport"].closed

    run(scenario())


def test_actual_probe_stale_does_not_retry_or_materialize_pending_book(
    observed_bundles: list[BinanceClockBundle],
) -> None:
    args = _args()
    created = observed_bundles
    original = args["transport"].handlers[TIME]

    def respond(request: Any) -> Any:
        # Actual owner invalidation publishes the genuine competing Root.
        created[0].repository.clock_source().invalidate()
        return original(request)

    args["transport"].on(TIME, respond)
    with pytest.raises(VirtualGenesisUnavailable):
        run(native.build_virtual_account_runtime(**args))
    assert args["transport"].paths() == [TIME]
    assert _owner(created[0]).capture() is None
    assert created[0].repository.clock_source().capture().snapshot.invalidated
    assert not args["transport"].closed


def test_genesis_failure_preserves_actual_prior_clock_install_without_returning_ready(
    observed_bundles: list[BinanceClockBundle],
) -> None:
    args = _args()
    created = observed_bundles
    # A genuine minimal reduction during creation preserves the installed clock.
    actual = VirtualAccount.initialize

    def competing_reduction() -> None:
        repository = created[0].repository
        result = repository.commit(_close(repository, _close_case()))
        assert isinstance(result, Committed)
        assert not result.duplicate

    previous = sys.getprofile()

    def observe_initialize(frame: Any, event: ProfileEvent, argument: Any) -> None:
        if event == "call" and frame.f_code is actual.__code__:
            assert created[0].repository.clock_source().capture().snapshot.samples
            args["clock"].callback = competing_reduction
        if previous is not None:
            previous(frame, event, argument)

    sys.setprofile(observe_initialize)
    try:
        with pytest.raises(VirtualGenesisUnavailable):
            run(native.build_virtual_account_runtime(**args))
    finally:
        sys.setprofile(previous)
    observed = created[0].repository.clock_source().capture().snapshot
    assert len(observed.samples) == 1
    assert not observed.invalidated
    assert len(created[0].repository._capture_root().records) == 1
    assert _owner(created[0]).capture() is None
    assert args["transport"].paths() == [TIME]
    assert not args["transport"].closed


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION])
@pytest.mark.parametrize("custom", [False, True])
def test_native_bootstrap_copy_keeps_ipc_and_service_fields(
    book: RiskBook,
    custom: bool,
    observed_bundles: list[BinanceClockBundle],
) -> None:
    """Observe the genuine copy inside the factory, including four-table defaults."""
    args = _args(book=book)
    if custom:
        args["bootstrap"] = parse_bootstrap(
            "[paths]\n"
            'data_dir = "/data/state"\n'
            'backups_dir = "/data/backups"\n'
            'logs_dir = "/data/logs"\n'
            'run_dir = "/data/run"\n'
            "[dashboard]\n"
            "port = 8765\n"
            "[ipc]\n"
            'kind = "unix_socket"\n'
            'socket_path = "/data/run/public/market.sock"\n'
            "allowed_peer_uids = [1002, 1003]\n"
            "[release]\n"
            'current = "0.0.0.dev0"\n'
            "[service]\n"
            "shutdown_timeout_s = 7\n"
        )
    original = args["bootstrap"]
    actual_copy_code = native._copy_bootstrap.__code__
    copies: list[BootstrapConfig] = []
    previous = sys.getprofile()

    def observe(frame: Any, event: ProfileEvent, argument: Any) -> None:
        if (
            event == "return"
            and frame.f_code is actual_copy_code
            and type(argument) is BootstrapConfig
        ):
            copies.append(argument)
        if previous is not None:
            previous(frame, event, argument)

    sys.setprofile(observe)
    try:
        result = run(native.build_virtual_account_runtime(**args))
    finally:
        sys.setprofile(previous)
    assert len(copies) == 1
    copied = copies[0]
    assert copied == original
    assert copied is not original
    assert copied.ipc is not original.ipc
    assert copied.service is not original.service
    assert copied.ipc.kind is original.ipc.kind
    assert copied.ipc.socket_path == ("/data/run/public/market.sock" if custom else None)
    assert str(copied.ipc_socket_path()) == (
        "/data/run/public/market.sock" if custom else "/data/run/core.sock"
    )
    assert copied.ipc.allowed_peer_uids == ((1002, 1003) if custom else (0, 1002, 1003))
    assert type(copied.ipc.allowed_peer_uids) is tuple
    assert all(type(uid) is int for uid in copied.ipc.allowed_peer_uids)
    assert copied.service.shutdown_timeout_s == (7 if custom else 20)
    assert type(copied.service.shutdown_timeout_s) is int
    assert len(observed_bundles) == 1
    assert result.clock_bundle is observed_bundles[0]
    assert result.account is result.clock_bundle.repository.virtual_account(book)
    assert result.genesis.book is book
    assert args["transport"].paths() == [TIME]
    assert not args["transport"].closed


@pytest.mark.parametrize(
    ("section", "field", "value"),
    [
        ("ipc", "kind", "unix_socket"),
        ("ipc", "socket_path", Path("/data/run/core.sock")),
        ("ipc", "socket_path", "/data/escape.sock"),
        ("ipc", "socket_path", "/data/run/public/../core.sock"),
        ("ipc", "allowed_peer_uids", [1002]),
        ("ipc", "allowed_peer_uids", (True,)),
        ("ipc", "allowed_peer_uids", (1002.0,)),
        ("ipc", "allowed_peer_uids", ("1002",)),
        ("ipc", "allowed_peer_uids", (1001,)),
        ("ipc", "allowed_peer_uids", ()),
        ("ipc", "allowed_peer_uids", (1002, 1002)),
        ("service", "shutdown_timeout_s", True),
        ("service", "shutdown_timeout_s", 1.0),
        ("service", "shutdown_timeout_s", 0),
        ("service", "shutdown_timeout_s", 21),
    ],
)
def test_native_bootstrap_new_fields_refuse_original_tampering_before_io(
    section: str,
    field: str,
    value: object,
    observed_bundles: list[BinanceClockBundle],
) -> None:
    args = _args()
    getattr(args["bootstrap"], section).__dict__[field] = value
    with pytest.raises((TypeError, ValueError, ConfigError)):
        run(native.build_virtual_account_runtime(**args))
    assert observed_bundles == []
    assert args["transport"].requests == []
    assert args["clock"].trace == []
    assert not args["transport"].closed


@pytest.mark.parametrize("section", ["ipc", "service"])
@pytest.mark.parametrize("attack", ["missing", "extra", "private"])
def test_native_bootstrap_new_sections_keep_exact_original_storage(
    section: str,
    attack: str,
    observed_bundles: list[BinanceClockBundle],
) -> None:
    args = _args()
    original = getattr(args["bootstrap"], section)
    if attack == "missing":
        field = "socket_path" if section == "ipc" else "shutdown_timeout_s"
        del original.__dict__[field]
        original.__pydantic_fields_set__.discard(field)
    elif attack == "extra":
        original.__dict__["invented"] = 1
    else:
        object.__setattr__(original, "__pydantic_private__", {"invented": 1})
    with pytest.raises((TypeError, ValueError, ConfigError)):
        run(native.build_virtual_account_runtime(**args))
    assert observed_bundles == []
    assert args["transport"].requests == []
    assert args["clock"].trace == []
    assert not args["transport"].closed


@pytest.mark.parametrize("host", ["127.0.0.1", "172.31.0.2"])
@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION])
def test_native_dashboard_host_reaches_the_actual_factory_as_an_isolated_copy(
    host: str,
    book: RiskBook,
    observed_bundles: list[BinanceClockBundle],
) -> None:
    args = _args(book=book)
    args["bootstrap"] = parse_bootstrap(
        bootstrap_text().replace("[dashboard]\n", f'[dashboard]\nhost = "{host}"\n')
    )
    original = args["bootstrap"]
    actual_copy_code = native._copy_bootstrap.__code__
    copies: list[BootstrapConfig] = []
    previous = sys.getprofile()

    def observe(frame: Any, event: ProfileEvent, argument: Any) -> None:
        if (
            event == "return"
            and frame.f_code is actual_copy_code
            and type(argument) is BootstrapConfig
        ):
            copies.append(argument)
        if previous is not None:
            previous(frame, event, argument)

    sys.setprofile(observe)
    try:
        result = run(native.build_virtual_account_runtime(**args))
    finally:
        sys.setprofile(previous)
    assert len(copies) == 1
    copied = copies[0]
    assert copied == original
    assert copied is not original
    assert copied.dashboard is not original.dashboard
    assert type(copied.dashboard.host) is str
    assert copied.dashboard.host == host
    original.dashboard.__dict__["host"] = "0.0.0.0"  # noqa: S104 - mutate only after the isolated copy
    assert copied.dashboard.host == host
    assert len(observed_bundles) == 1
    assert result.clock_bundle is observed_bundles[0]
    assert args["transport"].paths() == [TIME]
    assert not args["transport"].closed


class _BorrowedDashboardHost(str):
    __slots__ = ()


@pytest.mark.parametrize(
    "value",
    [
        True,
        1,
        None,
        ["172.31.0.2"],
        b"172.31.0.2",
        _BorrowedDashboardHost("172.31.0.2"),
        "0.0.0.0",  # noqa: S104 - negative wildcard fixture; the parser must reject it
        "172.31.0.3",
    ],
)
def test_native_dashboard_host_tampering_fails_before_any_probe(
    value: object,
    observed_bundles: list[BinanceClockBundle],
) -> None:
    args = _args()
    args["bootstrap"].dashboard.__dict__["host"] = value
    with pytest.raises((TypeError, ValueError, ConfigError)):
        run(native.build_virtual_account_runtime(**args))
    assert observed_bundles == []
    assert args["transport"].requests == []
    assert args["clock"].trace == []
    assert not args["transport"].closed


@pytest.mark.parametrize("attack", ["missing", "extra", "private"])
def test_native_dashboard_host_never_repairs_a_corrupt_original_section(
    attack: str,
    observed_bundles: list[BinanceClockBundle],
) -> None:
    args = _args()
    dashboard = args["bootstrap"].dashboard
    if attack == "missing":
        del dashboard.__dict__["host"]
        dashboard.__pydantic_fields_set__.discard("host")
    elif attack == "extra":
        dashboard.__dict__["invented"] = "172.31.0.2"
    else:
        object.__setattr__(dashboard, "__pydantic_private__", {"invented": "172.31.0.2"})
    with pytest.raises((TypeError, ValueError, ConfigError)):
        run(native.build_virtual_account_runtime(**args))
    assert observed_bundles == []
    assert args["transport"].requests == []
    assert args["clock"].trace == []
    assert not args["transport"].closed
