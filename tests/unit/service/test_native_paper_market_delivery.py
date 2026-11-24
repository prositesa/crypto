"""Actual delayed PRIMARY fills, retained SYSTEM delivery and terminal FULL rollback."""

from __future__ import annotations

import asyncio
import json
import sys
import threading
import traceback
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass, field, replace
from decimal import Decimal
from hashlib import sha256
from inspect import unwrap
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import pytest
from pydantic import TypeAdapter

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import test_native_paper_market_refresh as market_cases
from tests.unit.service import test_native_paper_order_records as actor_cases
from tests.unit.service import test_native_paper_system_journal as system_cases
from trader.config.keys import (
    EXEC_GATE_READ_TIMEOUT_MS,
    EXEC_GATE_WRITE_TIMEOUT_MS,
    EXEC_REPORT_WAIT_MS,
)
from trader.execution import dispatch as dispatch_module
from trader.execution import engine as execution_engine
from trader.execution.settings_writes import SettingsWriter
from trader.risk import inputs as risk_inputs_module
from trader.risk import native_paper as native_paper_module
from trader.risk import paper_config as paper_config_module
from trader.risk.inputs import RiskCollector
from trader.risk.memory_store import (
    EvaluationRequest,
    RecheckRequest,
    bound_decision_context,
)
from trader.risk.native_paper import _entry_economic_predecessor_holds
from trader.risk.paper_config import NativePaperConfigurationOwner
from trader.store.connection import WriterConnection
from trader.store.repos import paper as paper_journal_module
from trader.store.repos import paper_financial as financial_journal
from trader.store.repos import paper_protection as protection_journal
from trader.store.repos import paper_risk as journal_module
from trader.store.repos.paper import PaperRepository, _native_event_cursor_pending
from trader.store.repos.paper_protection import PROTECTION_CONSUMPTION_KIND
from trader.sys.service import (
    paper_financial_source,
    paper_order_records,
    paper_plans,
    paper_protection_source,
)
from trader.sys.service.paper_order_records import NativePaperOrderRecords
from trader_domain import paper_financial as money_model
from trader_domain import risk_replay as replay_model
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_machine import EffectKind, OrderEvidence, OrderState
from trader_domain.risk_ceilings import PaperNativeGuardFacts
from trader_domain.risk_inputs import NativePaperSourceV2
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import ReservationPhase
from trader_domain.user_events import OrderEvent

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
    from types import CodeType, FrameType, FunctionType

    from tests.unit.binance_read.fake_exchange import Recorded, Reply
    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from tests.unit.service.test_native_paper_read_data import _Active
    from tests.unit.service.test_native_paper_system_journal import _ActualSettingChain
    from trader.risk.inputs import _Read
    from trader.risk.memory_store import ContextBinding
    from trader.store.connection import Row
    from trader_domain.clock import Clock
    from trader_domain.paper_financial import PaperFinancialCut
    from trader_domain.risk_inputs import AccountState, PaperAccountState
    from trader_domain.risk_verdict import ApprovedOrderIntent
    from trader_domain.venues import InstrumentKey

initial_inputs = market_cases.initial_inputs
__all__ = ["initial_inputs"]


@dataclass(slots=True)
class _CrossingPeer:
    original: dict[str, tuple[tuple[str, str], ...]] | None = None
    crossed: dict[str, tuple[tuple[str, str], ...]] | None = None
    first_depth: dict[str, int] | None = None
    observed: dict[str, object] | None = None

    def bind(self, book: actor_cases._DeclaredNativeBook) -> None:
        assert self.original is None
        self.original = {
            side: tuple(
                (price, quantity)
                for price, quantity in cast("list[list[str]]", book.snapshot[side])
            )
            for side in ("bids", "asks")
        }

    def arm(self, limit: Decimal, tick: Decimal) -> tuple[Decimal, Decimal]:
        assert self.original is not None
        assert self.crossed is None
        shift = limit - tick - Decimal(self.original["asks"][0][0])
        self.crossed = {
            side: tuple((format(Decimal(price) + shift, "f"), quantity) for price, quantity in rows)
            for side, rows in self.original.items()
        }
        return Decimal(self.crossed["bids"][0][0]), Decimal(self.crossed["asks"][0][0])

    def frame(self, name: str, wire: str | None) -> str | None:
        crossed = self.crossed
        if (
            crossed is None
            or wire is None
            or name not in {"!bookTicker", "btcusdt@bookTicker", "btcusdt@depth@100ms"}
        ):
            return wire
        document = json.loads(wire)
        data = document["data"]
        if name.endswith("@depth@100ms"):
            assert self.original is not None
            for field, side in (("b", "bids"), ("a", "asks")):
                current = dict(crossed[side])
                removed = [
                    (price, "0") for price, _quantity in self.original[side] if price not in current
                ]
                data[field] = [*removed, *crossed[side]]
            if self.first_depth is None:
                self.first_depth = {field: data[field] for field in ("U", "u", "pu", "E", "T")}
        else:
            data.update(
                b=crossed["bids"][0][0],
                B=crossed["bids"][0][1],
                a=crossed["asks"][0][0],
                A=crossed["asks"][0][1],
            )
        # Existing peer U/u/pu and callback E/T are passed through unchanged.
        return json.dumps(document)

    def snapshot(self, request: Recorded, reply: Reply) -> Reply:
        crossed = self.crossed
        if (
            crossed is None
            or request.path != "/fapi/v1/depth"
            or request.query["symbol"] != "BTCUSDT"
        ):
            return reply
        document = json.loads(reply.body)
        document.update(crossed)
        return replace(reply, body=json.dumps(document).encode("ascii"))


@pytest.fixture
def crossing_peer(
    monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> Iterator[_CrossingPeer]:
    peer = _CrossingPeer()
    frames, depth = actor_cases._declared_native_frame, actor_cases._declared_native_depth_route

    def frame_factory(
        active: _Active,
        books: dict[tuple[str, int], actor_cases._DeclaredNativeBook],
        original: Callable[[str, int, int], str | None],
    ) -> Callable[[str, int, int], str | None]:
        peer.bind(books["BTCUSDT", 1])
        actual = frames(active, books, original)
        return lambda name, now, counter: peer.frame(name, actual(name, now, counter))

    def depth_factory(
        initial: InitialInputs,
        books: dict[tuple[str, int], actor_cases._DeclaredNativeBook],
        tags: dict[str, int],
    ) -> Callable[[Recorded], Reply]:
        actual = depth(initial, books, tags)
        return lambda request: peer.snapshot(request, actual(request))

    monkeypatch.setattr(actor_cases, "_declared_native_frame", frame_factory)
    monkeypatch.setattr(actor_cases, "_declared_native_depth_route", depth_factory)
    yield peer
    if peer.observed is not None:
        with capfd.disabled():
            print("PEER-CROSS-DIAG " + json.dumps(peer.observed, sort_keys=True))  # noqa: T201 -- Temporary real external sequence evidence, removed with the forwarding observer.


async def _cross_for_next_market(actual: _ActualSettingChain, peer: _CrossingPeer) -> None:
    primary = actual.original.plans._owned().venue._saved
    assert primary is not None
    assert primary.transition.operation == "SUBMIT_ORDER"
    assert not primary.transition.fills
    (engine,) = primary.transition.state.engines
    (order,) = engine.orders
    assert order.status.value == "NEW"
    limit = order.request.price
    assert limit is not None
    hub, symbol = actual.original.reads.hub, actual.original.intent.instrument_key.symbol
    before = hub.view.book(symbol, 1)
    assert before is not None
    assert before.asks[0][0] > limit
    bid, ask = peer.arm(limit, engine.profile.price_tick)
    assert bid < ask < limit
    clock = actual.original.active.case.paper.owner.clock
    deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
    while True:
        current = hub.view.book(symbol, 1)
        if (
            current is not None
            and current.last_update_id > before.last_update_id
            and current.bids[0][0] == bid
            and current.asks[0][0] == ask
        ):
            break
        assert clock.monotonic_ns() < deadline, "the real peer crossing was not published"
        await asyncio.sleep(0.01)
    assert peer.first_depth is not None
    assert peer.first_depth["pu"] < peer.first_depth["U"] <= peer.first_depth["u"]
    assert current.last_update_id >= peer.first_depth["u"]
    peer.observed = {
        "bid": str(bid),
        "ask": str(ask),
        "limit": str(limit),
        "previous_update_id": before.last_update_id,
        "current_update_id": current.last_update_id,
        "first_depth": peer.first_depth,
    }


def _linux_load() -> dict[str, str]:
    observed: dict[str, str] = {}
    for name in (
        "/proc/loadavg",
        "/sys/fs/cgroup/cpu.max",
        "/sys/fs/cgroup/cpu.stat",
        "/sys/fs/cgroup/memory.current",
    ):
        try:
            observed[name] = Path(name).read_text(encoding="ascii").strip()
        except OSError as exc:
            observed[name] = type(exc).__name__ + ":" + str(exc)
    return observed


@dataclass(slots=True)
class _PaperReadProfile:
    clock: Clock
    codes: dict[CodeType, str]
    phase: str = "scenario"
    active: dict[tuple[int, object, CodeType], list[tuple[int, str]]] = field(default_factory=dict)
    totals: dict[tuple[str, str], list[int]] = field(default_factory=dict)
    reads: list[dict[str, object]] = field(default_factory=list)
    consumes: list[dict[str, Any]] = field(default_factory=list)
    consume_stack: dict[tuple[int, object], list[int]] = field(default_factory=dict)
    syncs: list[dict[str, Any]] = field(default_factory=list)
    sync_stack: dict[tuple[int, object], list[int]] = field(default_factory=dict)
    decodes: list[dict[str, object]] = field(default_factory=list)
    loaded: list[dict[str, object]] = field(default_factory=list)
    fulls: list[dict[str, object]] = field(default_factory=list)
    loaded_keys: set[tuple[object, ...]] = field(default_factory=set)
    previous_phase: dict[tuple[int, object, CodeType], list[str]] = field(default_factory=dict)
    market_seen: bool = False
    metadata_overflow: bool = False

    @staticmethod
    def key(code: CodeType) -> tuple[int, object, CodeType]:
        try:
            task = asyncio.current_task()
        except RuntimeError:
            task = None
        return threading.get_ident(), task, code

    @staticmethod
    def capture_metadata(local: dict[str, Any]) -> dict[str, object]:
        result: dict[str, object] = {}
        captured = local.get("captured")
        text = getattr(captured, "origin_json", None)
        if isinstance(text, str):
            document = json.loads(text)
            for name in (
                "format",
                "economic_publication_id",
                "transition_event_id",
                "event_ordinal",
                "saved_sequence",
            ):
                if name in document:
                    result[name] = document[name]
        record = getattr(captured, "record", None)
        if record is not None:
            result["dispatch"] = str(record.key)
        evidence = getattr(captured, "evidence", None)
        event = getattr(evidence, "event", None)
        if event is not None:
            result["execution_type"] = getattr(event, "execution_type", None)
            result["received_mono_ns"] = event.stamp.received_mono_ns
        return result

    @classmethod
    def frame_metadata(cls, frame: FrameType | None) -> dict[str, object]:
        result: dict[str, object] = {}
        for _ in range(14):
            if frame is None:
                break
            local = frame.f_locals
            result.update(cls.capture_metadata(local))
            if isinstance(local.get("publication_id"), str):
                result["publication_id"] = local["publication_id"]
            proposed = local.get("proposed")
            if proposed is not None and hasattr(proposed, "operation"):
                result["operation"] = proposed.operation
                result["operation_id"] = proposed.operation_id
            saved = local.get("saved")
            if saved is not None and hasattr(saved, "event_id"):
                result["saved_event_id"] = saved.event_id
                result["saved_sequence"] = saved.sequence
            frame = frame.f_back
        return result

    def consume_id(self, key: tuple[int, object, CodeType]) -> int | None:
        stack = self.consume_stack.get((key[0], key[1]))
        return None if not stack else stack[-1]

    def entered(self, code: CodeType, _offset: int) -> None:
        now, key, name = self.clock.monotonic_ns(), self.key(code), self.codes[code]
        if name in {"Source.market_refresh", "Source.market_worker"}:
            self.previous_phase.setdefault(key, []).append(self.phase)
            self.phase = name
            self.market_seen = True
        self.active.setdefault(key, []).append((now, self.phase))
        frame = sys._getframe(1)
        local = frame.f_locals
        if name in {"Store.read_origin", "Store.read_checkpoint"}:
            deadline = local["deadline_ns"]
            physical_now = local["self"].owner.clock.monotonic_ns()
            self.reads.append(
                {
                    "phase": self.phase,
                    "operation": name,
                    "deadline_ns": deadline,
                    "current_ns": physical_now,
                    "remaining_ns": deadline - physical_now,
                }
            )
        if name == "Store.sync":
            self.enter_sync(key, now, frame)
        if name == "Store.consume":
            ordinal = len(self.consumes) + 1
            self.consumes.append(
                {
                    "id": ordinal,
                    "start_ns": now,
                    "phase": self.phase,
                    "after_before": local["self"]._after,
                    "sync_id": self.sync_id(key),
                    "job": self.frame_metadata(frame.f_back),
                }
            )
            self.consume_stack.setdefault((key[0], key[1]), []).append(ordinal)
        if name == "Model.decode_context" and self.market_seen and len(self.decodes) < 256:
            self.decodes.append(
                {
                    "at_ns": now,
                    "phase": self.phase,
                    "consume_id": self.consume_id(key),
                    "context_sha256": local["expected_context_hash"],
                    "record_sha256": sha256(local["expected_record_bytes"]).hexdigest(),
                    "context_bytes": len(local["data"]),
                    "job": self.frame_metadata(frame.f_back),
                }
            )

    def returned(self, code: CodeType, _offset: int, value: object) -> None:
        if code not in self.codes:
            return
        key, now, name = self.key(code), self.clock.monotonic_ns(), self.codes[code]
        stack = self.active.get(key)
        if not stack:
            return
        started, phase = stack.pop()
        elapsed = now - started
        row = self.totals.setdefault((phase, name), [0, 0, 0])
        row[0] += 1
        row[1] += elapsed
        row[2] = max(row[2], elapsed)
        frame = sys._getframe(1)
        if name == "Store.consume":
            ordinal = self.consume_stack[(key[0], key[1])].pop()
            self.consumes[ordinal - 1].update(
                end_ns=now, elapsed_ns=elapsed, after_after=frame.f_locals["self"]._after
            )
        if name == "Store.sync":
            self.leave_sync(key, now, frame, value)
        if name == "Store.trusted" and not isinstance(value, BaseException):
            self.record_trusted(key, frame, value)
        if self.market_seen and not isinstance(value, BaseException):
            self.record_return(name, key, now, frame, value)
        previous = self.previous_phase.get(key)
        if previous:
            self.phase = previous.pop()

    def sync_id(self, key: tuple[int, object, CodeType]) -> int | None:
        stack = self.sync_stack.get((key[0], key[1]))
        return None if not stack else stack[-1]

    def enter_sync(self, key: tuple[int, object, CodeType], now: int, frame: FrameType) -> None:
        local = frame.f_locals
        prior = local["self"]._trust
        ordinal = len(self.syncs) + 1
        self.syncs.append(
            {
                "id": ordinal,
                "start_ns": now,
                "phase": self.phase,
                "after_before": local["self"]._after,
                "prior_fingerprint": None if prior is None else prior.fingerprint,
                "prior_same_writer": prior is not None and prior.writer() is local["writer"],
                "job": self.frame_metadata(frame.f_back),
            }
        )
        self.sync_stack.setdefault((key[0], key[1]), []).append(ordinal)

    def leave_sync(
        self, key: tuple[int, object, CodeType], now: int, frame: FrameType, value: object
    ) -> None:
        ordinal = self.sync_stack[(key[0], key[1])].pop()
        local = frame.f_locals
        self.syncs[ordinal - 1].update(
            end_ns=now,
            elapsed_ns=now - self.syncs[ordinal - 1]["start_ns"],
            after_after=local["self"]._after,
            incremental=local.get("incremental"),
            fingerprint=local.get("fingerprint"),
            failed=isinstance(value, BaseException),
            error=None
            if not isinstance(value, BaseException)
            else type(value).__name__ + ":" + str(value),
        )

    def record_trusted(
        self, key: tuple[int, object, CodeType], frame: FrameType, value: object
    ) -> None:
        ordinal = self.sync_id(key)
        if ordinal is not None:
            local = frame.f_locals
            self.syncs[ordinal - 1].update(fingerprint=local["fingerprint"], incremental=value)

    def record_return(
        self,
        name: str,
        key: tuple[int, object, CodeType],
        now: int,
        frame: FrameType,
        value: object,
    ) -> None:
        if name == "Risk.event":
            event = cast("Any", value)
            unique = (self.consume_id(key), event.event_id, event.sequence, event.kind)
            if unique not in self.loaded_keys:
                self.loaded_keys.add(unique)
                if len(self.loaded) < 256:
                    self.loaded.append(
                        {
                            "at_ns": now,
                            "phase": self.phase,
                            "consume_id": unique[0],
                            "event_id": event.event_id,
                            "sequence": event.sequence,
                            "kind": event.kind,
                        }
                    )
                else:
                    self.metadata_overflow = True
        if name == "Writer.transaction" and len(self.fulls) < 128:
            writer = frame.f_locals["self"]
            self.fulls.append(
                {
                    "at_ns": now,
                    "phase": self.phase,
                    "synchronous": writer.settings.synchronous.value,
                    "transaction_active": writer.transaction_active,
                    "job": self.frame_metadata(frame.f_back),
                }
            )

    def summary(self) -> list[dict[str, object]]:
        return [
            {
                "phase": phase,
                "operation": name,
                "calls": row[0],
                "inclusive_ns": row[1],
                "max_ns": row[2],
            }
            for (phase, name), row in sorted(self.totals.items())
        ]


@contextmanager
def _paper_read_profile(
    actual: _ActualSettingChain, patch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> Iterator[None]:
    clock = actual.original.active.case.paper.owner.clock
    functions = {
        "Source.market_refresh": paper_financial_source.NativePaperFinancialSource.refresh_market,
        "Source.market_worker": paper_financial_source.NativePaperFinancialSource._run_market,
        "Writer.transaction": unwrap(WriterConnection.transaction),
        "Risk.event": journal_module.PaperRiskRepository._event,
        "Store.flat_history": PaperRepository.native_flat_history,
        "Store.flat_check": PaperRepository._check_native_flat_history,
        "Store.sync": PaperRepository._sync,
        "Store.trusted": PaperRepository._trusted,
        "Store.consume": PaperRepository._consume,
        "Store.read_origin": PaperRepository._read_native_protection_origin,
        "Store.read_checkpoint": PaperRepository._read_native_protection_checkpoint,
        "Store.capture_origin": protection_journal.capture_protection_origin,
        "Store.origin_at": protection_journal._protection_origin_at,
        "Store.latest_checkpoint": protection_journal.latest_checkpoint,
        "Store.verify_financial": financial_journal.PaperFinancialRepository.verify,
        "Store.audited_records": journal_module.PaperRiskRepository._check_audited_records,
        "Model.encode_financial": money_model._encode_financial_full,
        "Model.derive_financial": money_model.derive_financial,
        "Model.decode_context": replay_model._decode_replayed_context,
    }
    profile = _PaperReadProfile(
        clock,
        {cast("FunctionType", operation).__code__: name for name, operation in functions.items()},
    )
    tool = next(index for index in range(6) if sys.monitoring.get_tool(index) is None)
    operations: dict[str, Callable[..., Awaitable[Any]]] = {
        "read_origin": paper_protection_source.read_origin,
        "begin_stage": paper_protection_source.begin_stage,
    }

    def wrapped(name: str) -> Callable[..., Any]:
        async def operation(*args: Any, **kwargs: Any) -> Any:
            previous, profile.phase = profile.phase, name
            started, deadline = clock.monotonic_ns(), kwargs["deadline_ns"]
            fields: dict[str, object] = {
                "phase": name,
                "start_ns": started,
                "deadline_ns": deadline,
                "remaining_start_ns": deadline - started,
                "load_start": _linux_load(),
            }
            try:
                result = await operations[name](*args, **kwargs)
            except BaseException as exc:
                fields["error"] = type(exc).__name__ + ":" + str(exc)
                raise
            else:
                if name == "read_origin":
                    fields["first_fill_mono_ns"] = result.first_fill_mono_ns
                return result
            finally:
                ended = clock.monotonic_ns()
                fields.update(
                    elapsed_ns=ended - started,
                    end_ns=ended,
                    remaining_end_ns=deadline - ended,
                    load_end=_linux_load(),
                )
                if "verify_deadline_ms" in kwargs:
                    fields["verify_deadline_ms"] = kwargs["verify_deadline_ms"]
                with capfd.disabled():
                    print("PAPER-BUDGET-DIAG " + json.dumps(fields, sort_keys=True))  # noqa: T201 -- Temporary actual owned-clock and Linux resource measurement.
                profile.phase = previous

        return operation

    sys.monitoring.use_tool_id(tool, "paper-existing-read-budget-cost")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, profile.entered)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, profile.returned)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_UNWIND, profile.returned)
        mask = sys.monitoring.events.PY_START | sys.monitoring.events.PY_RETURN
        sys.monitoring.set_events(tool, sys.monitoring.events.PY_UNWIND)
        for code in profile.codes:
            sys.monitoring.set_local_events(tool, code, mask)
        for name in operations:
            patch.setattr(paper_protection_source, name, wrapped(name))
        yield
    finally:
        sys.monitoring.set_events(tool, 0)
        for code in profile.codes:
            sys.monitoring.set_local_events(tool, code, 0)
        for event in (
            sys.monitoring.events.PY_START,
            sys.monitoring.events.PY_RETURN,
            sys.monitoring.events.PY_UNWIND,
        ):
            sys.monitoring.register_callback(tool, event, None)
        sys.monitoring.free_tool_id(tool)
        with capfd.disabled():
            print(  # noqa: T201 -- Temporary exact cost/counts; no operation replacement.
                "PAPER-READ-COST-DIAG "
                + json.dumps(
                    {
                        "inclusive_costs": profile.summary(),
                        "physical_reads": profile.reads,
                        "consume_jobs": profile.consumes,
                        "sync_jobs": profile.syncs,
                        "market_context_decodes": profile.decodes,
                        "loaded_events": profile.loaded,
                        "physical_full_exits": profile.fulls,
                        "metadata_overflow": profile.metadata_overflow,
                        "open_at_cleanup": sum(len(stack) for stack in profile.active.values()),
                        "load": _linux_load(),
                    },
                    sort_keys=True,
                )
            )


@pytest.fixture
def _native_risk_cause_report(
    monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> Iterator[dict[str, list[dict[str, Any]]]]:
    observations: dict[str, list[dict[str, Any]]] = {"current": [], "unavailable": [], "reads": []}
    original_current = risk_inputs_module._current
    original_unavailable = risk_inputs_module._unavailable

    def current(facts: Any, ceiling: Any, now_utc_ns: int, max_age_ns: int) -> str:
        source = getattr(facts, "source", None)
        row = {
            "as_of_ns": facts.as_of_ns,
            "now_utc_ns": now_utc_ns,
            "age_ns": now_utc_ns - facts.as_of_ns,
            "max_age_ns": max_age_ns,
            "facts_ceiling_sha256": facts.ceiling_set_sha256,
            "ceiling_sha256": ceiling.sha256,
            "source_version": getattr(source, "version", None),
            "economic_event_id": getattr(source, "economic_event_id", None),
            "economic_audit_sequence": getattr(source, "economic_audit_sequence", None),
            "risk_publication_id": getattr(source, "risk_publication_id", None),
            "risk_revision": getattr(source, "risk_revision", None),
        }
        observations["current"].append(row)
        try:
            reason = original_current(facts, ceiling, now_utc_ns, max_age_ns)
        except BaseException as exc:
            row["exception"] = _native_risk_exception(exc)
            raise
        row["returned_reason"] = reason
        return reason

    def unavailable(book: RiskBook, ceiling: Any, reason: str) -> Any:
        row: dict[str, Any] = {
            "book": book.value,
            "reason": reason,
            "ceiling_sha256": None if ceiling is None else ceiling.sha256,
        }
        observations["unavailable"].append(row)
        try:
            result = original_unavailable(book, ceiling, reason)
        except BaseException as exc:
            row["exception"] = _native_risk_exception(exc)
            raise
        row.update(
            returned_note=result.note,
            guard_missing=result.guard is None,
            origin_missing=result.origin is None,
        )
        return result

    monkeypatch.setattr(risk_inputs_module, "_current", current)
    monkeypatch.setattr(risk_inputs_module, "_unavailable", unavailable)
    yield observations
    reads = []
    for entry in observations["reads"]:
        row = dict(entry)
        actual_read = row.pop("read_result", None)
        if actual_read is not None:
            row.update(
                activations=[item.model_dump(mode="json") for item in actual_read.activations],
                venue_operating=[
                    item.model_dump(mode="json") for item in actual_read.venue_operating
                ],
                operating=None
                if actual_read.operating is None
                else actual_read.operating.model_dump(mode="json"),
                markets=[item.model_dump(mode="json") for item in actual_read.markets],
                funding=[item.model_dump(mode="json") for item in actual_read.funding],
            )
        reads.append(row)
    with capfd.disabled():
        print(  # noqa: T201 -- Buffered first native refusal and existing facts after the horizon.
            "NATIVE-RISK-FIRST-CAUSE-DIAG "
            + json.dumps(
                {
                    "current": observations["current"],
                    "unavailable": observations["unavailable"],
                    "reads": reads,
                },
                sort_keys=True,
            )
        )


def _native_risk_exception(exc: BaseException) -> dict[str, object]:
    return {
        "type": type(exc).__name__,
        "message": str(exc),
        "trace": [
            {"name": item.name, "line": item.lineno, "path": item.filename}
            for item in traceback.extract_tb(exc.__traceback__)[-8:]
        ],
    }


def _system_deadline(state: dict[str, Any], original: Callable[[Any], int]) -> Callable[[Any], int]:
    def deadline(writer: Any) -> int:
        clock = writer._clock
        started = clock.monotonic_ns()
        value = original(writer)
        state["deadlines"].append(
            {
                "before_ns": started,
                "after_ns": clock.monotonic_ns(),
                "handoff_ns": writer._handoff_ns,
                "returned_deadline_ns": value,
                "caller": sys._getframe(1).f_code.co_name,
            }
        )
        return value

    return deadline


def _system_action(state: dict[str, Any], name: str, original: Any) -> Any:
    async def operation(owner: Any, *args: Any, **kwargs: Any) -> Any:
        clock = owner._clock if name == "submit_system" else state.get("clock")
        if clock is None:
            return await original(owner, *args, **kwargs)
        state["clock"] = clock
        subject = args[0]
        key = subject.dispatch_key if name == "submit_system" else subject.key
        row = {
            "operation": name,
            "key": str(key),
            "start_ns": clock.monotonic_ns(),
            "deadline_ns": kwargs.get("deadline_ns"),
        }
        state["actions"].append(row)
        prior, state["action"] = state.get("action"), name
        try:
            return await original(owner, *args, **kwargs)
        except BaseException as exc:
            row["exception"] = _native_risk_exception(exc)
            raise
        finally:
            row["end_ns"] = clock.monotonic_ns()
            state["action"] = prior

    return operation


def _system_publish(state: dict[str, Any], original: Any) -> Any:
    def publish(paper: Any, work: Any) -> Any:
        clock = paper.owner.clock
        row: dict[str, Any] = {
            "job": len(state["jobs"]) + 1,
            "action": state.get("action"),
            "phase": work._capture.system.phase.value,
            "start_ns": clock.monotonic_ns(),
            "deadline_ns": work._deadline_ns,
            "cursor_before": paper._after,
        }
        state["jobs"].append(row)
        prior = state.get("job")
        job = {"paper": paper, "clock": clock, "row": row, "writer": None}
        state["job"] = job
        try:
            return original(paper, work)
        except BaseException as exc:
            row["exception"] = _native_risk_exception(exc)
            raise
        finally:
            row.update(end_ns=clock.monotonic_ns(), cursor_after=paper._after)
            if state.get("job") is job:
                state["job"] = prior

    return publish


def _system_sync(
    state: dict[str, Any], original: Any, sync_stack: dict[int, list[dict[str, Any]]]
) -> Any:
    def sync(paper: Any, writer: Any, scopes: Any) -> Any:
        job = state.get("job")
        if job is None or job["paper"] is not paper:
            return original(paper, writer, scopes)
        job["writer"] = writer
        clock, trust = job["clock"], paper._trust
        row = {
            "job": job["row"]["job"],
            "start_ns": clock.monotonic_ns(),
            "cursor_before": paper._after,
            "prior_fingerprint": None if trust is None else trust.fingerprint,
            "prior_same_writer": trust is not None and trust.writer() is writer,
        }
        state["syncs"].append(row)
        stack = sync_stack.setdefault(threading.get_ident(), [])
        stack.append(row)
        try:
            return original(paper, writer, scopes)
        except BaseException as exc:
            row["exception"] = _native_risk_exception(exc)
            raise
        finally:
            row.update(end_ns=clock.monotonic_ns(), cursor_after=paper._after)
            stack.pop()

    return sync


def _system_trusted(
    state: dict[str, Any],
    original: Callable[[Any, Any, Any], bool],
    sync_stack: dict[int, list[dict[str, Any]]],
) -> Callable[[Any, Any, Any], bool]:
    def trusted(paper: Any, writer: Any, fingerprint: Any) -> bool:
        result = original(paper, writer, fingerprint)
        stack = sync_stack.get(threading.get_ident())
        job = state.get("job")
        if stack and job is not None and job["paper"] is paper:
            stack[-1].update(actual_fingerprint=fingerprint, actual_incremental=result)
        return result

    return trusted


def _system_transaction(state: dict[str, Any], original: Any) -> Any:
    @contextmanager
    def transaction(writer: Any) -> Iterator[None]:
        job = state.get("job")
        if job is None or job["writer"] is not writer:
            with original(writer):
                yield
            return
        clock = job["clock"]
        row: dict[str, Any] = {"job": job["row"]["job"], "start_ns": clock.monotonic_ns()}
        state["fulls"].append(row)
        try:
            with original(writer):
                row["body_start_ns"] = clock.monotonic_ns()
                yield
                row["body_end_ns"] = clock.monotonic_ns()
        except BaseException as exc:
            row["exception"] = _native_risk_exception(exc)
            raise
        else:
            row["committed"] = True
        finally:
            row.update(end_ns=clock.monotonic_ns(), transaction_active=writer.transaction_active)

    return transaction


@pytest.fixture
def _system_cost_report(
    monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> Iterator[dict[str, Any]]:
    state: dict[str, Any] = {
        name: [] for name in ("deadlines", "actions", "jobs", "syncs", "fulls", "settings")
    }
    sync_stack: dict[int, list[dict[str, Any]]] = {}
    monkeypatch.setattr(
        SettingsWriter, "_deadline", _system_deadline(state, SettingsWriter._deadline)
    )
    monkeypatch.setattr(
        execution_engine.ExecEngine,
        "submit_system",
        _system_action(state, "submit_system", execution_engine.ExecEngine.submit_system),
    )
    for name in ("reserve_async", "claim_sent_async"):
        monkeypatch.setattr(
            NativePaperOrderRecords,
            name,
            _system_action(state, name, getattr(NativePaperOrderRecords, name)),
        )
    monkeypatch.setattr(
        PaperRepository,
        "_publish_native_system",
        _system_publish(state, PaperRepository._publish_native_system),
    )
    monkeypatch.setattr(
        PaperRepository, "_sync", _system_sync(state, PaperRepository._sync, sync_stack)
    )
    monkeypatch.setattr(
        PaperRepository, "_trusted", _system_trusted(state, PaperRepository._trusted, sync_stack)
    )
    monkeypatch.setattr(
        WriterConnection, "transaction", _system_transaction(state, WriterConnection.transaction)
    )
    yield state
    report = {
        name: state[name] for name in ("settings", "deadlines", "actions", "jobs", "syncs", "fulls")
    }
    report["system_job_open_at_teardown"] = state.get("job") is not None
    with capfd.disabled():
        print("SYSTEM-BOUNDARY-DIAG " + json.dumps(report, sort_keys=True))  # noqa: T201 -- Buffered real boundaries, no SQL/profiler or changed deadlines.


def _setting_call(
    state: dict[str, Any],
    rows: list[dict[str, Any]],
    stacks: dict[int, list[dict[str, Any]]],
    name: str,
    original: Any,
) -> Any:
    def measured(*args: Any, **kwargs: Any) -> Any:
        clock = state.get("clock")
        if clock is None:
            return original(*args, **kwargs)
        job = state.get("job")
        row: dict[str, Any] = {
            "kind": name,
            "start_ns": clock.monotonic_ns(),
            "system_job": None if job is None else job["row"]["job"],
            "phase": None if job is None else job["row"]["phase"],
            "action": state.get("action"),
            "caller": sys._getframe(2 if name == "event_decode" else 1).f_code.co_name,
        }
        if name == "origin":
            row.update(
                origin_phase=args[1].get("phase"),
                parent_publication_id=args[0].parent_publication_id,
                adapters=[],
            )
        elif name == "event_decode":
            row.update(raw_sha256=sha256(args[-1]).hexdigest(), raw_bytes=len(args[-1]))
        rows.append(row)
        stack = stacks.setdefault(threading.get_ident(), [])
        if name == "origin":
            stack.append(row)
        try:
            return original(*args, **kwargs)
        except BaseException as exc:
            row["exception"] = _native_risk_exception(exc)
            raise
        finally:
            row["end_ns"] = clock.monotonic_ns()
            if name == "origin":
                stack.pop()

    return measured


def _setting_adapter(
    state: dict[str, Any],
    stacks: dict[int, list[dict[str, Any]]],
    original: Any,
) -> Any:
    def construct(adapter: Any, kind: Any, *args: Any, **kwargs: Any) -> None:
        stack = stacks.get(threading.get_ident())
        if not stack:
            original(adapter, kind, *args, **kwargs)
            return
        clock = state["clock"]
        row: dict[str, Any] = {
            "model": getattr(kind, "__name__", None) or str(kind),
            "start_ns": clock.monotonic_ns(),
        }
        stack[-1]["adapters"].append(row)
        try:
            original(adapter, kind, *args, **kwargs)
        except BaseException as exc:
            row["exception"] = _native_risk_exception(exc)
            raise
        finally:
            row["end_ns"] = clock.monotonic_ns()

    return construct


@pytest.fixture
def _setting_cost_report(
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
    _system_cost_report: dict[str, Any],
) -> Iterator[None]:
    rows: list[dict[str, Any]] = []
    stacks: dict[int, list[dict[str, Any]]] = {}
    for attribute, name in (
        ("_native_setting_origin", "origin"),
        ("_next_machine", "next_machine"),
    ):
        monkeypatch.setattr(
            journal_module,
            attribute,
            _setting_call(
                _system_cost_report, rows, stacks, name, getattr(journal_module, attribute)
            ),
        )
    original_decode: Any = journal_module.PaperRiskEvent.from_bytes
    measured_decode = _setting_call(
        _system_cost_report, rows, stacks, "event_decode", original_decode.__func__
    )

    def decode(cls: Any, raw: bytes) -> Any:
        return measured_decode(cls, raw)

    monkeypatch.setattr(journal_module.PaperRiskEvent, "from_bytes", classmethod(decode))
    monkeypatch.setattr(
        TypeAdapter, "__init__", _setting_adapter(_system_cost_report, stacks, TypeAdapter.__init__)
    )
    yield
    with capfd.disabled():
        print("SETTING-ORIGIN-COST-DIAG " + json.dumps(rows, sort_keys=True))  # noqa: T201 -- Buffered real calls/constructors only; strict validation and results forwarded unchanged.


def _system_component_context(
    state: dict[str, Any],
    stack: list[dict[str, Any]],
    name: str,
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
) -> tuple[Any, Any, Any, Any] | None:
    job, action, clock = state.get("job"), state.get("action"), state.get("clock")
    if clock is None or (
        job is None
        and not stack
        and action not in {"submit_system", "reserve_async", "claim_sent_async"}
    ):
        return None
    phase = None if job is None else job["row"]["phase"]
    if name == "check_system":
        capture = args[0] if args else kwargs.get("value")
        phase = getattr(getattr(capture, "phase", None), "value", phase)
    if phase is None:
        phase_by_action: dict[str | None, str] = {"reserve_async": "TX1", "claim_sent_async": "TX2"}
        phase = stack[-1]["phase"] if stack else phase_by_action.get(action)
    return clock, job, action, phase


def _system_component_call(
    state: dict[str, Any],
    rows: list[dict[str, Any]],
    stacks: dict[int, list[dict[str, Any]]],
    name: str,
    original: Any,
    *,
    only_parent: str | None = None,
) -> Any:
    def measured(*args: Any, **kwargs: Any) -> Any:
        stack = stacks.setdefault(threading.get_ident(), [])
        if only_parent is not None and (not stack or stack[-1]["kind"] != only_parent):
            return original(*args, **kwargs)
        context = _system_component_context(state, stack, name, args, kwargs)
        if context is None:
            return original(*args, **kwargs)
        clock, job, action, phase = context
        row: dict[str, Any] = {
            "call": len(rows) + 1,
            "kind": name,
            "start_ns": clock.monotonic_ns(),
            "system_job": None if job is None else job["row"]["job"],
            "phase": phase,
            "action": action,
            "caller": sys._getframe(1).f_code.co_name,
            "thread": threading.get_ident(),
            "parent_call": None if not stack else stack[-1]["call"],
            "caller_flag": kwargs.get("caller"),
            "current_flag": kwargs.get("current"),
            "cleanup_flag": kwargs.get("cleanup"),
        }
        rows.append(row)
        stack.append(row)
        try:
            value = original(*args, **kwargs)
        except BaseException as exc:
            row["exception"] = _native_risk_exception(exc)
            raise
        else:
            row["returned"] = True
            return value
        finally:
            row["end_ns"] = clock.monotonic_ns()
            stack.pop()

    return measured


@pytest.fixture
def _system_component_report(
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
    _system_cost_report: dict[str, Any],
) -> Iterator[None]:
    rows: list[dict[str, Any]] = []
    stacks: dict[int, list[dict[str, Any]]] = {}
    for module in (native_paper_module, paper_journal_module):
        monkeypatch.setattr(
            module,
            "_check_native_paper_system",
            _system_component_call(
                _system_cost_report,
                rows,
                stacks,
                "check_system",
                cast("Any", module)._check_native_paper_system,
            ),
        )
    monkeypatch.setattr(
        paper_order_records,
        "_system_stage",
        _system_component_call(
            _system_cost_report, rows, stacks, "system_stage", paper_order_records._system_stage
        ),
    )
    monkeypatch.setattr(
        paper_plans,
        "_setting_parent_metadata",
        _system_component_call(
            _system_cost_report,
            rows,
            stacks,
            "setting_parent",
            paper_plans._setting_parent_metadata,
        ),
    )
    for attribute, name in (
        ("_current", "configuration_current"),
        ("_match_record", "match_record"),
    ):
        monkeypatch.setattr(
            NativePaperConfigurationOwner,
            attribute,
            _system_component_call(
                _system_cost_report,
                rows,
                stacks,
                name,
                getattr(NativePaperConfigurationOwner, attribute),
            ),
        )
    for attribute, name in (
        ("native_paper_configuration_from_bytes", "activation_decode"),
        ("native_paper_configuration_bytes", "activation_encode"),
    ):
        monkeypatch.setattr(
            paper_config_module,
            attribute,
            _system_component_call(
                _system_cost_report,
                rows,
                stacks,
                name,
                getattr(paper_config_module, attribute),
                only_parent="match_record",
            ),
        )
    yield
    with capfd.disabled():
        print("SYSTEM-COMPONENT-COST-DIAG " + json.dumps(rows, sort_keys=True))  # noqa: T201 -- Buffered unchanged currentness calls, not an authority/check bypass.


@pytest.fixture(autouse=True)
def _current_collection_reads(
    monkeypatch: pytest.MonkeyPatch,
    _native_risk_cause_report: dict[str, list[dict[str, Any]]],
    _system_cost_report: dict[str, Any],
    _setting_cost_report: None,
    _system_component_report: None,
) -> None:
    """Use the production per-read refresh with this fixture's actual public clients."""
    create = system_cases._actual_setting_chain

    @asynccontextmanager
    async def refreshed_chain(
        active: _Active,
        initial: InitialInputs,
        *,
        observe_cost: bool = True,
        observe_pages: bool = False,
    ) -> AsyncIterator[_ActualSettingChain]:
        async with create(
            active, initial, observe_cost=observe_cost, observe_pages=observe_pages
        ) as actual:
            collector = actual.original.risk._source
            assert isinstance(collector, RiskCollector)
            read = collector._read
            clock = actual.original.active.case.paper.owner.clock
            _system_cost_report["clock"] = clock
            settings = actual.original.active.case.runtime._settings
            _system_cost_report["settings"].append(
                {
                    "exec.gate.read_timeout_ms": settings.get(EXEC_GATE_READ_TIMEOUT_MS),
                    "exec.gate.write_timeout_ms": settings.get(EXEC_GATE_WRITE_TIMEOUT_MS),
                    "exec.report_wait_ms": settings.get(EXEC_REPORT_WAIT_MS),
                }
            )
            deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000

            async def current_read(
                book: RiskBook,
                keys: tuple[InstrumentKey, ...],
                accounts: tuple[AccountState | PaperAccountState, ...],
            ) -> _Read:
                assert book is RiskBook.PAPER
                assert keys == (actual.original.intent.instrument_key,)
                # NativePaperInputs._read awaits ports.refresh before these same reads.
                # This helper obtains real funding, quote statistics and depth, retaining
                # each response's actual timestamps; it never restamps cached observations.
                row: dict[str, Any] = {
                    "book": book.value,
                    "start_mono_ns": clock.monotonic_ns(),
                    "functional_deadline_ns": deadline,
                    "max_guard_age_ns": collector._terms.max_guard_age_ns,
                    "human_integrity_enabled": None
                    if collector._terms.gate_policy is None
                    else collector._terms.gate_policy.integrity_enabled,
                    "receptions_before": actor_cases._published_receptions(
                        actual.original, actual.original.reads.statistics_source
                    ),
                }
                _native_risk_cause_report["reads"].append(row)
                try:
                    # The shared positive collector owns refresh at this actual read boundary.
                    row["read_start_mono_ns"] = clock.monotonic_ns()
                    result = await read(book, keys, accounts)
                except BaseException as exc:
                    row["exception"] = _native_risk_exception(exc)
                    raise
                else:
                    row["read_result"] = result
                    row["receptions_after"] = actor_cases._published_receptions(
                        actual.original, actual.original.reads.statistics_source
                    )
                    return result
                finally:
                    row["end_mono_ns"] = clock.monotonic_ns()

            with monkeypatch.context() as patch:
                patch.setattr(collector, "_read", current_read)
                # PAPER-UNPROFILED-BOUNDARY-CONTROL: costs already archived; keep real reads.
                yield actual

    monkeypatch.setattr(system_cases, "_actual_setting_chain", refreshed_chain)


def _mount(actual: _ActualSettingChain) -> None:
    case = actual.original.active.case
    # The actual fixture mounts once, after the acknowledged PRIMARY order exists.
    case.runtime.require_native_protection()


async def _cursor(actual: _ActualSettingChain) -> tuple[int, int] | None:
    case = actual.original.active.case
    scope = actual.original.plans._owned().venue.scope
    return await case.paper.owner.run(lambda writer: _native_event_cursor_pending(writer, scope))


async def _received_rows(actual: _ActualSettingChain) -> list[Row]:
    case = actual.original.active.case
    return await case.paper.owner.run(
        lambda writer: writer.query(
            "SELECT seq,audit_seq,payload_json FROM event_outbox WHERE kind=? ORDER BY seq",
            (PROTECTION_CONSUMPTION_KIND,),
        )
    )


def _measure_protection_association(
    monkeypatch: pytest.MonkeyPatch,
) -> list[dict[str, object]]:
    protection_origin = protection_journal._protection_origin_at
    calls: list[dict[str, object]] = []

    def observed_protection_origin(*args: Any, **kwargs: Any) -> Any:
        paper, _writer, publication_id, ordinal, at = args
        clock = paper.owner.clock
        frame: FrameType | None = sys._getframe(1)
        callers = []
        for _ in range(4):
            if frame is None:
                break
            callers.append({"name": frame.f_code.co_name, "line": frame.f_lineno})
            frame = frame.f_back
        row: dict[str, object] = {
            "call": len(calls) + 1,
            "publication_id": publication_id,
            "event_ordinal": ordinal,
            "current_publication_id": at.event_id,
            "at_sequence": kwargs.get("at_sequence"),
            "source_publication_id": kwargs.get("source_publication_id"),
            "callers": callers,
        }
        calls.append(row)
        started = clock.monotonic_ns()
        row["start_ns"] = started
        try:
            result = protection_origin(*args, **kwargs)
        except BaseException as exc:
            row["error"] = type(exc).__name__ + ":" + str(exc)
            raise
        else:
            row["first_fill_mono_ns"] = result.first_fill_mono_ns
            return result
        finally:
            ended = clock.monotonic_ns()
            row.update(end_ns=ended, inclusive_ns=ended - started)

    monkeypatch.setattr(protection_journal, "_protection_origin_at", observed_protection_origin)
    return calls


@pytest.fixture
def _origin_call_boundary_report(
    monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> Iterator[None]:
    calls = _measure_protection_association(monkeypatch)
    before = _linux_load()
    yield
    after = _linux_load()
    with capfd.disabled():
        print(  # noqa: T201 -- Bounded buffered evidence only after the real horizon/cleanup.
            "ORIGIN-CALL-DIAG "
            + json.dumps(
                {"calls": calls, "load_before": before, "load_after": after}, sort_keys=True
            )
        )


def _measure_economic_predecessor(monkeypatch: pytest.MonkeyPatch) -> None:
    """Observe the actual post-recheck handoff without changing its operations."""
    dispatch = dispatch_module.dispatch
    write = dispatch_module._write
    unknown = execution_engine.ExecEngine._unknown

    def show(stage: str, **fields: object) -> None:
        print(  # noqa: T201 -- Temporary measured Linux-only handoff observation.
            "HANDOFF-DIAG " + json.dumps({"stage": stage, **fields}, default=str, sort_keys=True)
        )

    async def observed_write(*args: Any, **kwargs: Any) -> Any:
        try:
            result = await write(*args, **kwargs)
        except BaseException as exc:
            show(
                "write-exception",
                exception=type(exc).__name__,
                message=str(exc)[:2400],
                frames=[
                    f"{row.filename}:{row.lineno}:{row.name}"
                    for row in traceback.extract_tb(exc.__traceback__)[-12:]
                ],
            )
            raise
        show("write-result", outcome=result.outcome, snapshot=result.snapshot)
        return result

    async def observed_dispatch(*args: Any, **kwargs: Any) -> Any:
        record, clock, bounds = args[5], args[6], kwargs["bounds"]
        cutoff, latest_sign = dispatch_module.send_window(record, bounds)
        show(
            "dispatch-enter",
            key=record.key,
            state=args[0].dispatch_state(record.key),
            now=clock.monotonic_ns(),
            cutoff=cutoff,
            latest_sign=latest_sign,
            deadline=kwargs["deadline_ns"],
            uncertainty_limit=bounds.clock_uncertainty_ns,
        )
        try:
            result = await dispatch(*args, **kwargs)
        except BaseException as exc:
            show("dispatch-exception", exception=type(exc).__name__, message=str(exc)[:2400])
            raise
        show(
            "dispatch-result",
            key=record.key,
            dispatch_stage=result.stage,
            result=result.result,
            state=args[0].dispatch_state(record.key),
            now=clock.monotonic_ns(),
        )
        return result

    def observed_unknown(self: Any, record: Any) -> Any:
        show(
            "unknown-report",
            state=self._journal.dispatch_state(record.key),
            frames=[
                f"{row.filename}:{row.lineno}:{row.name}"
                for row in traceback.extract_stack(limit=5)
            ],
        )
        return unknown(self, record)

    audit = journal_module.PaperRiskRepository._check_primary_observed_economic

    def observed_audit(
        self: Any, writer: Any, value: Any, cut: Any, economic_saved: Any, observed_saved: Any
    ) -> Any:
        try:
            return audit(self, writer, value, cut, economic_saved, observed_saved)
        except Exception as exc:
            if str(exc) == "PAPER_PRIMARY_ORIGINAL_RECEIVED_EVENT_CHANGED":
                origin = json.loads(value.plan_origin_json)
                evidence = TypeAdapter(OrderEvidence).validate_json(
                    origin["evidence_json"], strict=True
                )
                event = evidence.event
                delivery = observed_saved.transition.events[origin["event_ordinal"]]
                before: dict[str, Any] = {}
                after: dict[str, Any] = {}
                if isinstance(event, OrderEvent) and isinstance(delivery.event, OrderEvent):
                    before = json.loads(journal_module._primary_event_data(event))
                    after = json.loads(journal_module._primary_event_data(delivery.event))
                print(  # noqa: T201 -- Temporary exact failed financial-audit operands.
                    "AUDIT-EVENT-DIAG "
                    + json.dumps(
                        {
                            "event_type": type(event).__name__,
                            "delivery_type": type(delivery.event).__name__,
                            "data_equal": before == after,
                            "delta": {
                                key: [before.get(key), after.get(key)]
                                for key in before.keys() | after.keys()
                                if before.get(key) != after.get(key)
                            },
                            "due_utc_ns": delivery.due_utc_ns,
                            "received_utc_ns": None
                            if event is None
                            else event.stamp.received_utc_ns,
                            "received_mono_ns": None
                            if event is None
                            else event.stamp.received_mono_ns,
                            "observed_mono_ns": evidence.observed_mono_ns,
                        },
                        default=str,
                        sort_keys=True,
                    )
                )
            raise

    monkeypatch.setattr(
        journal_module.PaperRiskRepository, "_check_primary_observed_economic", observed_audit
    )
    monkeypatch.setattr(dispatch_module, "_write", observed_write)
    monkeypatch.setattr(execution_engine, "dispatch", observed_dispatch)
    monkeypatch.setattr(execution_engine.ExecEngine, "_unknown", observed_unknown)


def _decimal_form(value: Decimal | None) -> Decimal | None:
    if value is None:
        return None
    text = format(value, "f")
    return Decimal(text + ("0" if "." in text else ".0"))


def _assert_event_money_content(event: OrderEvent) -> None:
    """Decimal scale is equivalent; actual financial/content/native-time movement is not."""
    original = journal_module._primary_event_data(event)
    equivalent = event.model_copy(
        update={
            "last_price": _decimal_form(event.last_price),
            "average_price": _decimal_form(event.average_price),
            "commission": _decimal_form(event.commission),
            "realized_pnl": _decimal_form(event.realized_pnl),
        }
    )
    assert journal_module._primary_event_data(equivalent) == original
    assert event.commission is not None
    assert event.last_price is not None
    assert event.client_id is not None
    for update in (
        {"commission": event.commission + Decimal("0.000000001")},
        {"last_price": event.last_price + Decimal("0.1")},
        {"client_id": event.client_id + "_changed"},
    ):
        assert journal_module._primary_event_data(event.model_copy(update=update)) != original
    receipt = event.stamp.model_copy(
        update={
            "received_utc_ns": event.stamp.received_utc_ns + 1,
            "received_mono_ns": event.stamp.received_mono_ns + 1,
        }
    )
    assert (
        journal_module._primary_event_data(event.model_copy(update={"stamp": receipt})) == original
    )
    native_time = event.stamp.model_copy(
        update={"event_time_ms": (event.stamp.event_time_ms or 0) + 1}
    )
    assert (
        journal_module._primary_event_data(event.model_copy(update={"stamp": native_time}))
        != original
    )


def _assert_recheck_guard(
    context: ContextBinding, source: NativePaperSourceV2, cut: PaperFinancialCut
) -> None:
    policy = bound_decision_context(context).evaluation_policy()
    guard = policy.guard
    assert isinstance(guard, PaperNativeGuardFacts)
    assert guard.source.model_dump() == source.model_dump()
    assert guard.as_of_ns == cut.inputs.utc_ns
    assert guard.facts_seq == cut.revision
    assert policy.guard_origin is not None
    assert policy.guard_origin.virtual_account_hash == guard.virtual_account_hash


def _assert_setting_context(
    actual: _ActualSettingChain, approval: ApprovedOrderIntent, cut: PaperFinancialCut
) -> None:
    intent = actual.original.intent
    settings = tuple(
        context
        for state in cut.states
        for context in state.contexts
        if context.dispatch_key.purpose is DispatchPurpose.SETTING_LEVERAGE
        and context.dispatch_key.intent_id == intent.intent_id
    )
    assert len(settings) == 1
    setting = settings[0]
    setting_record = actual.records.record(setting.dispatch_key)
    assert setting_record is not None
    assert setting.origin == setting_record.origin.value == intent.origin.value
    assert setting.reservation_id is None
    assert setting.verdict_id == approval.verdict_hash
    assert setting.limit_set_hash == approval.limit_set_hash


def _assert_setting_recheck(actual: _ActualSettingChain) -> None:
    """The real SYSTEM selection precedes a durable replacement approval and PRIMARY TX1."""
    owner, intent = actual.original.active.case.owner, actual.original.intent
    first = owner.lookup(EvaluationRequest(intent))
    assert first is not None
    replacement = owner.lookup(RecheckRequest(intent, first.records[-1].record_hash))
    assert replacement is not None
    assert replacement.after.revision > replacement.before.revision
    old, new = first.answer.approval, replacement.answer.approval
    assert old is not None
    assert new is not None
    assert old.reservation_id is not None
    assert new.reservation_id is not None
    assert old.reservation_id != new.reservation_id
    assert first.context is not None
    assert replacement.context is not None
    before = bound_decision_context(first.context).payload.decision.inputs.native_paper
    after = bound_decision_context(replacement.context).payload.decision.inputs.native_paper
    assert isinstance(before, NativePaperSourceV2)
    assert isinstance(after, NativePaperSourceV2)
    # The actual SYSTEM movement still refuses the earlier economic approval.
    # The new receipt, rather than an ENTRY exception, authorizes the changed state.
    assert not _entry_economic_predecessor_holds(
        before.economic_source,
        after.economic_source,
        old.reservation_id,
        after.reservation_ledger,
    )
    assert after.recheck is not None
    assert after.recheck.prior_answer == first.answer
    assert after.recheck.prior_record.record_hash == first.records[-1].record_hash
    assert (
        after.recheck.evaluation_utc_ns
        == bound_decision_context(replacement.context).payload.decision.inputs.now_utc_ns
    )
    original_ledger = {
        item.spec.original.reservation_id: item for item in after.reservation_ledger.items
    }
    evaluated_ledger = {
        item.spec.original.reservation_id: item for item in after.evaluation_ledger.items
    }
    assert original_ledger[old.reservation_id].phase is ReservationPhase.RESERVED
    assert evaluated_ledger[old.reservation_id].phase is ReservationPhase.EXPIRED
    before_cut, after_cut = (
        before.economic_source.validated_originals()[0],
        after.economic_source.validated_originals()[0],
    )
    _assert_recheck_guard(replacement.context, after, after_cut)
    original = next(
        row
        for state in before_cut.states
        for row in state.engines
        if row.profile.key == intent.instrument_key
    )
    selected = next(
        row
        for state in after_cut.states
        for row in state.engines
        if row.profile.key == intent.instrument_key
    )
    assert original.native_allocation is not None
    assert original.native_allocation.selected_leverage is None
    assert selected.native_allocation is not None
    assert selected.native_allocation.selected_leverage == new.target_leverage
    _assert_setting_context(actual, old, after_cut)
    ledger = {item.spec.original.reservation_id: item for item in replacement.ledger_after.items}
    assert ledger[old.reservation_id].phase is ReservationPhase.EXPIRED
    assert ledger[old.reservation_id].retained_units == 0
    assert ledger[old.reservation_id].spec.original.trade_ref is None
    assert ledger[new.reservation_id].phase is ReservationPhase.RESERVED
    assert ledger[new.reservation_id].spec.original.trade_ref is None
    current = owner.read(intent.book)
    assert current is not None
    dispatched = next(
        item
        for item in current.ledger.items
        if item.spec.original.reservation_id == new.reservation_id
    )
    assert dispatched.phase is ReservationPhase.DISPATCHED


@pytest.mark.usefixtures("_origin_call_boundary_report")
def test_delayed_primary_fill_is_observed_and_protected_before_market_ack(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, crossing_peer: _CrossingPeer
) -> None:
    _measure_economic_predecessor(monkeypatch)

    async def run() -> None:
        async with market_cases._actual_primary(
            initial_inputs, monkeypatch, observe_cost=False
        ) as actual:
            _assert_setting_recheck(actual)
            case = actual.original.active.case
            primary = actual.original.plans._owned().venue._saved
            assert primary is not None
            assert primary.transition.operation == "SUBMIT_ORDER"
            primary_history = await case.paper.native_flat_history()
            assert primary_history.financial is not None
            primary_inputs = primary_history.financial.inputs
            assert primary_inputs.utc_ns == primary.transition.utc_ns
            assert primary_inputs.funding
            assert all(row.utc_ns == primary_inputs.utc_ns for row in primary_inputs.funding)
            await _cross_for_next_market(actual, crossing_peer)
            _mount(actual)
            saved = await case.financial.refresh_market(
                case.runtime, deadline_ns=market_cases._deadline(actual)
            )
            assert saved.transition.operation == "MARKET"
            assert saved.transition.fills
            filled_event = next(
                delivery.event
                for delivery in saved.transition.events
                if isinstance(delivery.event, OrderEvent)
                and delivery.event.execution_type == "TRADE"
            )
            _assert_event_money_content(filled_event)
            record = next(key for key, _body in case.owner.machine_snapshot().orders)
            order = actual.records.order(record)
            assert order is not None
            assert order.state is OrderState.FILLED
            assert order.cumulative_quantity > 0
            debts = await actual.records.pending_primary_effects(
                deadline_ns=market_cases._deadline(actual)
            )
            assert all(
                effect.kind is not EffectKind.PROTECT_FILL
                for debt in debts
                for effect in debt.effects
            )
            cursor = await _cursor(actual)
            assert cursor is not None
            assert cursor[0] >= saved.sequence
            protection = case.runtime.require_native_protection()
            assert protection._owner.desk._covers
            assert not protection._owner.pending
            # The next window receives the actual SYSTEM AlgoEvent produced by that protection.
            await case.financial.refresh_market(
                case.runtime, deadline_ns=market_cases._deadline(actual)
            )
            assert await _received_rows(actual)
            assert not paper_protection_source.has_pending(case.financial)
            history = await case.paper.native_flat_history()
            assert history.financial is not None
            assert len(history.financial.fill_ids) == len(set(history.financial.fill_ids))

    asyncio.run(run())


def test_terminal_delivery_full_rollback_keeps_cursor_and_operation_debt(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, crossing_peer: _CrossingPeer
) -> None:
    async def run() -> None:
        async with market_cases._actual_primary(
            initial_inputs, monkeypatch, observe_cost=False
        ) as actual:
            case = actual.original.active.case
            await _cross_for_next_market(actual, crossing_peer)
            _mount(actual)
            await case.financial.refresh_market(
                case.runtime, deadline_ns=market_cases._deadline(actual)
            )
            before = await _cursor(actual)
            assert not await _received_rows(actual)
            # This is a real SQLite transaction failure at the new consumption append.
            await case.paper.owner.run(
                lambda writer: writer.execute(
                    "CREATE TEMP TRIGGER terminal_delivery_rollback "
                    "BEFORE INSERT ON event_outbox "
                    "WHEN NEW.kind='PAPER_PROTECTION_DELIVERY_V1' BEGIN "
                    "SELECT RAISE(ABORT,'terminal delivery rollback'); END"
                )
            )
            try:
                with pytest.raises(Exception, match="terminal delivery rollback"):
                    await case.financial.refresh_market(
                        case.runtime, deadline_ns=market_cases._deadline(actual)
                    )
                assert await _cursor(actual) == before
                assert not await _received_rows(actual)
                _origin, binding = paper_financial_source._economic_bound(case.financial)
                assert binding.economic is not None
                assert binding.economic.issued
                assert binding.economic.failures
            finally:
                await case.paper.owner.run(
                    lambda writer: writer.execute("DROP TRIGGER terminal_delivery_rollback")
                )

    async def refused() -> None:
        with pytest.raises(
            paper_financial_source.NativePaperFinancialUnavailableError,
            match="UNRETIRED_OPERATION_DEBT",
        ):
            await run()

    asyncio.run(refused())


def test_cancelled_market_observer_keeps_loan_until_real_child_finally(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, crossing_peer: _CrossingPeer
) -> None:
    async def run() -> None:
        entered, release = asyncio.Event(), asyncio.Event()
        original = paper_protection_source._market_origin
        loans: list[object] = []

        async def held_origin(
            binding: paper_protection_source._ProtectionBinding, captured: object
        ) -> object:
            loans.append(captured)
            entered.set()
            await release.wait()
            return await original(binding, captured)

        async with market_cases._actual_primary(
            initial_inputs, monkeypatch, observe_cost=False
        ) as actual:
            case = actual.original.active.case
            await _cross_for_next_market(actual, crossing_peer)
            _mount(actual)
            await case.financial.refresh_market(
                case.runtime, deadline_ns=market_cases._deadline(actual)
            )
            before = await _cursor(actual)
            with monkeypatch.context() as held:
                held.setattr(paper_protection_source, "_market_origin", held_origin)
                observer = asyncio.create_task(
                    case.financial.refresh_market(
                        case.runtime, deadline_ns=market_cases._deadline(actual)
                    )
                )
                try:
                    async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                        await entered.wait()
                    (loan,) = loans
                    assert case.financial.protection_delivery_lent(loan)
                    observer.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await observer
                    assert case.financial.protection_delivery_lent(loan)
                    assert await _cursor(actual) == before
                finally:
                    release.set()
                    _origin, binding = paper_financial_source._economic_bound(case.financial)
                    assert binding.economic is not None
                    await asyncio.gather(
                        *tuple(binding.economic.market_pending), return_exceptions=True
                    )
                    await asyncio.gather(observer, return_exceptions=True)
            assert not case.financial.protection_delivery_lent(loans[0])
            assert await _cursor(actual) == before
            assert not await _received_rows(actual)

    async def refused() -> None:
        with pytest.raises(
            paper_financial_source.NativePaperFinancialUnavailableError,
            match="UNRETIRED_OPERATION_DEBT",
        ):
            await run()

    asyncio.run(refused())
