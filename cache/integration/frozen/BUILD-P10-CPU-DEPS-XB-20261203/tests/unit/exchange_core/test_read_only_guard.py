"""Phase 2 is READ SIDE ONLY: the public surface of the adapter has no write name.

The first test is the one the scope law asks for: it lists the public surface of every read-side
adapter type and fails on a name that contains ``place``, ``cancel``, ``modify``, ``transfer``,
``withdraw`` or ``listen``, or has ``set`` as a word. Its matcher is written here and shares
nothing with ``readonly.py``, so a weak matcher in the module cannot make the test pass. The rest
shows that the guard itself can fail: it refuses a class that does have such names.
"""

import importlib
import inspect
import pkgutil
import re
import typing

import pytest
from pydantic import ValidationError

from tests.unit.exchange_core.support import FakeReadAdapter
from trader.adapters.base.interface import (
    READ_METHODS,
    CoinMSource,
    DiagnosticsSource,
    ExchangeAdapter,
)
from trader.adapters.base.readonly import (
    ReadOnlyAdapterView,
    ReadOnlyCapability,
    WriteSurfaceError,
    is_write_name,
    name_words,
    prove_read_only,
    public_surface,
    write_names,
)
from trader_domain.clock import FakeTimeSource, ManualClock

# The task's list, matched independently of readonly.py.
LONG_STEMS = ("place", "cancel", "modify", "transfer", "withdraw", "listen")
WORD_STEMS = ("set",)


def independent_write_names(names: tuple[str, ...]) -> list[str]:
    """Names with a forbidden stem inside (long stems) or as a whole word (``set``)."""
    found = []
    for name in names:
        lowered = name.lower()
        words = re.findall(r"[a-z]+", re.sub(r"(?<=[a-z])(?=[A-Z])", "_", name).lower())
        if any(stem in lowered for stem in LONG_STEMS) or any(w in WORD_STEMS for w in words):
            found.append(name)
    return found


def noop(*_args: object) -> None:
    return None


def a_fake_adapter() -> FakeReadAdapter:
    clock = ManualClock(1_791_504_000 * 1_000_000_000)
    return FakeReadAdapter(clock, FakeTimeSource(clock, true_offset_ns=0))


# --- the surfaces that exist today ------------------------------------------------------------


def test_the_protocol_surface_has_no_write_name() -> None:
    surface = public_surface(ExchangeAdapter)
    assert set(READ_METHODS) <= set(surface)
    assert independent_write_names(surface) == []


def test_the_fake_adapter_and_the_view_have_no_write_name() -> None:
    for subject in (a_fake_adapter(), ReadOnlyAdapterView(a_fake_adapter()), ReadOnlyAdapterView):
        surface = public_surface(subject)
        assert surface, "an empty surface would make this test vacuous"
        assert independent_write_names(surface) == []


def test_the_view_exposes_the_protocol_and_its_proof_and_nothing_else() -> None:
    view = ReadOnlyAdapterView(a_fake_adapter())
    expected = set(typing.get_protocol_members(ExchangeAdapter))
    expected |= set(typing.get_protocol_members(DiagnosticsSource))  # what the reads noticed (F5)
    expected |= set(typing.get_protocol_members(CoinMSource))  # the COIN-M side (BX-DC-13)
    assert set(public_surface(view)) == expected | {"read_only_proof"}
    assert typing.get_protocol_members(DiagnosticsSource) == {"diagnostics"}
    assert "diagnostics" not in typing.get_protocol_members(ExchangeAdapter)  # it stays optional
    assert typing.get_protocol_members(CoinMSource) == {"coin_m_holdings"}
    assert "coin_m_holdings" not in typing.get_protocol_members(ExchangeAdapter)  # so does this


def test_the_real_adapters_of_the_binance_package_are_read_only() -> None:
    """Every class in ``trader.adapters.binance`` that offers ``server_time_ms`` is checked.

    The Binance adapter exists since Phase 2. If no class is found (renamed, moved, or its
    ``server_time_ms`` gone) the test FAILS: a skip would silently switch the guard off for the one
    class that talks to the exchange. It also fails the day such a class gains a write name.
    """
    package = importlib.import_module("trader.adapters.binance")
    checked: list[str] = []
    for info in pkgutil.walk_packages(package.__path__, prefix=f"{package.__name__}."):
        module = importlib.import_module(info.name)
        for _, cls in inspect.getmembers(module, inspect.isclass):
            if cls.__module__ == module.__name__ and hasattr(cls, "server_time_ms"):
                surface = public_surface(cls)
                assert independent_write_names(surface) == [], f"{cls.__qualname__}: {surface}"
                assert prove_read_only(cls).public_names == surface
                checked.append(cls.__qualname__)
    assert "BinanceAdapter" in checked, f"the Binance adapter was not found; checked: {checked}"


# --- the guard can fail ------------------------------------------------------------------------


class WithWrites:
    """A class that does have the names the guard must catch."""

    async def place_order(self) -> None: ...
    async def cancelAllOrders(self) -> None: ...  # noqa: N802
    async def modify_order(self) -> None: ...
    async def set_leverage(self) -> None: ...
    async def transfer_funds(self) -> None: ...
    async def withdraw(self) -> None: ...
    async def listen_key(self) -> None: ...
    async def placeorder(self) -> None: ...
    async def positions(self) -> None: ...


WRITE_NAMES = (
    "place_order",
    "cancelAllOrders",
    "modify_order",
    "set_leverage",
    "transfer_funds",
    "withdraw",
    "listen_key",
    "placeorder",
)


def test_the_independent_matcher_sees_every_write_name_of_the_bad_class() -> None:
    assert independent_write_names(public_surface(WithWrites)) == sorted(WRITE_NAMES)


def test_the_guard_refuses_a_class_with_write_names_and_lists_them() -> None:
    with pytest.raises(WriteSurfaceError) as raised:
        prove_read_only(WithWrites)
    assert set(raised.value.names) == set(WRITE_NAMES)
    assert "positions" not in raised.value.names
    assert "WithWrites" in str(raised.value)
    with pytest.raises(WriteSurfaceError):
        prove_read_only(WithWrites())


@pytest.mark.parametrize(
    "name",
    [
        "place_order", "placeOrder", "placeorder", "replace_order", "cancel", "cancel_all",
        "cancelorder", "modify", "modify_order", "amend_order", "set_leverage", "setMarginType",
        "transfer", "universal_transfer", "withdraw", "withdrawal_history", "listen_key",
        "start_listening", "submit", "send_order", "post_order", "put_order", "update_leverage",
        "write_state", "delete_order", "create_order", "subscribe_stream", "enable_futures",
        "disable_hedge", "change_margin_type", "adjust_margin", "flatten_all", "liquidate",
        "close_position", "close_positions", "closePosition", "enter_trade", "exit_position",
        "new_order", "newOrder",
    ],
)  # fmt: skip
def test_names_that_read_like_writes_are_caught(name: str) -> None:
    assert is_write_name(name)
    assert write_names((name,)) == (name,)


@pytest.mark.parametrize(
    "name",
    [
        "capabilities", "connect", "close", "server_time_ms", "server_time_offset", "exchange_info",
        "account_snapshot", "balances", "positions", "open_orders", "account_config",
        "symbol_config", "api_permissions", "api_trading_status", "book_tickers", "read_only_proof",
        "offset", "settle",
        "asset", "assets", "reset_window", "setup_notes", "amendments", "order_amendments",
        "get_order", "fills", "leverage_brackets", "fee_rates", "open_positions", "closed_orders",
        "newest",
    ],
)  # fmt: skip
def test_ordinary_read_names_are_not_caught(name: str) -> None:
    assert not is_write_name(name)


def test_words_split_snake_and_camel_case() -> None:
    assert name_words("cancelAllOrders") == ("cancel", "all", "orders")
    assert name_words("server_time_ms") == ("server", "time", "ms")
    assert name_words("HTTPRequest") == ("http", "request")


def test_a_class_that_hides_its_surface_behind_getattr_is_refused() -> None:
    class Dynamic:
        def __getattr__(self, name: str) -> object:
            return name

    with pytest.raises(WriteSurfaceError, match="dynamic attribute access"):
        prove_read_only(Dynamic)
    with pytest.raises(WriteSurfaceError, match="dynamic attribute access"):
        public_surface(Dynamic())

    class Dynamic2:
        def __getattribute__(self, name: str) -> object:
            return name

    with pytest.raises(WriteSurfaceError, match="dynamic attribute access"):
        prove_read_only(Dynamic2)


def test_a_dynamic_attribute_inherited_from_a_base_class_is_refused_too() -> None:
    class Base:
        def __getattr__(self, name: str) -> object:
            return name

    class Child(Base):
        async def positions(self) -> None: ...

    with pytest.raises(WriteSurfaceError):
        prove_read_only(Child)


def test_a_write_name_added_to_a_proven_class_breaks_the_proof() -> None:
    class Growing:
        async def positions(self) -> None: ...

    capability = prove_read_only(Growing)
    assert capability.matches(Growing)
    Growing.place_order = noop  # type: ignore[attr-defined]
    assert not capability.matches(Growing)
    with pytest.raises(WriteSurfaceError):
        prove_read_only(Growing)


# --- the capability object ---------------------------------------------------------------------


def test_a_capability_records_the_surface_and_cannot_be_forged() -> None:
    capability = prove_read_only(ReadOnlyAdapterView)
    assert capability.access == "READ_ONLY"
    assert capability.subject.endswith("ReadOnlyAdapterView")
    assert "positions" in capability.public_names
    assert capability.matches(ReadOnlyAdapterView)
    assert not capability.matches(ExchangeAdapter)  # a different surface
    forged = capability.model_dump()
    with pytest.raises(ValidationError, match="write name"):
        ReadOnlyCapability(**{**forged, "public_names": (*capability.public_names, "place_order")})
    with pytest.raises(ValidationError, match="hash"):
        ReadOnlyCapability(**{**forged, "surface_sha256": "0" * 64})
    with pytest.raises(ValidationError):
        ReadOnlyCapability(**{**forged, "access": "READ_WRITE"})
    with pytest.raises(ValidationError):
        capability.subject = "other"  # type: ignore[misc]


def test_the_view_carries_a_proof_of_its_own_class() -> None:
    view = ReadOnlyAdapterView(a_fake_adapter())
    assert view.read_only_proof.matches(ReadOnlyAdapterView)
    assert view.read_only_proof.matches(view)


def test_the_view_does_not_leak_the_wrapped_adapters_other_names() -> None:
    class Wide(FakeReadAdapter):
        async def place_order(self) -> None: ...

        async def withdraw(self) -> None: ...

    clock = ManualClock(1_791_504_000 * 1_000_000_000)
    wide = Wide(clock, FakeTimeSource(clock, true_offset_ns=0))
    with pytest.raises(WriteSurfaceError):
        prove_read_only(wide)  # the wide adapter itself is not read-only
    view = ReadOnlyAdapterView(wide)  # the view of it is
    for name in ("place_order", "withdraw", "working", "fail", "calls"):
        assert not hasattr(view, name)
    assert independent_write_names(public_surface(view)) == []


def test_every_view_method_delegates_by_name_so_nothing_is_missing() -> None:
    view_surface = set(public_surface(ReadOnlyAdapterView))
    assert set(READ_METHODS) <= view_surface
    for name in READ_METHODS:
        assert inspect.iscoroutinefunction(getattr(ReadOnlyAdapterView, name))
