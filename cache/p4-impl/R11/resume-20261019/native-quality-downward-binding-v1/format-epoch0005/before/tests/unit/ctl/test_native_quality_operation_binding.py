"""Original metadata binding and lower dispatch, without a live runtime."""

import ast
import inspect
from typing import TYPE_CHECKING, cast

import pytest

import trader.admin.ctl.market_source as bridge
import trader.marketdata.publisher as publisher_module
import trader.risk.market_source as controller
from tests.unit.ctl import test_stage_a_wiring as prior
from trader_domain.market_source import (
    _make_native_quality_operation_binding,
    _NativeQualityLease,
    _NativeQualityOperations,
    _NativeQualityRun,
    _NativeQualityValidate,
    _ProducerCompletion,
    _ProducerInvocation,
)
from trader_domain.quality_publication import (
    NativeQualityPassPublication,
    NativeQualityUnavailableError,
)


if TYPE_CHECKING:
    from collections.abc import Callable


def _originals() -> _NativeQualityOperations:
    return (
        bridge.BinanceMarketSource,
        cast("_NativeQualityRun", bridge._NQ_RUN),
        cast("_NativeQualityValidate", bridge._NQ_VALIDATE),
        cast("_NativeQualityLease", bridge._NQ_LEASE),
    )


def test_empty_metadata_is_unavailable_and_exact_rebinding_is_idempotent() -> None:
    bind, read = _make_native_quality_operation_binding()
    with pytest.raises(NativeQualityUnavailableError, match="metadata is not installed"):
        read()
    originals = _originals()
    bind(*originals)
    retained = read()
    assert all(a is b for a, b in zip(retained, originals, strict=True))
    bind(*originals)
    assert read() is retained


@pytest.mark.parametrize("position", [0, 1, 2, 3])
def test_conflicting_preseed_never_invokes_functions(position: int) -> None:
    bind, read = _make_native_quality_operation_binding()
    originals = _originals()
    bind(*originals)
    retained = read()
    called: list[object] = []

    class OtherSource:
        pass

    def donor(*args: object) -> object:
        called.extend(args)
        raise AssertionError("conflicting metadata must not dispatch")

    offered: list[object] = list(originals)
    offered[position] = OtherSource if position == 0 else donor
    with pytest.raises(TypeError, match="metadata is already installed"):
        bind(*cast("_NativeQualityOperations", tuple(offered)))
    assert called == []
    assert read() is retained


@pytest.mark.parametrize("position", [0, 1, 2, 3])
def test_nonfunction_metadata_refuses_without_call_protocol(position: int) -> None:
    bind, read = _make_native_quality_operation_binding()
    called: list[object] = []

    class Foreign:
        def __call__(self, *args: object) -> object:
            called.extend(args)
            raise AssertionError("foreign callable metadata must not dispatch")

    offered: list[object] = list(_originals())
    offered[position] = Foreign()
    with pytest.raises(TypeError, match="original class and functions"):
        bind(*cast("_NativeQualityOperations", tuple(offered)))
    with pytest.raises(NativeQualityUnavailableError, match="metadata is not installed"):
        read()
    assert called == []


def test_conflict_blocks_original_bind_before_registry_or_link_callbacks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bind, _read = _make_native_quality_operation_binding()
    kind, _run, validate, lease = _originals()
    called: list[object] = []
    attempted: list[bool] = []

    def donor(*args: object) -> object:
        called.extend(args)
        raise AssertionError("preseed donor must not execute")

    bind(kind, cast("_NativeQualityRun", donor), validate, lease)

    def install(
        source_kind: type[object],
        run: _NativeQualityRun,
        check: _NativeQualityValidate,
        original_lease: _NativeQualityLease,
    ) -> None:
        attempted.append(True)
        bind(source_kind, run, check, original_lease)

    monkeypatch.setattr(bridge, "_BIND_NATIVE_QUALITY_OPERATIONS", install)
    monkeypatch.setattr(bridge.BinanceMarketSource, "_registry", donor)
    monkeypatch.setattr(bridge.BinanceMarketSource, "_check_links", donor)
    with pytest.raises(TypeError, match="metadata is already installed"):
        prior._world(history=False)
    assert attempted == [True]
    assert called == []


@pytest.mark.parametrize("method", ["_run_native_quality", "_validate_native_quality_update"])
def test_lower_native_dispatch_refuses_changed_class_before_donor(
    method: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = prior._world(history=False)
    assert type(world.source.produce_native_quality()) is NativeQualityPassPublication
    before = world.repository._capture_root()
    called: list[object] = []

    def donor(*args: object) -> object:
        called.extend(args)
        raise AssertionError("changed original class must not dispatch")

    monkeypatch.setattr(bridge.BinanceMarketSource, method, donor)
    with pytest.raises(NativeQualityUnavailableError, match="original native bridge required"):
        world.hub._publisher._produce_native_quality(world.source)
    assert (
        controller._native_completion_lease(
            world.source,
            cast("_ProducerInvocation", object()),
            cast("_ProducerCompletion", object()),
            object(),
            _originals(),
        )
        is None
    )
    assert called == []
    assert world.repository._capture_root() is before


@pytest.mark.parametrize("method", ["_run_native_quality", "_validate_native_quality_update"])
def test_lower_native_dispatch_refuses_descriptor_without_get(
    method: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = prior._world(history=False)
    assert type(world.source.produce_native_quality()) is NativeQualityPassPublication
    before = world.repository._capture_root()
    called: list[object] = []

    class DonorDescriptor:
        def __get__(self, instance: object, owner: type[object] | None = None) -> object:
            called.append((instance, owner))
            raise AssertionError("changed class descriptor must not be resolved")

    monkeypatch.setattr(bridge.BinanceMarketSource, method, DonorDescriptor())
    with pytest.raises(NativeQualityUnavailableError, match="original native bridge required"):
        world.hub._publisher._produce_native_quality(world.source)
    assert (
        controller._native_completion_lease(
            world.source,
            cast("_ProducerInvocation", object()),
            cast("_ProducerCompletion", object()),
            object(),
            _originals(),
        )
        is None
    )
    assert called == []
    assert world.repository._capture_root() is before


def test_original_registered_positive_reads_metadata_only_outside_cas(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = prior._world(history=False)
    publication = world.repository._publication
    original_publisher = cast(
        "Callable[[], _NativeQualityOperations]",
        vars(publisher_module)["_READ_NATIVE_QUALITY_OPERATIONS"],
    )
    original_controller = cast(
        "Callable[[], _NativeQualityOperations]",
        vars(controller)["_READ_NATIVE_QUALITY_OPERATIONS"],
    )
    seen: list[str] = []

    def read_publisher() -> _NativeQualityOperations:
        assert publication.acquire(blocking=False)
        publication.release()
        seen.append("publisher")
        return original_publisher()

    def read_controller() -> _NativeQualityOperations:
        assert publication.acquire(blocking=False)
        publication.release()
        seen.append("controller")
        return original_controller()

    monkeypatch.setattr(publisher_module, "_READ_NATIVE_QUALITY_OPERATIONS", read_publisher)
    monkeypatch.setattr(controller, "_READ_NATIVE_QUALITY_OPERATIONS", read_controller)
    before = world.repository._capture_root()
    assert type(world.source.produce_native_quality()) is NativeQualityPassPublication
    after = world.repository._capture_root()
    assert after is not before
    assert after.market.native_quality.last_winner is not None
    assert (
        after.market.native_quality.continuation is after.market.native_quality.last_winner.history
    )
    assert seen == ["publisher", "controller"]


def test_lower_imports_and_initial_cas_have_no_upward_metadata_dispatch() -> None:
    for module in (publisher_module, controller):
        tree = ast.parse(inspect.getsource(module))
        imports = [n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
        assert not any(name and name.startswith("trader.admin") for name in imports)
    store = ast.parse(inspect.getsource(controller._store_native_candidate))
    calls = {
        node.func.id
        for node in ast.walk(store)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert calls == {"native_check"}
    assert "_READ_NATIVE_QUALITY_OPERATIONS" not in calls
    assert "_BIND_NATIVE_QUALITY_OPERATIONS" not in calls
    assert not any(isinstance(n, ast.Import | ast.ImportFrom) for n in ast.walk(store))
