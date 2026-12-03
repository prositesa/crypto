"""One original filled/protected PAPER position, backend SIGKILL and same-file restart.

Only existing public HTTP/WS/brain peers supply scenario DATA. Both backend lifetimes
construct the original Core/Service/Risk/PaperVenue graph. Ordinary Linux UID evidence
here does not qualify S11, S12 publication, PID1, IMAGE, TLS or explicit CLI commissioning.
"""

from __future__ import annotations

import asyncio
import json
import os
import select
import signal
import socket
import struct
import sys
import traceback
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from subprocess import TimeoutExpired
from types import CodeType
from typing import TYPE_CHECKING

import pytest
from pydantic import TypeAdapter

from tests.integration.service import test_p5_recorded_outage_recovery as filled
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.owned_subprocess import DescendantOwner, run_owned
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.config.support import row
from tests.unit.ctl import test_market_loopback_hub as peer
from tests.unit.service import test_default_paper_full_path as original
from tests.unit.service import test_native_paper_order_records as actors
from tests.unit.service.test_native_paper_financial_source import actual_core
from tests.unit.service.test_native_paper_inputs import _join_actual_core_worker
from trader.adapters.paper.venue import PaperVenue
from trader.config import load_settings
from trader.config.keys import EXEC_REPORT_WAIT_MS, PHASE_5_JOURNAL_KEYS
from trader.execution.engine import ExecutionReport
from trader.execution.protection import ProtectionStatus
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.journal_db import key_text
from trader.store.repos.paper import _NativeFlatHistory
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import paper_financial_source
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader_domain.canonical_json import CanonicalJsonError, loads_strict
from trader_domain.clock import NS_PER_MS, NS_PER_S, SystemClock
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_machine import OrderRecord, OrderState
from trader_domain.paper_financial import encode_financial
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_state import StateStatus
from trader_domain.venue_models import AlgoRequest, AlgoStatus, AlgoType, OrderRequest
from trader_domain.venue_ports import DispatchToken

if TYPE_CHECKING:
    import subprocess
    from collections.abc import Iterator

    from tests.unit.binance_read.rig import LoopbackRig
    from trader.config.settings import Settings
    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread
    from trader_domain.exec_ids import DispatchKey

_ROOT = Path(__file__).resolve().parents[3]
_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
_FRAME_BYTES = 262_144
_TEST_CLOCK = SystemClock()
_RETAINED_BACKENDS: list[_Backend] = []
_CHILD = r"""import socket,sys,traceback
from pathlib import Path
root,directory,control,mode,horizon=sys.argv[1:]
sys.path[:0]=[root,str(Path(root)/'src')]
from trader_domain.clock import SystemClock
clock=SystemClock()
channel=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
primary=None
try:
    remaining=(int(horizon)-clock.monotonic_ns())/1_000_000_000
    assert remaining>0
    channel.settimeout(remaining)
    channel.connect(control.encode('utf-8'))
    from tests.integration.service.test_p19_paper_process_recovery import _backend_main
    _backend_main(Path(directory),mode,channel,int(horizon))
except BaseException as error:
    primary=error
    try:
        rendered=''.join(traceback.TracebackException.from_exception(
            error,capture_locals=False
        ).format(chain=True))
        safe=rendered.encode('ascii','backslashreplace').decode('ascii')
        if len(safe)>262144:
            safe=safe[:131072]+'\n... traceback truncated ...\n'+safe[-131072:]
        sys.stderr.write(safe)
        sys.stderr.flush()
    except BaseException as capture:
        primary=BaseExceptionGroup('backend and diagnostic capture failed',[error,capture])
        raise primary from None
    raise
finally:
    try:
        channel.close()
    except BaseException as cleanup:
        if primary is not None:
            raise BaseExceptionGroup(
                'backend and control retirement failed',[primary,cleanup]
            ) from None
        raise
"""


def _stage(name: str) -> None:
    sys.stderr.write(f"P19_STAGE {name} mono_ns={_TEST_CLOCK.monotonic_ns()}\n")
    sys.stderr.flush()


@contextmanager
def _child_diagnostics() -> Iterator[None]:
    try:
        yield
    except BaseException as error:
        try:
            rendered = "".join(
                traceback.TracebackException.from_exception(error, capture_locals=False).format(
                    chain=True
                )
            )
            safe = rendered.encode("ascii", "backslashreplace").decode("ascii")
            if len(safe) > _FRAME_BYTES:
                half = _FRAME_BYTES // 2
                safe = safe[:half] + "\n... traceback truncated ...\n" + safe[-half:]
            sys.stderr.write(safe)
            sys.stderr.flush()
        except BaseException as capture:  # noqa: BLE001 -- Preserve diagnostic interruption alongside the original failure.
            raise BaseExceptionGroup(
                "original backend and diagnostic capture failed", [error, capture]
            ) from None
        raise


def _remaining(horizon_ns: int) -> float:
    remaining = (horizon_ns - _TEST_CLOCK.monotonic_ns()) / NS_PER_S
    if remaining <= 0:
        raise TimeoutError("original backend horizon expired")
    return remaining


def _read_exact(channel: socket.socket, size: int, horizon_ns: int) -> bytes:
    pieces = bytearray()
    while len(pieces) < size:
        channel.settimeout(_remaining(horizon_ns))
        piece = channel.recv(size - len(pieces))
        if not piece:
            raise EOFError("owned backend closed before its observation")
        pieces.extend(piece)
    return bytes(pieces)


def _receive(channel: socket.socket, horizon_ns: int) -> dict[str, object]:
    size = int.from_bytes(_read_exact(channel, 4, horizon_ns), "big")
    assert 0 < size <= _FRAME_BYTES
    value = json.loads(_read_exact(channel, size, horizon_ns))
    assert isinstance(value, dict)
    return value


def _send(channel: socket.socket, value: dict[str, object], horizon_ns: int) -> None:
    data = json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    assert 0 < len(data) <= _FRAME_BYTES
    channel.settimeout(_remaining(horizon_ns))
    channel.sendall(len(data).to_bytes(4, "big") + data)


@contextmanager
def _submissions() -> Iterator[dict[str, list[tuple[str, str, str]]]]:
    """Separate public handoff/re-entry from the original pre-dedup write boundary."""
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(before) if name is None)
    codes = {
        PaperVenue.submit_order.__code__: "public_order",
        PaperVenue.submit_algo.__code__: "public_algo",
        PaperVenue._write.__code__: "write",
    }
    calls: dict[str, list[tuple[str, str, str]]] = {
        name: [] for name in ("public_order", "public_algo", "order", "algo")
    }

    def entered(actual: CodeType, _offset: int) -> None:
        kind = codes.get(actual)
        if kind is None:
            return
        frame = sys._getframe(1)
        assert frame.f_code is actual
        if kind == "write":
            operation = frame.f_locals["operation"]
            assert isinstance(operation, str)
            if operation == "SUBMIT_ORDER":
                kind = "order"
            elif operation == "SUBMIT_ALGO":
                kind = "algo"
            else:
                return
        else:
            operation = "SUBMIT_ORDER" if kind == "public_order" else "SUBMIT_ALGO"
        token, request = frame.f_locals["token"], frame.f_locals["request"]
        assert isinstance(token, DispatchToken)
        assert isinstance(request, (OrderRequest, AlgoRequest))
        assert token.key == request.dispatch_key
        calls[kind].append((operation, token.key.purpose.value, request.client_id))

    monitor.use_tool_id(tool, "p19-paper-native-submissions")
    callback = monitor.register_callback(tool, monitor.events.PY_START, entered)
    events = {code: monitor.get_local_events(tool, code) for code in codes}
    try:
        for code in codes:
            monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield calls
    finally:
        for code, previous in events.items():
            monitor.set_local_events(tool, code, previous)
        monitor.register_callback(tool, monitor.events.PY_START, callback)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == before


def _submission_diagnostic(
    observed: dict[str, list[tuple[str, str, str]]],
) -> dict[str, object]:
    return {
        "counts": {kind: len(rows) for kind, rows in observed.items()},
        "calls": {kind: tuple(rows) for kind, rows in observed.items()},
    }


@contextmanager
def _seed_submit_diagnostics() -> Iterator[None]:
    """Retain only the actual public submit's final code/state before seed cleanup."""
    monitor = sys.monitoring
    code = ProductionExecutionBootstrap.submit_paper.__code__
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(before) if name is None)
    observed: dict[str, str | None] = {}

    def returned(actual: CodeType, _offset: int, result: object) -> None:
        if actual is code and isinstance(result, ExecutionReport):
            observed["code"] = None if result.code is None else result.code.value
            observed["order_state"] = (
                None if result.order_state is None else result.order_state.value
            )

    monitor.use_tool_id(tool, "p19-original-seed-submit-result")
    callback = monitor.register_callback(tool, monitor.events.PY_RETURN, returned)
    events = monitor.get_local_events(tool, code)
    try:
        monitor.set_local_events(tool, code, monitor.events.PY_RETURN)
        try:
            yield
        except AssertionError as error:
            note = json.dumps(observed, ensure_ascii=True, separators=(",", ":"))
            error.add_note("P19 original submit_paper final result: " + note[:_FRAME_BYTES])
            raise
    finally:
        monitor.set_local_events(tool, code, events)
        monitor.register_callback(tool, monitor.events.PY_RETURN, callback)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == before


def _crossed_levels(value: object) -> dict[str, tuple[tuple[str, str], ...]]:
    assert isinstance(value, dict)
    result: dict[str, tuple[tuple[str, str], ...]] = {}
    for side in ("bids", "asks"):
        rows = value[side]
        assert isinstance(rows, list)
        levels: list[tuple[str, str]] = []
        for level in rows:
            assert isinstance(level, list)
            assert len(level) == 2
            price, quantity = level
            assert isinstance(price, str)
            assert isinstance(quantity, str)
            levels.append((price, quantity))
        result[side] = tuple(levels)
    return result


def _machine_rows(rows: tuple[tuple[DispatchKey, str], ...]) -> list[list[str]]:
    return [[key_text(key), raw] for key, raw in rows]


def _machine_row_diagnostic(  # noqa: C901 -- Bounded paths only; never expose row payloads or alter the original equality.
    current: dict[str, list[list[str]]], expected: dict[str, object]
) -> dict[str, object]:
    paths: list[str] = []
    counts: dict[str, list[int]] = {}

    def mark(path: str) -> None:
        if len(paths) < 64:
            paths.append(path[:240])

    def changed(before: object, after: object, path: str) -> None:
        if before == after or len(paths) >= 64:
            return
        if isinstance(before, dict) and isinstance(after, dict):
            for index, field in enumerate(sorted(before.keys() | after.keys())):
                name = (
                    field
                    if isinstance(field, str)
                    and field.isascii()
                    and field.isidentifier()
                    and len(field) <= 64
                    else f"[field{index}]"
                )
                child = f"{path}.{name}"
                if field not in before or field not in after:
                    mark(child)
                else:
                    changed(before[field], after[field], child)
        elif isinstance(before, list) and isinstance(after, list):
            if len(before) != len(after):
                mark(f"{path}.length")
            for index, (left, right) in enumerate(zip(before, after, strict=False)):
                changed(left, right, f"{path}[{index}]")
        else:
            mark(path)

    for group, rows in current.items():
        old = expected[group]
        if not isinstance(old, list):
            mark(f"{group}.shape")
            continue
        counts[group] = [len(old), len(rows)]
        if len(old) != len(rows):
            changed(len(old), len(rows), f"{group}.length")
        for index, (before, after) in enumerate(zip(old, rows, strict=False)):
            path = f"{group}[{index}]"
            if (
                not isinstance(before, list)
                or len(before) != 2
                or not isinstance(before[0], str)
                or not isinstance(before[1], str)
            ):
                mark(f"{path}.shape")
                continue
            changed(before[0], after[0], f"{path}.dispatch_key")
            if before[1] == after[1]:
                continue
            if group == "dispatch_states":
                changed(before[1], after[1], f"{path}.state")
                continue
            try:
                previous = loads_strict(before[1].encode("utf-8"))
                actual = loads_strict(after[1].encode("utf-8"))
            except CanonicalJsonError:
                mark(f"{path}.decode_error")
            else:
                if previous == actual:
                    changed(before[1], after[1], f"{path}.json_encoding")
                else:
                    changed(previous, actual, path)
    return {
        "row_counts_before_after": counts,
        "changed_paths": paths,
        "path_limit_reached": len(paths) == 64,
    }


def _database_identities(settings: Settings) -> dict[str, list[int]]:
    directory = settings.bootstrap.data_path()
    return {
        name: [status.st_dev, status.st_ino]
        for name in ("core.db", "paper.db")
        for status in [(directory / name).stat()]
    }


def _assert_recovered_orders(
    current: object,
    expected: object,
    *,
    lifetime_started_ns: int,
    observed_ns: int,
    horizon_ns: int,
) -> None:
    """Keep every order field exact except a genuine, nonregressing QUERY watermark."""
    assert 0 <= lifetime_started_ns <= observed_ns < horizon_ns
    if not isinstance(current, list) or not isinstance(expected, list):
        raise TypeError("native order rows must remain lists")
    assert len(current) == len(expected)
    decoder = TypeAdapter(OrderRecord)
    for index, (actual_row, previous_row) in enumerate(zip(current, expected, strict=True)):
        if (
            not isinstance(actual_row, list)
            or not isinstance(previous_row, list)
            or len(actual_row) != 2
            or len(previous_row) != 2
            or not isinstance(actual_row[0], str)
            or not isinstance(previous_row[0], str)
            or not isinstance(actual_row[1], str)
            or not isinstance(previous_row[1], str)
        ):
            raise AssertionError(f"native order row {index} shape changed")
        same_key = actual_row[0] == previous_row[0]
        assert same_key, {"row": index, "changed_field": "dispatch_key"}
        actual = decoder.validate_json(actual_row[1], strict=True)
        previous = decoder.validate_json(previous_row[1], strict=True)
        previous_ns, actual_ns = previous.last_observed_mono_ns, actual.last_observed_mono_ns
        # Original terminal-step preserves the native facts and advances only
        # max(old, QUERY.observed_mono_ns), sampled after the actual venue read.
        same_native_facts = replace(actual, last_observed_mono_ns=previous_ns) == previous
        assert same_native_facts, _machine_row_diagnostic(
            {"orders": [actual_row]}, {"orders": [previous_row]}
        )
        times = {"row": index, "before_mono_ns": previous_ns, "after_mono_ns": actual_ns}
        if previous_ns is not None:
            nonregressing = actual_ns is not None and actual_ns >= previous_ns
            assert nonregressing, times
        if actual_ns != previous_ns:
            fresh = actual_ns is not None and lifetime_started_ns <= actual_ns <= observed_ns
            assert fresh, times


def _audit_cut(
    writer: WriterConnection,
    clock: SystemClock,
    *,
    horizon_ns: int,
    previous: object = None,
) -> dict[str, object]:
    def check() -> None:
        _remaining(horizon_ns)

    with writer.read_budget(check):
        head = AuditLog(writer, clock, abort_check=check).verify()
        assert writer.lock_still_held()
        assert writer.query("PRAGMA synchronous") == [(2,)]
        assert writer.query("PRAGMA quick_check") == [("ok",)]
        if previous is not None:
            assert isinstance(previous, dict)
            assert writer.query(
                "SELECT row_hash FROM audit_log WHERE seq=?", (previous["sequence"],)
            ) == [(previous["row_hash"],)]
            assert head.sequence >= previous["sequence"]
    return {"database": head.database_name, "sequence": head.sequence, "row_hash": head.row_hash}


async def _paper_lifetime(  # noqa: PLR0913, PLR0917, PLR0915 -- Distinct original owners, immutable horizon and private control stay explicit.
    settings: Settings,
    store: ExecutionStoreRuntime,
    core: WriterThread,
    rig: LoopbackRig,
    streams: peer.LoopbackStreams,
    mode: str,
    expected: dict[str, object],
    channel: socket.socket,
    horizon_ns: int,
) -> dict[str, object]:
    initial = (rig, streams, settings, store)
    exchange = actors._declared_native_exchange(rig.futures.server_time_ms())
    peer_book = exchange.books["BTCUSDT", 1]
    if mode == "restore":
        continued_update_id = expected["peer_book_update_id"]
        assert type(continued_update_id) is int
        # The external exchange continues across the consumer's process death.
        # Retain its actual observed counter, not the new fixture's genesis ID.
        peer_book.baseline = continued_update_id
        peer_book.revision = peer_book.previous_depth = 0
    clock = rig.clock
    assert isinstance(clock, SystemClock)
    lifetime_started_ns = clock.monotonic_ns()
    with (
        pytest.MonkeyPatch.context() as patch,
        original._one_listed_contract(rig),
        filled._external_crossing(patch) as controlled,
        _submissions() as observed_submissions,
    ):
        submissions, protective = observed_submissions["order"], observed_submissions["algo"]
        if mode == "restore":
            controlled.crossed = _crossed_levels(expected["peer_crossed"])
        _stage("runtime-enter")
        async with original._default_runtime(initial, patch) as (owner, _public):
            with (
                original._startup_primary_peer(owner, initial, exchange=exchange),
                _child_diagnostics(),
            ):
                _stage("paper-start")
                runtime = await owner.start_paper()
                _stage("paper-return")
                assert runtime is not None
                service = owner.paper_service_for_admin()
                assert service is not None
                assert service.runtime is runtime
                paper = runtime._paper
                assert paper is not None
                if mode == "seed":
                    with _seed_submit_diagnostics():
                        assert (
                            await filled._seed_protected_position(owner, service, controlled, clock)
                            is paper
                        )
                    execution = service._execution
                    assert execution is not None
                    machine = runtime.require_started_repository().machine_snapshot()
                    machine_rows = {
                        "orders": _machine_rows(machine.orders),
                        "dispatches": _machine_rows(machine.dispatches),
                        "dispatch_states": _machine_rows(machine.dispatch_states),
                    }
                    assert machine_rows["orders"]
                    assert machine_rows["dispatches"]
                    primaries = [
                        key
                        for key, _raw in machine.orders
                        if key.purpose is DispatchPurpose.PRIMARY
                    ]
                    assert len(primaries) == 1
                    terminal = execution._records.order(primaries[0])
                    assert terminal is not None
                    assert terminal.state is OrderState.FILLED
                    assert terminal.cumulative_quantity > 0
                    core_handle, core_cut = await core.run(
                        lambda writer: (writer, _audit_cut(writer, clock, horizon_ns=horizon_ns))
                    )
                    # Observe the original desk on its admitted event loop, before
                    # holding PAPER's physical read. Its immutable records are DATA
                    # for comparison with the later census, not a later desk read.
                    (cover,) = runtime.require_native_protection()._owner.desk.covers()
                    verified_status = cover.status
                    assert verified_status is ProtectionStatus.VERIFIED
                    verified_trade, verified_algo = cover.trade, cover.algo
                    assert verified_algo is not None
                    verified_at = verified_trade.protection_verified_mono_ns
                    assert verified_at is not None
                    protection_observed_at = clock.monotonic_ns()
                    assert verified_at <= protection_observed_at < horizon_ns
                    assert verified_trade.entry_client_id == terminal.client_id
                    assert verified_trade.filled_quantity == terminal.cumulative_quantity
                    assert {order_id for order_id, _ in verified_trade.fill_ids} == {
                        terminal.order_id
                    }
                    read_code = next(
                        value
                        for value in type(paper).native_flat_history.__code__.co_consts
                        if isinstance(value, CodeType) and value.co_name == "read"
                    )
                    monitor = sys.monitoring
                    before = tuple(monitor.get_tool(index) for index in range(6))
                    tool = next(index for index, name in enumerate(before) if name is None)

                    def hold_completed_census(
                        actual: CodeType, _offset: int, value: object
                    ) -> None:
                        if actual is not read_code:
                            return
                        _stage("census-physical")
                        census_observed_at = clock.monotonic_ns()
                        assert protection_observed_at <= census_observed_at < horizon_ns
                        assert isinstance(value, _NativeFlatHistory)
                        assert value.writer is not None
                        writer = value.writer()
                        assert writer is not None
                        assert value.financial is not None
                        (saved,) = value.latest
                        assert saved is not None
                        (engine,) = saved.transition.state.engines
                        assert engine.quantity > 0
                        assert engine.fills
                        assert verified_trade.open_quantity == engine.quantity
                        assert {fill.order_id for fill in engine.fills} == {terminal.order_id}
                        assert value.financial.fill_ids
                        retained = [
                            row
                            for row in engine.orders
                            if row.request.client_id == terminal.client_id
                        ]
                        assert len(retained) == 1
                        assert retained[0].order_id == terminal.order_id
                        assert retained[0].status.value == "FILLED"
                        stops = [
                            row.request.client_id
                            for row in engine.algos
                            if row.request.algo_type is AlgoType.STOP_MARKET
                            and row.status is AlgoStatus.NEW
                        ]
                        assert stops
                        assert verified_algo.request.client_id in stops
                        assert len(submissions) == 1, _submission_diagnostic(observed_submissions)
                        assert submissions[0] == (
                            "SUBMIT_ORDER",
                            DispatchPurpose.PRIMARY.value,
                            terminal.client_id,
                        ), _submission_diagnostic(observed_submissions)
                        assert protective, _submission_diagnostic(observed_submissions)
                        assert (
                            "SUBMIT_ALGO",
                            verified_algo.request.dispatch_key.purpose.value,
                            verified_algo.request.client_id,
                        ) in protective, _submission_diagnostic(observed_submissions)
                        assert controlled.crossed is not None
                        paper_cut = _audit_cut(writer, clock, horizon_ns=horizon_ns)
                        # Re-probe the original kernel lock without waiting on another
                        # Writer queue while this physical PAPER read is held.
                        assert core_handle.lock_still_held()
                        assert core_handle.file_problems() == []
                        (saved,) = value.latest
                        assert saved is not None
                        peer_update_id = peer_book.baseline + peer_book.revision
                        assert engine.book_update_id is not None
                        assert peer_update_id >= engine.book_update_id
                        result: dict[str, object] = {
                            "identity": {
                                "intent_id": primaries[0].intent_id,
                                "client_id": terminal.client_id,
                                "order_id": terminal.order_id,
                            },
                            "financial": encode_financial(value.financial).decode("ascii"),
                            "fill_ids": list(value.financial.fill_ids),
                            "filled_quantity": str(terminal.cumulative_quantity),
                            "position_quantity": str(engine.quantity),
                            "protection_clients": stops,
                            "protection_status": verified_status.value,
                            "protection_verified_mono_ns": verified_at,
                            "protection_observed_mono_ns": protection_observed_at,
                            "census_observed_mono_ns": census_observed_at,
                            "peer_crossed": controlled.crossed,
                            "peer_book_update_id": peer_update_id,
                            "committed_book_update_id": engine.book_update_id,
                            "protective_submissions": len(protective),
                            "identities": _database_identities(settings),
                            "saved_event_id": saved.event_id,
                            "saved_sequence": saved.sequence,
                            "core": core_cut,
                            "paper": paper_cut,
                            "submissions": len(submissions),
                            **machine_rows,
                        }
                        _send(channel, result, horizon_ns)
                        # This original PAPER read/Writer remains active until actual SIGKILL.
                        # No quiesce, Service.close, Runtime.close or Store.close precedes it.
                        _read_exact(channel, 1, horizon_ns)
                        raise AssertionError("seed must terminate by the parent's held pidfd")

                    monitor.use_tool_id(tool, "p19-paper-durable-census-kill")
                    callback = monitor.register_callback(
                        tool, monitor.events.PY_RETURN, hold_completed_census
                    )
                    events = monitor.get_local_events(tool, read_code)
                    try:
                        monitor.set_local_events(tool, read_code, monitor.events.PY_RETURN)
                        _stage("census-admit")
                        await paper.native_flat_history(deadline_ns=horizon_ns)
                        raise AssertionError("seed native census returned without the actual kill")
                    finally:
                        monitor.set_local_events(tool, read_code, events)
                        monitor.register_callback(tool, monitor.events.PY_RETURN, callback)
                        monitor.free_tool_id(tool)
                        assert tuple(monitor.get_tool(index) for index in range(6)) == before
                assert mode == "restore"
                financial = service._financial
                assert financial is not None
                source = paper_financial_source._CHECK_SOURCE(financial)
                restored = source.bound[0].restored_history
                assert restored is not None
                assert restored.financial is not None
                assert encode_financial(restored.financial).decode("ascii") == expected["financial"]
                state = runtime.require_started_repository().read(RiskBook.PAPER)
                assert state is not None
                assert all(row.status is StateStatus.RESTORED for row in state.states)
                protection_deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                while True:
                    covers = runtime.require_native_protection()._owner.desk.covers()
                    if len(covers) == 1 and covers[0].status is ProtectionStatus.VERIFIED:
                        break
                    assert clock.monotonic_ns() < protection_deadline
                    await asyncio.sleep(filled._POLL_SECONDS)
                history = await paper.native_flat_history(deadline_ns=protection_deadline)
                assert history.financial is not None
                assert list(history.financial.fill_ids) == expected["fill_ids"]
                (saved,) = history.latest
                assert saved is not None
                (engine,) = saved.transition.state.engines
                assert str(engine.quantity) == expected["position_quantity"]
                assert engine.book_update_id is not None
                committed_update_id = expected["committed_book_update_id"]
                assert type(committed_update_id) is int
                assert engine.book_update_id >= committed_update_id
                stops = [
                    row.request.client_id
                    for row in engine.algos
                    if row.request.algo_type is AlgoType.STOP_MARKET
                    and row.status is AlgoStatus.NEW
                ]
                assert stops == expected["protection_clients"]
                machine = runtime.require_started_repository().machine_snapshot()
                machine_observed_ns = clock.monotonic_ns()
                machine_rows = {
                    "orders": _machine_rows(machine.orders),
                    "dispatches": _machine_rows(machine.dispatches),
                    "dispatch_states": _machine_rows(machine.dispatch_states),
                }
                assert {name: machine_rows[name] for name in ("dispatches", "dispatch_states")} == {
                    name: expected[name] for name in ("dispatches", "dispatch_states")
                }, {
                    "machine": _machine_row_diagnostic(machine_rows, expected),
                    "submissions": _submission_diagnostic(observed_submissions),
                }
                _assert_recovered_orders(
                    machine_rows["orders"],
                    expected["orders"],
                    lifetime_started_ns=lifetime_started_ns,
                    observed_ns=machine_observed_ns,
                    horizon_ns=horizon_ns,
                )
                assert submissions == [], _submission_diagnostic(observed_submissions)
                assert protective == [], _submission_diagnostic(observed_submissions)
                assert observed_submissions["public_order"] == [], _submission_diagnostic(
                    observed_submissions
                )
                assert observed_submissions["public_algo"] == [], _submission_diagnostic(
                    observed_submissions
                )
                assert _database_identities(settings) == expected["identities"]
                core_cut = await core.run(
                    lambda writer: _audit_cut(
                        writer, clock, horizon_ns=horizon_ns, previous=expected.get("core")
                    )
                )
                paper_cut = await paper.owner.run(
                    lambda writer: _audit_cut(
                        writer, clock, horizon_ns=horizon_ns, previous=expected.get("paper")
                    )
                )
                result = {
                    "identity": expected["identity"],
                    "identities": _database_identities(settings),
                    "core": core_cut,
                    "paper": paper_cut,
                    "submissions": len(submissions),
                    "protective_submissions": len(protective),
                    "fill_ids": list(history.financial.fill_ids),
                    "position_quantity": str(engine.quantity),
                    "protection_clients": stops,
                    "protection_status": covers[0].status.value,
                    "lifetime_started_mono_ns": lifetime_started_ns,
                    "machine_observed_mono_ns": machine_observed_ns,
                    **machine_rows,
                }
    result["submissions"] = len(submissions)
    result["protective_submissions"] = len(protective)
    assert submissions == [], _submission_diagnostic(observed_submissions)
    assert protective == [], _submission_diagnostic(observed_submissions)
    assert observed_submissions["public_order"] == [], _submission_diagnostic(observed_submissions)
    assert observed_submissions["public_algo"] == [], _submission_diagnostic(observed_submissions)
    return result


def _backend_main(directory: Path, mode: str, channel: socket.socket, horizon_ns: int) -> None:
    _stage("backend-enter")
    expected = _receive(channel, horizon_ns)
    with loopback_rig() as rig, peer.LoopbackStreams() as streams:
        assert isinstance(rig.clock, SystemClock)
        peer.serve_rest(rig)
        if mode == "seed":
            # Explicit fixture creation before boot, never CLI commissioning evidence.
            with actual_core(directory, rig.clock) as (settings, store, core):
                asyncio.run(
                    _paper_lifetime(
                        settings, store, core, rig, streams, mode, expected, channel, horizon_ns
                    )
                )
        else:
            assert mode == "restore"
            key = next(
                key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.journal.db_timeout_ms"
            )
            rows = (
                row(key, str(FUNCTIONAL_JOURNAL_WAIT_MS)),
                row(EXEC_REPORT_WAIT_MS, str(FUNCTIONAL_JOURNAL_WAIT_MS)),
            )
            # This bootstrap was created above by the synthetic fixture; no product file is read.
            settings = load_settings(directory / "bootstrap.toml", rows)
            store = ExecutionStoreRuntime(rig.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
            deadline = rig.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            primary: BaseException | None = None

            def check() -> None:
                _remaining(horizon_ns)

            try:
                store.open_existing_core(
                    core_database_settings(
                        settings.bootstrap.data_path(), busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                    ),
                    wait_for_dead_holder=True,
                    check=check,
                    deadline_ns=deadline,
                )
                core = store.core_writer
                result = asyncio.run(
                    _paper_lifetime(
                        settings, store, core, rig, streams, mode, expected, channel, horizon_ns
                    )
                )
            except BaseException as error:
                primary = error
                raise
            finally:
                try:
                    store.close()
                except BaseException as cleanup:
                    if primary is not None:
                        raise BaseExceptionGroup(
                            "restore backend and Store retirement failed", [primary, cleanup]
                        ) from None
                    raise
            _send(channel, result, horizon_ns)


class _Backend:
    def __init__(self) -> None:
        self.owner = DescendantOwner()
        self.job: asyncio.Task[subprocess.CompletedProcess[str]] | None = None
        self.retirement: asyncio.Task[None] | None = None
        self.server: asyncio.AbstractServer | None = None
        self.streams: list[asyncio.StreamWriter] = []
        self.reader: asyncio.StreamReader | None = None
        self.writer: asyncio.StreamWriter | None = None
        self.pidfd = -1
        self.killed = False
        self.preframe_eof = False
        self.joined = False
        self.horizon_ns = 0

    async def start(
        self, directory: Path, path: Path, mode: str, expected: dict[str, object]
    ) -> dict[str, object]:
        self.horizon_ns = _TEST_CLOCK.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
        connected: asyncio.Future[None] = asyncio.get_running_loop().create_future()

        def accepted(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            self.streams.append(writer)
            if not connected.done():
                self.reader, self.writer = reader, writer
                connected.set_result(None)

        self.server = await asyncio.start_unix_server(accepted, str(path))
        self.job = asyncio.create_task(
            asyncio.to_thread(
                run_owned,
                [
                    sys.executable,
                    "-I",
                    "-c",
                    _CHILD,
                    str(_ROOT),
                    str(directory),
                    str(path),
                    mode,
                    str(self.horizon_ns),
                ],
                timeout_s=_remaining(self.horizon_ns),
                owner=self.owner,
            )
        )
        async with asyncio.timeout(_remaining(self.horizon_ns)):
            await connected
            assert self.reader is not None
            assert self.writer is not None
            native = self.writer.get_extra_info("socket")
            assert native is not None
            pid, uid, _gid = struct.unpack(
                "3i",
                native.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")),
            )
            assert uid == os.geteuid()
            assert pid in await asyncio.to_thread(_owned_pids, self.owner)
            self.pidfd = os.pidfd_open(pid)
            assert not select.select([self.pidfd], [], [], 0)[0]
            payload = json.dumps(expected, ensure_ascii=True, separators=(",", ":")).encode("ascii")
            assert len(payload) <= _FRAME_BYTES
            self.writer.write(len(payload).to_bytes(4, "big") + payload)
            await self.writer.drain()
            try:
                header = await self.reader.readexactly(4)
            except asyncio.IncompleteReadError:
                self.preframe_eof = True
                raise
            size = int.from_bytes(header, "big")
            assert 0 < size <= _FRAME_BYTES
            result = json.loads(await self.reader.readexactly(size))
            assert isinstance(result, dict)
            return result

    async def finish(self, *, kill: bool) -> None:
        assert self.pidfd >= 0
        assert self.job is not None
        assert self.reader is not None
        if kill:
            assert not select.select([self.pidfd], [], [], 0)[0]
            signal.pidfd_send_signal(self.pidfd, signal.SIGKILL)
            self.killed = True
        async with asyncio.timeout(_remaining(self.horizon_ns)):
            assert await self.reader.read() == b""
        result = await asyncio.shield(self.job)
        code = result.returncode
        assert code == (-signal.SIGKILL if kill else 0), result.stderr
        assert select.select([self.pidfd], [], [], 0)[0] == [self.pidfd]
        self.joined = True

    async def retire(self) -> None:
        if self.retirement is None:
            self.retirement = asyncio.create_task(self._retire())
        cancellations: list[asyncio.CancelledError] = []
        await _join_actual_core_worker(self.retirement, cancellations)
        if cancellations:
            raise cancellations[0]

    async def _retire(self) -> None:  # noqa: C901, PLR0912 -- Preserve every independent original child/owner/channel outcome.
        failures: list[BaseException] = []
        if self.server is not None:
            self.server.close()
        if self.job is not None:
            if not self.job.done() and not self.preframe_eof:
                try:
                    await asyncio.to_thread(self.owner.stop)
                except BaseException as error:  # noqa: BLE001 -- Still join the original retained worker.
                    failures.append(error)
            try:
                cancellations: list[asyncio.CancelledError] = []
                result = await _join_actual_core_worker(self.job, cancellations)
                failures.extend(cancellations)
                code = result.returncode
                assert code == (-signal.SIGKILL if self.killed else 0), result.stderr
                if self.pidfd >= 0:
                    assert select.select([self.pidfd], [], [], 0)[0] == [self.pidfd]
                self.joined = True
            except BaseException as error:  # noqa: BLE001 -- Preserve child output and actual cleanup failures.
                if isinstance(error, TimeoutExpired) and error.stderr is not None:
                    retained = (
                        error.stderr[:_FRAME_BYTES]
                        .decode("utf-8", errors="backslashreplace")
                        .encode("ascii", "backslashreplace")
                        .decode("ascii")
                    )
                    error.add_note("retained owned PAPER backend stderr:\n" + retained)
                failures.append(error)
        try:
            await asyncio.to_thread(self.owner.close)
        except BaseException as error:  # noqa: BLE001 -- No claim that original descendants retired on refusal.
            failures.append(error)
        if self.owner.closed and (self.job is None or self.job.done()):
            for writer in self.streams:
                try:
                    writer.close()
                    async with asyncio.timeout(_WAIT_S):
                        await writer.wait_closed()
                except BaseException as error:  # noqa: BLE001 -- Attempt every owned channel, preserving its error.
                    failures.append(error)
            if self.server is not None:
                try:
                    async with asyncio.timeout(_WAIT_S):
                        await self.server.wait_closed()
                except BaseException as error:  # noqa: BLE001 -- A listener failure remains visible after child and stream cleanup.
                    failures.append(error)
            if self.pidfd >= 0:
                descriptor, self.pidfd = self.pidfd, -1
                try:
                    os.close(descriptor)
                except OSError as error:
                    failures.append(error)
        else:
            _RETAINED_BACKENDS.append(self)
        if failures:
            raise BaseExceptionGroup("owned PAPER backend retirement failed", failures)


def _owned_pids(owner: DescendantOwner) -> set[int]:
    handles = owner.handles()
    try:
        return {
            int(line.split()[1])
            for descriptor in handles
            for line in Path(f"/proc/self/fdinfo/{descriptor}")
            .read_text(encoding="ascii")
            .splitlines()
            if line.startswith("Pid:\t")
        }
    finally:
        for descriptor in handles:
            os.close(descriptor)


def test_filled_protected_paper_survives_actual_backend_kill_without_resend(tmp_path: Path) -> None:
    compile(_CHILD, "<p19-original-paper-backend>", "exec")

    async def scenario() -> None:
        backends: list[_Backend] = []
        primary: BaseException | None = None
        failures: list[BaseException] = []
        try:
            first = _Backend()
            backends.append(first)
            seed = await first.start(tmp_path / "program", tmp_path / "seed.sock", "seed", {})
            assert seed["submissions"] == 1
            await first.finish(kill=True)
            await first.retire()
            assert first.joined
            assert first.owner.closed
            second = _Backend()
            backends.append(second)
            restored = await second.start(
                tmp_path / "program", tmp_path / "restore.sock", "restore", seed
            )
            assert restored["identity"] == seed["identity"]
            assert restored["identities"] == seed["identities"]
            assert restored["submissions"] == 0
            assert restored["protective_submissions"] == 0
            assert restored["fill_ids"] == seed["fill_ids"]
            assert restored["position_quantity"] == seed["position_quantity"]
            assert restored["protection_clients"] == seed["protection_clients"]
            assert restored["protection_status"] == "VERIFIED"
            for name in ("dispatches", "dispatch_states"):
                assert restored[name] == seed[name]
            started_ns = restored["lifetime_started_mono_ns"]
            observed_ns = restored["machine_observed_mono_ns"]
            assert type(started_ns) is int
            assert type(observed_ns) is int
            _assert_recovered_orders(
                restored["orders"],
                seed["orders"],
                lifetime_started_ns=started_ns,
                observed_ns=observed_ns,
                horizon_ns=second.horizon_ns,
            )
            await second.finish(kill=False)
            await second.retire()
            assert second.joined
            assert second.owner.closed
        except BaseException as error:  # noqa: BLE001 -- Preserve the test and every actual retirement error.
            primary = error
        finally:
            for backend in reversed(backends):
                try:
                    await backend.retire()
                except BaseException as error:  # noqa: BLE001 -- A failure cannot skip the other owned backend.
                    failures.append(error)
        if primary is not None:
            if failures:
                raise BaseExceptionGroup(
                    "PAPER restart and retirement failures", [primary, *failures]
                )
            raise primary
        if failures:
            raise BaseExceptionGroup("PAPER restart retirement failures", failures)

    asyncio.run(scenario())
