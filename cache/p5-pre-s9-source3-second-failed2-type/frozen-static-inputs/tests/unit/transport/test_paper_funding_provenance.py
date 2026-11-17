"""Original transport metadata, not a factory or PAPER funding permission.

Every owned instance comes from the existing spied factory. Hostile changes are
restored before the original transport closes; no test sends an HTTP request.
"""

from __future__ import annotations

import asyncio
import os
import socket
import sys
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any

import pytest

from tests.conftest import PROJECT_ROOT
from tests.unit.scaffold.test_hypothesis import run_bounded
from trader.adapters.base.transport import (
    TransportKind,
    TransportSettings,
    create_transport,
)
from trader.adapters.base.transport import httpx2_transport as defining
from trader.sys.service import paper_funding as funding_source
from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from trader.adapters.base.transport.protocol import HttpTransport


_STATE = defining._original_paper_funding_transport_state
COLD_IMPORT_TIMEOUT_S = 30.0


@asynccontextmanager
async def _owner() -> AsyncIterator[tuple[HttpTransport, SystemClock]]:
    clock = SystemClock()
    owner = create_transport(
        TransportKind.HTTPX2,
        TransportSettings(
            allowed_origins=frozenset({"https://example.invalid"}),
            max_response_bytes=4096,
            max_concurrent_requests=1,
        ),
        clock,
    )
    try:
        yield owner, clock
    finally:
        await owner.aclose()


def test_actual_factory_owner_keeps_the_same_clock_and_truthful_close_state_without_connect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connects: list[bool] = []

    def connect(*_args: object, **_kwargs: object) -> None:
        connects.append(True)
        raise AssertionError("metadata must not connect")

    monkeypatch.setattr(socket.socket, "connect", connect)

    async def scenario() -> None:
        async with _owner() as (owner, clock):
            before = _STATE(owner)
            assert before[0] is clock
            assert before[1] is False
            await owner.aclose()
            after = _STATE(owner)
            assert after[0] is clock
            assert after[1] is True
            assert _STATE(owner) == after
            assert connects == []

    asyncio.run(scenario())


@pytest.mark.parametrize("damage", ["foreign", "subclass"])
def test_foreign_and_subclass_owners_refuse_before_any_donated_getter(damage: str) -> None:
    called: list[str] = []

    class Donor:
        def __getattribute__(self, name: str) -> object:
            called.append(name)
            raise AssertionError("foreign getter executed")

    class Derived(defining.Httpx2Transport):
        def __getattribute__(self, name: str) -> object:
            called.append(name)
            raise AssertionError("subclass getter executed")

    owner = Donor() if damage == "foreign" else object.__new__(Derived)
    with pytest.raises(TypeError, match=r"^PAPER_TRANSPORT_ORIGINAL_KIND_REQUIRED$"):
        _STATE(owner)
    assert called == []


@pytest.mark.parametrize("slot", ["_clock", "_closed", "send", "__getattribute__"])
def test_changed_class_surface_refuses_before_the_hostile_getter_and_restores(
    slot: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    called: list[str] = []

    def donor(_owner: object, *_args: object) -> Any:
        called.append(slot)
        raise AssertionError("changed class getter executed")

    async def scenario() -> None:
        async with _owner() as (owner, clock):
            assert _STATE(owner) == (clock, False)
            with monkeypatch.context() as patch:
                replacement = donor if slot == "__getattribute__" else property(donor)
                patch.setattr(defining.Httpx2Transport, slot, replacement, raising=False)
                with pytest.raises(ValueError, match=r"^PAPER_TRANSPORT_ORIGINAL_METHOD_CHANGED$"):
                    _STATE(owner)
                assert called == []
            assert _STATE(owner) == (clock, False)

    asyncio.run(scenario())


@pytest.mark.parametrize("method", ["send", "_new_client"])
def test_instance_method_shadow_is_refused_without_invoking_it(
    method: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    called: list[str] = []

    def donor(*_args: object, **_kwargs: object) -> None:
        called.append(method)
        raise AssertionError("shadow method executed")

    async def scenario() -> None:
        async with _owner() as (owner, clock):
            assert _STATE(owner) == (clock, False)
            namespace = vars(owner)
            before = dict(namespace)
            assert method not in namespace
            with monkeypatch.context() as patch:
                patch.setitem(namespace, method, donor)
                with pytest.raises(ValueError, match=r"^PAPER_TRANSPORT_ORIGINAL_METHOD_CHANGED$"):
                    _STATE(owner)
                assert called == []
            assert namespace.keys() == before.keys()
            assert all(namespace[name] is value for name, value in before.items())
            assert _STATE(owner) == (clock, False)

    asyncio.run(scenario())


def test_same_original_method_object_with_changed_code_refuses_without_execution(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def donor(_owner: object) -> None:
        raise AssertionError("changed original method executed")

    async def scenario() -> None:
        async with _owner() as (owner, clock):
            original = defining.Httpx2Transport._new_client
            assert original.__closure__ is None
            assert donor.__closure__ is None
            with monkeypatch.context() as patch:
                patch.setattr(original, "__code__", donor.__code__)
                with pytest.raises(ValueError, match=r"^PAPER_TRANSPORT_ORIGINAL_METHOD_CHANGED$"):
                    _STATE(owner)
            assert _STATE(owner) == (clock, False)

    asyncio.run(scenario())


@pytest.mark.parametrize("attribute", ["__defaults__", "__kwdefaults__"])
def test_changed_original_method_defaults_are_not_adopted(
    attribute: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner() as (owner, clock):
            original = defining.Httpx2Transport._new_client
            assert getattr(original, attribute) is None
            with monkeypatch.context() as patch:
                changed: object = (
                    (object(),) if attribute == "__defaults__" else {"extra": object()}
                )
                patch.setattr(original, attribute, changed)
                with pytest.raises(ValueError, match=r"^PAPER_TRANSPORT_ORIGINAL_METHOD_CHANGED$"):
                    _STATE(owner)
            assert _STATE(owner) == (clock, False)

    asyncio.run(scenario())


@pytest.mark.parametrize("damage", ["export", "code"])
def test_consumer_checks_the_original_role_before_calling_a_changed_checker(
    damage: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    called: list[bool] = []

    def donor_export(_owner: object) -> tuple[SystemClock, bool]:
        called.append(True)
        raise AssertionError("donated checker executed")

    def donor_code(_owner: object) -> None:
        raise AssertionError("modified checker code executed")

    async def scenario() -> None:
        async with _owner() as (owner, clock):
            assert funding_source._transport_state(owner) == (clock, False)
            with monkeypatch.context() as patch:
                if damage == "export":
                    patch.setattr(defining, "_original_paper_funding_transport_state", donor_export)
                else:
                    assert _STATE.__closure__ is None
                    assert donor_code.__closure__ is None
                    patch.setattr(_STATE, "__code__", donor_code.__code__)
                with pytest.raises(
                    funding_source.PaperFundingUnavailableError,
                    match=r"^PAPER_FUNDING_ORIGINAL_METHOD_CHANGED$",
                ):
                    funding_source._transport_state(owner)
                assert called == []
            assert funding_source._transport_state(owner) == (clock, False)
            assert _STATE(owner) == (clock, False)

    asyncio.run(scenario())


def test_a_nonboolean_closed_flag_refuses_without_coercing_its_truth(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called: list[bool] = []

    class Donor:
        def __bool__(self) -> bool:
            called.append(True)
            raise AssertionError("closed flag truth coercion executed")

    async def scenario() -> None:
        async with _owner() as (owner, clock):
            with monkeypatch.context() as patch:
                patch.setattr(owner, "_closed", Donor())
                with pytest.raises(ValueError, match=r"^PAPER_TRANSPORT_ORIGINAL_STATE_CHANGED$"):
                    _STATE(owner)
                assert called == []
            assert _STATE(owner) == (clock, False)

    asyncio.run(scenario())


_COLD_ALIAS = r"""
import asyncio
import importlib
import sys
from trader.adapters.base.transport import TransportKind, TransportSettings, create_transport
from trader.adapters.base.transport import httpx2_transport as defining
from trader_domain.clock import SystemClock

async def scenario():
    clock = SystemClock()
    owner = create_transport(TransportKind.HTTPX2, TransportSettings(
        allowed_origins=frozenset({'https://example.invalid'}),
        max_response_bytes=4096, max_concurrent_requests=1), clock)
    original = defining.Httpx2Transport
    called = []
    class Donor:
        def __new__(cls, *args, **kwargs):
            called.append(True)
            raise AssertionError('donated transport constructor executed')
    try:
        assert 'trader.sys.service.paper_funding' not in sys.modules
        defining.Httpx2Transport = Donor
        source = importlib.import_module('trader.sys.service.paper_funding')
        try:
            source._transport_state(owner)
        except source.PaperFundingUnavailableError:
            pass
        else:
            raise AssertionError('consumer adopted the replaced defining class')
        assert called == []
    finally:
        defining.Httpx2Transport = original
        await owner.aclose()
    state = defining._original_paper_funding_transport_state(owner)
    assert state[0] is clock and state[1] is True

asyncio.run(scenario())
"""


def test_class_alias_replaced_before_cold_consumer_import_never_becomes_its_original() -> None:
    done = run_bounded(
        [sys.executable, "-I", "-X", "utf8", "-c", _COLD_ALIAS],
        cwd=PROJECT_ROOT,
        env=dict(os.environ),
        timeout_s=COLD_IMPORT_TIMEOUT_S,
    )
    assert done.returncode == 0, (done.stdout, done.stderr)
    assert done.stdout == ""
    assert done.stderr == ""
