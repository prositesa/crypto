"""E1 protocol vocabulary and dispatcher capability ownership, without an adapter."""

import ast
import inspect
from collections.abc import AsyncIterator
from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import get_origin, get_type_hints

import pytest

from tests.architecture.rules.exec_static import scan_exec_boundaries
from trader_domain import user_events
from trader_domain import venue_models as vm
from trader_domain import venue_ports as ports
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.risk_inputs import BracketTable

READS = frozenset(
    {
        "order_by_client_id",
        "algo_by_client_id",
        "working_orders",
        "working_algos",
        "positions",
        "balances",
        "fills_since",
        "orders_since",
        "algos_since",
        "liquidations_since",
        "income_window",
        "symbol_config",
        "account_config",
        "position_mode",
        "asset_mode",
        "trading_status",
        "brackets",
        "commission",
    }
)
WRITES = {
    "submit_order": vm.OrderRequest,
    "submit_algo": vm.AlgoRequest,
    "cancel_order": vm.CancelRequest,
    "cancel_algo": vm.CancelRequest,
    "amend_order": vm.AmendRequest,
    "set_leverage": vm.SettingRequest,
    "set_margin_type": vm.SettingRequest,
}


def test_read_and_write_protocols_have_the_exact_planned_verbs() -> None:
    reads = {
        name for name, value in vars(ports.VenueReads).items() if inspect.iscoroutinefunction(value)
    }
    writes = {
        name
        for name, value in vars(ports.VenueWrites).items()
        if inspect.iscoroutinefunction(value)
    }
    assert reads == READS
    assert writes == set(WRITES)
    assert ports.VenueCapabilities is vm.VenueCapabilities
    with pytest.raises(TypeError, match="Protocols cannot be instantiated"):
        ports.VenueReads()  # type: ignore[misc]
    with pytest.raises(TypeError, match="Protocols cannot be instantiated"):
        ports.VenueWrites()  # type: ignore[misc]


@pytest.mark.parametrize("name", sorted(READS))
def test_every_read_requires_an_explicit_caller_deadline(name: str) -> None:
    method = getattr(ports.VenueReads, name)
    parameters = inspect.signature(method).parameters
    deadline = parameters["deadline_ns"]
    assert deadline.kind is inspect.Parameter.KEYWORD_ONLY
    assert deadline.default is inspect.Parameter.empty
    assert get_type_hints(method)["deadline_ns"] is int
    assert all(
        p.kind not in {inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD}
        for p in parameters.values()
    )
    assert "token" not in parameters


@pytest.mark.parametrize(("name", "request_type"), sorted(WRITES.items()))
def test_writes_take_the_dispatch_token_first_and_a_typed_request_next(
    name: str, request_type: type[object]
) -> None:
    method = getattr(ports.VenueWrites, name)
    parameters = inspect.signature(method).parameters
    assert tuple(parameters) == ("self", "token", "request", "deadline_ns")
    hints = get_type_hints(method)
    assert hints["token"] is ports.DispatchToken
    assert hints["request"] is request_type
    assert hints["deadline_ns"] is int
    assert parameters["deadline_ns"].kind is inspect.Parameter.KEYWORD_ONLY
    assert all(p.default is inspect.Parameter.empty for p in parameters.values())


def test_ports_keep_native_brackets_and_typed_income_instead_of_generic_maps() -> None:
    assert get_type_hints(ports.VenueReads.brackets)["return"] == vm.VenueResult[BracketTable]
    assert (
        get_type_hints(ports.VenueReads.income_window)["return"]
        == vm.VenueResult[tuple[vm.VenueIncome, ...]]
    )
    for protocol in (ports.VenueReads, ports.VenueWrites):
        descriptor = vars(protocol)["scope"]
        assert isinstance(descriptor, property)
        assert descriptor.fget is not None
        assert get_type_hints(descriptor.fget)["return"] is vm.VenueScope


def test_dispatch_token_is_an_immutable_detached_native_key_without_durability_claims() -> None:
    key = DispatchKey("ti_" + "0" * 26, DispatchPurpose.PRIMARY, 0, 0)
    token = ports.DispatchToken(key)
    object.__setattr__(key, "attempt", 2)
    assert token.key.attempt == 0
    assert token.key is not key
    with pytest.raises(FrozenInstanceError):
        token.__setattr__("key", key)
    with pytest.raises(TypeError, match="native DispatchKey"):
        ports.DispatchToken("not-a-capability")  # type: ignore[arg-type]
    assert tuple(token.__dataclass_fields__) == ("key",)


@pytest.mark.parametrize(
    "label",
    [
        "src/trader/execution/dispatch.py",
        "src/trader/execution/engine.py",
        "src/trader_domain/venue_models.py",
        "src/trader/adapters/binance/trade_face.py",
        "src/trader/sys/service/__init__.py",
    ],
)
def test_only_the_real_dispatcher_home_may_construct_a_dispatch_token(label: str) -> None:
    source = "from trader_domain.venue_ports import DispatchToken\nvalue = DispatchToken(key)\n"
    findings = scan_exec_boundaries(ast.parse(source), label)
    expected = (
        []
        if label == "src/trader/execution/dispatch.py"
        else [("EXC-6", "DispatchToken belongs to src/trader/execution/dispatch.py")]
    )
    assert [(finding.rule, finding.detail) for finding in findings] == expected


def test_events_port_is_a_real_scoped_async_iterator_not_a_coroutine_or_placeholder() -> None:
    method = ports.VenueEvents.events
    assert not inspect.iscoroutinefunction(method)
    assert tuple(inspect.signature(method).parameters) == ("self",)
    returned = get_type_hints(method)["return"]
    assert returned == AsyncIterator[user_events.UserEvent]
    assert get_origin(returned) is AsyncIterator
    descriptor = vars(ports.VenueEvents)["scope"]
    assert isinstance(descriptor, property)
    assert descriptor.fget is not None
    assert get_type_hints(descriptor.fget)["return"] is vm.VenueScope
    assert vars(ports)["UserEvent"] is user_events.UserEvent
    assert "VenueEvents" in ports.__all__
    with pytest.raises(TypeError, match="Protocols cannot be instantiated"):
        ports.VenueEvents()  # type: ignore[misc]
    source = Path(ports.__file__).read_text(encoding="utf-8")
    declared = [
        node
        for node in ast.parse(source).body
        if isinstance(node, ast.ClassDef) and node.name == "VenueEvents"
    ]
    assert len(declared) == 1
    actual = declared[0]
    if ast.get_docstring(actual) is not None:
        actual.body = actual.body[1:]
    expected = ast.parse(
        "class VenueEvents(Protocol):\n"
        "    @property\n"
        "    def scope(self) -> VenueScope: ...\n"
        "    def events(self) -> AsyncIterator[UserEvent]: ...\n"
    ).body[0]
    assert ast.dump(actual) == ast.dump(expected)


def test_new_l0_files_import_no_adapter_core_safebox_or_side_effect_library() -> None:
    domain = Path(__file__).parents[3] / "src/trader_domain"
    forbidden = {
        "trader",
        "trader_safebox",
        "trader_brain",
        "trader_harness",
        "trader_lab",
        "socket",
        "subprocess",
        "requests",
        "httpx",
        "aiohttp",
        "sqlite3",
        "time",
        "datetime",
        "os",
        "secrets",
        "random",
        "cryptography",
    }
    for name in ("venue_models.py", "venue_ports.py"):
        tree = ast.parse((domain / name).read_text(encoding="utf-8"))
        imported: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".", 1)[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".", 1)[0])
        assert not imported & forbidden, (name, sorted(imported & forbidden))
        assert not any(
            isinstance(node, ast.Name) and node.id in {"Any", "exec", "eval", "__import__"}
            for node in ast.walk(tree)
        )
