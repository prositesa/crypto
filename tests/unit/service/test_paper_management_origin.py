"""New scripted AI entry into the original native PAPER management writer.

Provider responses, external health transport, loopback market frames and the
management predicate/ancillary facts are scripted DATA. Method observers only
forward the actual Risk/execution methods; the actual Core journal/runtime and PositionManager,
output checker/quorum/journal, authority source, Service,
Risk, PRIMARY, fill, profile producer and protection run. This does not attest
provider access, native safe-box isolation or phase acceptance. No MANUAL trade
is relabelled, and no execution or Risk result is supplied here.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, replace
from decimal import Decimal
from sys import _current_frames
from threading import Event, get_ident
from traceback import extract_tb
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_market.rest_support import raw_body
from tests.unit.brain.discussion_builders import full_quorum, ruling
from tests.unit.brain.pack_builders import CYCLE, call_request, symbol_facts
from tests.unit.brain.record_builders import ai_call, call_result
from tests.unit.ctl import test_market_loopback_hub as controlled_peer
from tests.unit.risk.support import STRATEGY_VERSION
from tests.unit.service import native_paper_market_peer as market_peer
from tests.unit.service import test_default_paper_execution as execution_cases
from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service import test_native_paper_system_journal as system_cases
from trader.agent.brain.check import OutputCheck
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.execution.engine import ExecStatus
from trader.execution.intake import IntakeResult
from trader.execution.protection import ProtectionStatus
from trader.execution.settings_writes import SettingsVerdict
from trader.positions.manager import (
    DispatchState,
    EventKind,
    ExecutionAvailability,
    ExecutionProgress,
    ManagementEvent,
    PositionManager,
)
from trader.positions.native_journal import ManagementJournalConflictError
from trader.risk.inputs import RepositoryClock
from trader.risk.memory_store import EvaluationRequest, InvalidCommit, RecheckRequest
from trader.risk.native_paper import (
    NativePaperPublisher,
    NativePaperSystemPhase,
    NativePaperWorkKind,
)
from trader.store.audit_db import AuditIntegrityError, AuditLog
from trader.store.repos import paper_protection as protection_repo
from trader.store.repos.events import MAX_EVENT_BATCH, read_events
from trader.store.repos.paper_risk import (
    PAPER_RISK_EVENT_KIND,
    PaperRiskEvent,
    _native_system_journal_value,
)
from trader.sys.service import paper_order_records, paper_plans, paper_protection_source
from trader.sys.service.brain_packs import PackStore
from trader.sys.service.management_execution import NativePaperManagementExecution
from trader.sys.service.paper_brain_authority import BrainOrderAuthorities
from trader.sys.service.paper_inputs import NativePaperInputs
from trader.sys.service.paper_service import NativePaperService
from trader_domain.brain_catalog import Role
from trader_domain.brain_ids import episode_id_of, request_id_of
from trader_domain.brain_outputs import AdvisorV1, DecisionV1, DecisionV2, Parsed
from trader_domain.brain_pack import (
    BarSeries,
    EvidencePack,
    FundingSection,
    SymbolFacts,
    stat_decimal,
)
from trader_domain.brain_records import CheckStatus, DecisionRecordV2
from trader_domain.brain_specs import SPECS
from trader_domain.brain_wire import BrainCallRequest, request_sha256
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.guard_wire import GateOrigin
from trader_domain.manage_params import default_values
from trader_domain.manage_vocab import (
    EvidenceKind,
    InvalidationReading,
    ManageAction,
    ManageFacts,
    ManageReason,
    Truth,
)
from trader_domain.management_command import ManagementRequest
from trader_domain.management_horizon import ManagementOperationHorizonV1
from trader_domain.paper_protection import ProtectionJournalData, protection_journal_data
from trader_domain.risk_inputs import RiskInputs
from trader_domain.risk_intent import IntentEffect, IntentOrigin, RiskBook, TradeIntent
from trader_domain.risk_limits import RiskLimitSet
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import RiskCheckRecord, canonical_json, plain_object
from trader_domain.risk_verdict import VerdictDecision

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from trader.config.settings import Settings
    from trader.positions.manager import ManagementRecord
    from trader.risk.engine import PreviewPacket, RiskEngine
    from trader.risk.memory_store import AdmissionStamp
    from trader.risk.native_paper import NativePaperRiskRepository
    from trader.store.connection import WriterConnection
    from trader.store.repos.events import OutboxEvent
    from trader.store.repos.paper import PaperRepository
    from trader.store.repos.paper_risk import PaperRiskRepository
    from trader.store.runtime import ConfigurationGeneration, ExecutionStoreRuntime
    from trader.sys.service.management_runtime import (
        NativeManagementAdmission,
        NativeManagementRuntime,
    )
    from trader.sys.service.paper_execution import NativePaperExecution
    from trader.sys.service.paper_financial_source import (
        NativePaperFinancialSource,
        _EconomicOperation,
    )
    from trader.sys.service.paper_protection import NativePaperProtection
    from trader_domain.brain_ensemble import RoleAnswer
    from trader_domain.clock import Clock
    from trader_domain.learn_adapt import ParamValue
    from trader_domain.paper_financial import PaperFinancialCut
    from trader_domain.paper_ports import PaperSaved
    from trader_domain.risk_inputs import NativePaperSourceV2

crossing_peer = market_peer.crossing_peer
__all__ = ["crossing_peer"]


def test_model_scaled_setting_intent_uses_canonical_native_origin() -> None:
    """Pure MODEL codec DATA from the original P4 calculation, never admission.

    The namespace has no actor, engine, task or issued capture. Only the pure
    formatter reads it; it is never offered to a Writer or execution boundary.
    The actual AI/native causal witness below keeps its original scaled input.
    """
    current, cut, record, origin = system_cases._model_setting()
    intent = TradeIntent.model_validate_json(str(origin["intent_json"]), strict=True)
    assert intent.entry_price is not None
    document = loads_strict(str(origin["intent_json"]).encode("ascii"))
    assert isinstance(document, dict)
    price = format(intent.entry_price, "f")
    document["entry_price"] = price + ("00" if "." in price else ".00")
    scaled = TradeIntent.model_validate_json(canonical_bytes(document), strict=True)
    assert scaled.entry_price == intent.entry_price
    assert scaled.origin is intent.origin
    assert canonical_json(scaled) == origin["intent_json"]
    answer = GateAnswer.model_validate_json(str(origin["answer_json"]), strict=True)
    inputs = RiskInputs.model_validate_json(str(origin["inputs_json"]), strict=True)
    limits = RiskLimitSet.model_validate_json(str(origin["limits_json"]), strict=True)
    data = SimpleNamespace(
        inputs=SimpleNamespace(
            held=IntakeResult(intent=scaled, answer=answer),
            inputs=SimpleNamespace(inputs=inputs, limits=limits),
        ),
        outcome_json=None,
    )
    encoded = paper_order_records._system_origin(
        cast("paper_order_records._SystemStage", data), record, NativePaperSystemPhase.TX1
    )
    # Every pre-existing canonical model field, record and outcome byte remains
    # identical to the original MODEL sample; only caller Decimal scale differs.
    assert loads_strict(encoded.encode("ascii")) == origin
    value = _native_system_journal_value(current, cut, record, None, origin_json=encoded)
    assert value.risk_codec == "UNCHANGED"
    assert value.order_json is None
    wrong = loads_strict(encoded.encode("ascii"))
    assert isinstance(wrong, dict)
    wrong["intent_json"] = paper_plans._json(TradeIntent, scaled)
    assert wrong["intent_json"] != origin["intent_json"]
    with pytest.raises(ValueError, match="PAPER_NATIVE_SETTING_MODEL_NONCANONICAL"):
        _native_system_journal_value(
            current, cut, record, None, origin_json=canonical_bytes(wrong).decode("ascii")
        )


@dataclass(frozen=True)
class _ScriptedAgent:
    """An original plan and parameter snapshot authored before any entry I/O."""

    decision: DecisionV1
    values: tuple[ParamValue, ...]

    @classmethod
    def original(cls) -> _ScriptedAgent:
        document = ruling().model_dump(mode="json")
        document["entry"] = {
            "order_kind": "LIMIT",
            "price": "82760.00",
            "price_low": "82750.00",
            "price_high": "82770.00",
            "time_in_force": "GTC",
            "ttl_min": 30,
        }
        document["stop"] = {"price": "81518.60", "working_type": "MARK_PRICE"}
        document["take_profits"] = [
            {"price": "84000.00", "fraction_pct": 60},
            {"price": "85000.00", "fraction_pct": 40},
        ]
        document["sizing"] = {"basis": "RISK_FRACTION", "value": "0.001"}
        document["invalidation"] = {
            "price": "81600.00",
            "condition": "the scripted post-fill DATA invalidation event is TRUE",
        }
        document["triggers"] = []
        decision = DecisionV1.model_validate_json(canonical_bytes(document), strict=True)
        return cls(decision, default_values())

    def quorum(self) -> list[RoleAnswer]:
        output = []
        for row in full_quorum():
            if row.role is Role.FINAL:
                output.append(replace(row, answer=self.decision))
                continue
            assert isinstance(row.answer, AdvisorV1)
            document = row.answer.model_dump(mode="json")
            if row.answer.stance.value in {"LONG", "SHORT"}:
                long = row.answer.stance.value == "LONG"
                document["target"] = (
                    self.decision.take_profits[0].price if long else self.decision.stop.price
                )
                document["invalidation"] = {
                    "price": self.decision.stop.price
                    if long
                    else self.decision.take_profits[0].price,
                    "condition": "the original scripted scenario is invalidated",
                }
            answer = AdvisorV1.model_validate_json(canonical_bytes(document), strict=True)
            output.append(replace(row, answer=answer))
        return output

    def pack(self, as_of_ms: int) -> EvidencePack:
        """Pack the original mark/index and the declared native depth DATA before entry."""
        mark_wire = controlled_peer.synthetic_frame("!markPrice@arr@1s", as_of_ms, 1)
        assert mark_wire is not None
        mark = next(row for row in json.loads(mark_wire)["data"] if row["s"] == "BTCUSDT")
        # _declared_watched_books uses this SAME original depth DATA for its
        # stable BTC book. Native REST/diff/bookTicker all expose that book;
        # the base peer's separate !bookTicker template is not its depth top.
        depth = json.loads(raw_body("depth_btcusdt_l100.json"))
        bid_text, bid_quantity = depth["bids"][0]
        ask_text, ask_quantity = depth["asks"][0]
        template = symbol_facts("BTCUSDT", mark["p"])
        document = template.model_dump(mode="json")
        bid, ask = Decimal(bid_text), Decimal(ask_text)
        document["book"] = {
            "bid": str(bid),
            "ask": str(ask),
            "bid_qty": bid_quantity,
            "ask_qty": ask_quantity,
            "spread_bps": str(stat_decimal((ask - bid) / ((ask + bid) / 2) * 10_000)),
        }
        document["mark"]["index"] = mark["i"]
        # symbol_facts derives the bands from the original 0.95/1.05
        # multipliers. The authored plan changes no filter or grounding bound.
        document["funding"] = FundingSection(
            rate=Decimal(mark["r"]), next_funding_ms=mark["T"]
        ).model_dump(mode="json")
        document["bars"] = [
            BarSeries.model_validate_json(
                canonical_bytes(
                    series.model_dump(mode="json")
                    | {
                        "first_open_ms": as_of_ms
                        - as_of_ms % series.timeframe.milliseconds
                        - len(series.rows) * series.timeframe.milliseconds
                    }
                ),
                strict=True,
            ).model_dump(mode="json")
            for series in template.bars
        ]
        facts = SymbolFacts.model_validate_json(canonical_bytes(document), strict=True)
        return EvidencePack.seal(as_of_exch_ms=as_of_ms, symbols=(facts,))

    def intent(
        self, authorities: BrainOrderAuthorities, decision_id: str, *, created_ns: int
    ) -> TradeIntent:
        authority = authorities.for_book(RiskBook.PAPER).registered_authorities()[decision_id]
        decision = self.decision
        return TradeIntent.model_validate_json(
            canonical_bytes(
                {
                    "book": "PAPER",
                    "origin": "AI",
                    "strategy_version_id": STRATEGY_VERSION,
                    "decision_id": decision_id,
                    "opportunity_id": None,
                    "venue": "USD_M",
                    "symbol": decision.symbol,
                    "reference_symbol": decision.symbol,
                    "action": decision.action.value,
                    "trade_ref": "NEW",
                    "target_ref": "NONE",
                    "trigger_ref": decision_id,
                    "leg": 0,
                    "order_kind": decision.entry.order_kind.value,
                    "entry_price": decision.entry.price,
                    "time_in_force": decision.entry.time_in_force.value,
                    "sizing": decision.sizing.model_dump(mode="json"),
                    "reduce_fraction": None,
                    "leverage_request": decision.leverage_request,
                    "margin_type_pref": None,
                    "protection": {
                        "stop": {
                            "trigger_price": decision.stop.price,
                            "working_type": decision.stop.working_type.value,
                        },
                        "take_profits": [
                            {
                                "trigger_price": target.price,
                                "fraction_of_position": str(Decimal(target.fraction_pct) / 100),
                            }
                            for target in decision.take_profits
                        ],
                        "trailing": None,
                    },
                    "invalidation_price": decision.invalidation.price,
                    "timeframe": decision.horizon.timeframe.value,
                    "raw_confidence": str(Decimal(decision.confidence_pct) / 100),
                    "risk_reward": decision.stated_risk_reward,
                    "expected_value_r": decision.stated_ev_r,
                    "evidence_refs": [decision.pack_hash],
                    "authority_ref": decision_id,
                    "authority_kind": authority.kind.value,
                    "authority_valid_until_utc_ns": authority.valid_until_utc_ns,
                    "authority_scope": {
                        "symbols": list(authority.symbols),
                        "clusters": [],
                        "families": [family.value for family in authority.families],
                        "excluded_symbols": list(authority.excluded_symbols),
                        "sides": [side.value for side in authority.sides],
                    },
                    "created_utc_ns": created_ns,
                }
            ),
            strict=True,
        )


@contextmanager
def _published_scripted_authorities(
    directory: Path,
    clock: Clock,
    script: _ScriptedAgent,
    *,
    extra_cycle_id: str | None = None,
) -> Iterator[tuple[BrainOrderAuthorities, str, _ScriptedAgent, EvidencePack]]:
    """Publish this original script against its own native-peer-price pack."""
    directory.mkdir(mode=0o700)
    journals, packs_path = directory / "journal", directory / "packs"
    journals.mkdir(mode=0o700)
    packs_path.mkdir(mode=0o700)
    pack = script.pack(clock.now_utc_ns() // 1_000_000)
    original_document = script.decision.model_dump(mode="json")
    original_document["pack_hash"] = pack.pack_ref
    published_script = replace(
        script,
        decision=DecisionV1.model_validate_json(canonical_bytes(original_document), strict=True),
    )
    with (
        BrainJournal(journals, clock, state_digest=provider_state_digest) as journal,
        PackStore(packs_path) as packs,
    ):
        packs.put(pack)
        authorities = BrainOrderAuthorities(journal, packs, clock, SPECS)
        try:
            rows = tuple((CYCLE, row) for row in published_script.quorum())
            if extra_cycle_id is not None:
                assert extra_cycle_id != CYCLE
                episode = episode_id_of(extra_cycle_id, "BTCUSDT")
                rows += tuple(
                    (
                        extra_cycle_id,
                        replace(
                            row,
                            request_id=request_id_of(
                                episode,
                                row.role,
                                row.provider,
                                0,
                                round_no=3 if row.role is Role.FINAL else 1,
                            ),
                        ),
                    )
                    for row in published_script.quorum()
                )
            for cycle, row in rows:
                assert row.answer is not None
                document = row.answer.model_dump(mode="json")
                document["pack_hash"] = pack.pack_ref
                if row.role is Role.FINAL:
                    document["schema_id"] = "brain.decision.v2"
                    document["book"] = "PAPER"
                    document["authority"] = {
                        "kind": "PLAN",
                        "symbols": ["BTCUSDT"],
                        "families": [],
                        "excluded_symbols": [],
                        "exclude_venues": [],
                        "sides": ["LONG"],
                        "size_factor": "0.4",
                        "valid_until_utc_ms": pack.as_of_exch_ms + 120 * 60_000,
                    }
                schema = str(document["schema_id"])
                template = call_request(pack, schema, row.role)
                fields = {name: getattr(template, name) for name in BrainCallRequest.model_fields}
                fields.update(
                    request_id=row.request_id,
                    cycle_id=cycle,
                    deadline_utc_ns=clock.now_utc_ns() + 60_000_000_000,
                )
                request = BrainCallRequest.model_validate(fields, strict=True)
                checker = OutputCheck(
                    request,
                    pack,
                    clock,
                    provider=row.provider,
                    symbol="BTCUSDT",
                    mode=SPECS[row.provider].schema_mode,
                )
                body = canonical_bytes(document)
                now = clock.now_utc_ns()
                result = call_result(
                    request_id=request.request_id,
                    provider_id=row.provider,
                    account_id=row.account_id,
                    output_json=body.decode("ascii"),
                    output_sha256=hashlib.sha256(body).hexdigest(),
                    started_utc_ns=now,
                    received_utc_ns=now,
                    latency_ms=0,
                )
                checked = checker.check(result)
                assert isinstance(checked, Parsed), checked
                assert isinstance(checked.answer, AdvisorV1 | DecisionV1 | DecisionV2)
                record = ai_call(
                    at_utc_ns=now,
                    request_id=row.request_id,
                    cycle_id=cycle,
                    episode_id=episode_id_of(cycle, "BTCUSDT"),
                    symbol="BTCUSDT",
                    role=row.role,
                    round_no=3 if row.role is Role.FINAL else 1,
                    output_schema_id=schema,
                    pack_sha256=pack.content_sha256(),
                    pack_ref=pack.pack_ref,
                    prompt_sha256=request_sha256(request),
                    deadline_utc_ns=request.deadline_utc_ns,
                    result=result,
                    check=CheckStatus.PARSED,
                )
                journal.append(record)
                authorities.observe_result(record)
            (decision,) = (
                item.record
                for item in journal.replay()
                if isinstance(item.record, DecisionRecordV2) and item.record.cycle_id == CYCLE
            )
            yield authorities, decision.decision_id, published_script, pack
        finally:
            authorities.close()


class _ExchangeClock:
    """The genuine corrected repository clock; unavailable never means host UTC."""

    def __init__(self, repository: NativePaperRiskRepository) -> None:
        self.original = RepositoryClock(repository)

    def corrected_utc_ns(self) -> int:
        now = self.original.now_utc_ns()
        if now is None:
            raise RuntimeError("original exchange-corrected management clock unavailable")
        return now


class _RecordingRisk:
    """Observe the actual Risk object without replacing the factory dependency."""

    def __init__(self, original: RiskEngine) -> None:
        self.original = original
        self._evaluate = original.evaluate
        self.calls: list[tuple[TradeIntent, GateAnswer]] = []
        self.collection: list[dict[str, object]] = []

    async def evaluate(self, intent: TradeIntent) -> GateAnswer:
        answer = await self._evaluate(intent)
        self.calls.append((intent, answer))
        return answer


def _record_original_primary_query_source(
    owner: NativePaperExecution, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Observe public mismatch field names from the same original native query read."""
    paper = owner._runtime._paper
    assert paper is not None
    original = paper._primary_query_source

    def observed(
        writer: WriterConnection, journal: PaperRiskRepository, cut: PaperFinancialCut
    ) -> NativePaperSourceV2:
        actual = cast("NativePaperSourceV2", original(writer, journal, cut))
        held = owner._repository._source
        if actual != held:
            fields = tuple(
                name
                for name in type(actual).model_fields
                if held is None or getattr(actual, name) != getattr(held, name, None)
            )
            print(  # noqa: T201 -- Public field names only, never source replacement or protected values.
                "P11-NORMAL-PRIMARY-SOURCE-DIFFERENCE " + json.dumps({"changed_fields": fields}),
                flush=True,
            )
        return actual

    monkeypatch.setattr(paper, "_primary_query_source", observed)


def _record_actual_configuration_observation(
    owner: NativePaperExecution, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Expose missing/changed original Core observations without replacing a result."""
    store = owner._origin.store
    core = store.core_writer
    original = store.observe_configuration
    original_core_observation = core.observe_configuration
    original_worker_observation = core._observe_configuration
    original_work = core._work
    running_operations: list[str] = []

    def observed_work(operation: Any) -> Any:
        name = getattr(operation, "__qualname__", type(operation).__qualname__)
        code = getattr(operation, "__code__", None)
        label = str(name) if code is None else f"{name}:{code.co_firstlineno}"
        running_operations.append(label)
        try:
            return original_work(operation)
        finally:
            running_operations.pop()

    def observed_worker(started: Event) -> tuple[int, int, int, int] | None:
        writer = core._writer
        note = {
            "writer_missing": writer is None,
            "on_writer_thread": get_ident() == core._owner,
            "transaction_active": None if writer is None else writer.transaction_active,
        }
        actual = original_worker_observation(started)
        if actual is None:
            print(  # noqa: T201 -- Availability booleans only; forward the actual metadata job unchanged.
                "P11-NORMAL-CONFIGURATION-WORKER " + json.dumps(note, sort_keys=True),
                flush=True,
            )
        return actual

    def observed_core(deadline_ns: int) -> tuple[int, int, int, int] | None:
        # Snapshot only; do not wait, log or call the original operation under this lock.
        with core._audit_metadata_lock:
            before = {
                "on_writer_thread": get_ident() == core._owner,
                "closed": core._closed,
                "write_jobs": core._write_jobs,
                "scheduling_unknown": core._audit_scheduling_unknown,
                "configuration_pending": (
                    core._config_future is not None and not core._config_future.done()
                ),
                "configuration_started": (
                    core._config_started is not None and core._config_started.is_set()
                ),
            }
        writer_stack: list[str] = []
        frame = None if core._owner is None else _current_frames().get(core._owner)
        while frame is not None and len(writer_stack) < 32:
            code = frame.f_code
            filename = code.co_filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
            writer_stack.append(f"{filename}:{frame.f_lineno}:{code.co_name}")
            frame = frame.f_back
        actual = original_core_observation(deadline_ns)
        if actual is None:
            print(  # noqa: T201 -- Original scheduling facts only, not approval or a substituted result.
                "P11-NORMAL-CONFIGURATION-CORE " + json.dumps(before, sort_keys=True),
                flush=True,
            )
            print(  # noqa: T201 -- Callable names/definition lines only; never arguments, rows or result values.
                "P11-NORMAL-CONFIGURATION-WRITER-WORK "
                + json.dumps(
                    {
                        "running_operations": list(running_operations),
                        "writer_stack_before": writer_stack,
                    }
                ),
                flush=True,
            )
        return actual

    def observed(
        baseline: ConfigurationGeneration, *, deadline_ns: int
    ) -> ConfigurationGeneration | None:
        actual = original(baseline, deadline_ns=deadline_ns)
        if actual is None or actual != baseline:
            print(  # noqa: T201 -- Only original observation availability/lifetime booleans, never values or credentials.
                "P11-NORMAL-CONFIGURATION-OBSERVATION "
                + json.dumps(
                    {
                        "result": "MISSING" if actual is None else "CHANGED",
                        "within_original_deadline": store.clock.monotonic_ns() < deadline_ns,
                        "same_core_owner": store._core is core,
                        "core_closed": core.closed,
                        "same_clock": core.clock is store.clock,
                    },
                    sort_keys=True,
                ),
                flush=True,
            )
        return actual

    monkeypatch.setattr(core, "_observe_configuration", observed_worker)
    monkeypatch.setattr(core, "observe_configuration", observed_core)
    monkeypatch.setattr(core, "_work", observed_work)
    monkeypatch.setattr(store, "observe_configuration", observed)


def _record_original_collect(
    preview: NativePaperInputs, risk: _RecordingRisk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Observe this actual instance; forward its saved bound method once in the same task."""
    assert risk.original._source is preview
    original_collect = preview.collect
    assert getattr(original_collect, "__self__", None) is preview
    assert getattr(original_collect, "__func__", None) is NativePaperInputs.collect

    async def collect(intent: TradeIntent, expected: AdmissionStamp) -> PreviewPacket:
        caller = asyncio.current_task()
        note: dict[str, object] = {"same_source": risk.original._source is preview}
        risk.collection.append(note)
        try:
            packet = await original_collect(intent, expected)
        except BaseException as error:
            message = str(error)
            note["error_type"] = type(error).__name__
            repository = preview._state.repository
            works = tuple(repository._works.values())
            note["native_source_lifetime"] = {
                "closed": repository._closed,
                "publisher_actual": type(repository._publisher) is NativePaperPublisher,
                "work_kinds": [work.kind.value for work in works],
                "work_tasks_done": [work.task.done() for work in works],
            }
            note["source_trace"] = [
                {
                    "file": frame.filename.removeprefix("/work/"),
                    "line": frame.lineno,
                    "function": frame.name,
                }
                for frame in extract_tb(error.__traceback__)
                if frame.filename.startswith("/work/src/")
            ]
            note["public_message"] = (
                message
                if re.fullmatch(r"[A-Z][A-Z0-9_.:]*", message)
                or message
                in {
                    "native PAPER collector owner changed",
                    "native PAPER book moved during source capture",
                    "native PAPER source lacks configured venue read ports",
                    "native PAPER source publisher unavailable",
                }
                else None
            )
            raise
        else:
            note["input_positions"] = [
                {
                    "symbol": position.symbol,
                    "venue": position.venue.value,
                    "trade_ref": position.trade_ref,
                }
                for account in packet.inputs.accounts
                for position in account.positions
            ]
            return packet
        finally:
            note["same_task"] = asyncio.current_task() is caller

    monkeypatch.setattr(preview, "collect", collect)
    assert risk.original._source is preview


async def _actual_management_risk_note(
    error: BaseException,
    manager: PositionManager | NativeManagementRuntime,
    risk: _RecordingRisk,
    repository: NativePaperRiskRepository,
    trade_ref: str,
    journal_deadline_ns: int,
) -> None:
    """Read actual existing state/receipt only, under the original journal-call bound."""
    note: dict[str, object] = {
        "evaluate_calls": len(risk.calls),
        "collect_calls": len(risk.collection),
        "collection": risk.collection,
    }
    try:
        if risk.calls:
            intent, answer = risk.calls[-1]
            verdict = answer.verdict
            receipt = repository.lookup(EvaluationRequest(intent))
            note.update(
                returned={
                    "intent_id": verdict.intent_id,
                    "book": verdict.book.value,
                    "venue": verdict.venue.value,
                    "dry_run": verdict.dry_run,
                    "effect": verdict.effect.value,
                    "decision": verdict.decision.value,
                    "reason_codes": [code.value for code in verdict.reason_codes],
                    "gate_notes": None if verdict.gates is None else list(verdict.gates.notes),
                },
                request={
                    "intent_id": intent.intent_id,
                    "book": intent.book.value,
                    "venue": intent.venue.value,
                    "action": intent.action.value,
                    "trade_ref": intent.trade_ref,
                },
                receipt_present=receipt is not None,
                receipt_record_hash=None if receipt is None else receipt.records[-1].record_hash,
                receipt_answer_matches=None if receipt is None else receipt.answer == answer,
            )
        saved = await manager.snapshot_async(trade_ref, journal_deadline_ns=journal_deadline_ns)
        note.update(
            core_revision=saved.revision,
            pending=[
                {
                    "intent_id": item.command.intent.intent_id,
                    "book": item.command.intent.book.value,
                    "venue": item.command.intent.venue.value,
                    "action": item.command.intent.action.value,
                    "state_ver": item.command.state_ver,
                }
                for item in saved.pending
            ],
        )
    except Exception as diagnostic_error:  # noqa: BLE001 -- A read-only diagnostic must never replace the original binding failure.
        note["diagnostic_error"] = type(diagnostic_error).__name__
    error.add_note("P11-MANAGEMENT-RISK-BIND " + json.dumps(note, sort_keys=True))


async def _actual_setting_tx1(
    owner: NativePaperExecution, entry: TradeIntent
) -> dict[str, str | int]:
    """Read the intent hash from the real saved SYSTEM TX1 and its audit row."""
    paper = owner._runtime._paper
    assert paper is not None
    key = DispatchKey(entry.intent_id, DispatchPurpose.SETTING_LEVERAGE, 0, 0)
    current = owner._records.record(key)
    assert current is not None

    def read(writer: WriterConnection) -> dict[str, str | int]:
        audit = AuditLog(writer, owner._clock)
        audit.verify()
        for event in read_events(writer, after=0, limit=MAX_EVENT_BATCH):
            if event.kind != PAPER_RISK_EVENT_KIND:
                continue
            value = PaperRiskEvent.from_bytes(canonical_bytes(event.payload))
            if value.plan_origin_json is None:
                continue
            origin = loads_strict(value.plan_origin_json.encode("ascii"))
            if not isinstance(origin, dict) or (origin.get("format"), origin.get("phase")) != (
                "trader.native-setting-origin.v1",
                "TX1",
            ):
                continue
            record = DispatchRecord.from_body(
                loads_strict(str(origin["record_json"]).encode("ascii"))
            )
            if record.key != key:
                continue
            assert audit.payload(event.audit_sequence) == event.payload
            assert record.request_hash == current.request_hash
            assert origin["intent_json"] == canonical_json(entry)
            return {
                "publication_id": event.event_id,
                "audit_sequence": event.audit_sequence,
                "intent_id": record.key.intent_id,
                "purpose": record.key.purpose.value,
                "intent_json_sha256": hashlib.sha256(
                    str(origin["intent_json"]).encode("ascii")
                ).hexdigest(),
            }
        raise AssertionError("the actual native SYSTEM TX1 intent row is missing")

    return cast("dict[str, str | int]", await paper.owner.run(read))


async def _actual_management_tx1(
    owner: NativePaperExecution, actual: DispatchRecord
) -> ProtectionJournalData:
    """Read the same actual command/Risk/Core DATA saved in native SYSTEM FULL."""
    paper = owner._runtime._paper
    assert paper is not None

    def read(writer: WriterConnection) -> ProtectionJournalData:
        audit = AuditLog(writer, owner._clock)
        audit.verify()
        for event in read_events(writer, after=0, limit=MAX_EVENT_BATCH):
            if event.kind != PAPER_RISK_EVENT_KIND:
                continue
            value = PaperRiskEvent.from_bytes(canonical_bytes(event.payload))
            if value.dispatch_json != canonical_bytes(actual.body()).decode("ascii"):
                continue
            assert value.plan_origin_json is not None
            data = protection_journal_data(value.plan_origin_json)
            if data.phase != "TX1":
                continue
            assert audit.payload(event.audit_sequence) == event.payload
            assert data.record == actual
            return data
        raise AssertionError("the actual native management SYSTEM TX1 row is missing")

    return cast("ProtectionJournalData", await paper.owner.run(read))


async def _cross_actual_entry(owner: NativePaperExecution, peer: market_peer._CrossingPeer) -> None:
    saved = owner._plans._owned().venue._saved
    assert saved is not None
    (engine,) = saved.transition.state.engines
    (order,) = engine.orders
    assert order.status.value == "NEW"
    assert order.request.price is not None
    # MARKET can legitimately publish after PRIMARY. Follow that exact admitted
    # order in the current image and its durable dispatch, not the last operation.
    request = order.request
    assert request.dispatch_key.purpose is DispatchPurpose.PRIMARY
    record = owner._records.record(request.dispatch_key)
    assert record is not None
    assert record.key == request.dispatch_key
    assert record.scope == request.scope
    assert record.client_id == request.client_id
    assert record.instrument == request.key == engine.profile.key
    assert record.quantity == request.quantity
    assert record.side is request.side
    assert not record.reduce_only
    before = owner._hub.view.book("BTCUSDT", 1)
    assert before is not None
    bid, ask = peer.arm(order.request.price, engine.profile.price_tick)
    assert bid < ask < order.request.price
    deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
    while True:
        observed = owner._hub.view.book("BTCUSDT", 1)
        if (
            observed is not None
            and observed.last_update_id > before.last_update_id
            and observed.bids[0][0] == bid
            and observed.asks[0][0] == ask
        ):
            return
        assert owner._clock.monotonic_ns() < deadline, "original peer crossing was not delivered"
        await asyncio.sleep(0.01)


async def _wait_original_market_after_ack(
    owner: NativePaperExecution,
    monkeypatch: pytest.MonkeyPatch,
    *,
    symbol: str,
    deadline_ns: int,
) -> None:
    """Wait for the original peer/Hub worker and its completed management binding.

    Forwarding observers run in the original worker Task. They neither call a
    financial source from this scenario nor supply a frame, fill or completion.
    """
    before = owner._last_market
    before_book = owner._hub.view.book(symbol, 1)
    assert before is not None
    assert before_book is not None
    completed = asyncio.Event()
    failures: list[BaseException] = []
    original_market, original_bind = owner._observe_market, owner._bind_management

    async def observe_market(bound: int) -> None:
        try:
            await original_market(bound)
        except BaseException as failure:
            if asyncio.current_task() is owner._market:
                failures.append(failure)
                completed.set()
            raise

    async def observe_binding(bound: int) -> None:
        try:
            await original_bind(bound)
        except BaseException as failure:
            if asyncio.current_task() is owner._market:
                failures.append(failure)
                completed.set()
            raise
        latest = owner._last_market
        if (
            asyncio.current_task() is not owner._market
            or latest is None
            or latest.revision <= before.revision
        ):
            return
        (engine,) = (
            engine
            for engine in latest.transition.state.engines
            if engine.profile.key.symbol == symbol
        )
        if engine.book_update_id is not None and engine.book_update_id > before_book.last_update_id:
            completed.set()

    with monkeypatch.context() as patch:
        patch.setattr(owner, "_observe_market", observe_market)
        patch.setattr(owner, "_bind_management", observe_binding)
        remaining = deadline_ns - owner._clock.monotonic_ns()
        assert remaining > 0, "the original management wait expired before its next market frame"
        try:
            async with asyncio.timeout(remaining / 1_000_000_000):
                await completed.wait()
        except TimeoutError as failure:
            _raise_actual_retained_native_errors(owner, failure)
            raise
    if failures:
        raise failures[0]


def _raise_actual_retained_native_errors(
    owner: NativePaperExecution, observed: BaseException | None = None
) -> None:
    """Surface original retained native failures before a later lifetime refusal masks them."""
    failures: list[BaseException] = []
    for task in (owner._startup, owner._events, owner._market):
        if task is not None and task.done() and not task.cancelled():
            error = task.exception()
            if error is not None and all(error is not old for old in failures):
                failures.append(error)
    original = owner._runtime._failure
    if original is not None and all(original is not old for old in failures):
        failures.append(original)
    original = owner._last_error
    if original is not None and all(original is not old for old in failures):
        failures.append(original)
    if failures:
        if observed is not None and all(observed is not old for old in failures):
            failures.append(observed)
        raise BaseExceptionGroup("actual retained PAPER failures", failures)


async def _guard_during_actual_second_paper_capture(  # noqa: PLR0915 -- Original causal pause/Core commit/no-effect and retained pending oracles stay together.
    owner: NativePaperExecution,
    protection: NativePaperProtection,
    manager: NativeManagementRuntime,
    event: ManagementEvent,
    horizon: ManagementOperationHorizonV1,
    deadline_ns: int,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Scripted Guard DATA enters the actual same-runtime Core FULL while Paper awaits.

    Production observe_guard callers are absent in this source. No Guard token,
    native producer binding, approval, Core callback or venue effect is supplied.
    """
    original = owner._repository.capture_source_async
    entered, release = asyncio.Event(), asyncio.Event()
    captures: list[ManagementRequest] = []
    admissions: list[NativeManagementAdmission] = []

    async def observe_capture(
        expected: AdmissionStamp, *, deadline_ns: int | None = None
    ) -> NativePaperSourceV2:
        actual = cast("NativePaperSourceV2", await original(expected, deadline_ns=deadline_ns))
        current = asyncio.current_task()
        stage = None if current is None else protection._owner.binding.stages.get(current)
        if (
            stage is not None
            and stage.origin.management_command is not None
            and stage.request is not None
        ):
            captures.append(stage.origin.management_command)
            if len(captures) == 2:
                admission = stage.management_admission
                assert admission is not None
                assert admission._owner is manager._owner
                assert admission._child is current
                assert admission._command == stage.origin.management_command
                assert admission._operation is None
                admissions.append(admission)
                entered.set()
                await release.wait()
        return actual

    monkeypatch.setattr(owner._repository, "capture_source_async", observe_capture)
    handling = asyncio.create_task(
        manager.handle(event, journal_deadline_ns=deadline_ns, operation_horizon=horizon)
    )
    waiting = asyncio.create_task(entered.wait())
    try:
        done, _pending = await asyncio.wait(
            (handling, waiting),
            timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
            return_when=asyncio.FIRST_COMPLETED,
        )
        if handling in done:
            await handling
            raise AssertionError("actual management did not reach its second native PAPER capture")
        assert waiting in done
        assert len(captures) == 2
        command = captures[-1]
        saved = await manager.snapshot_async(event.trade_ref, journal_deadline_ns=deadline_ns)
        assert command in tuple(p.command for p in saved.pending)
        observed = replace(
            event,
            sequence=saved.event_sequence + 1,
            event_ref=event.event_ref + ":guard-frozen",
            expected_state_ver=saved.state.state_ver,
            availability=ExecutionAvailability.FROZEN,
            facts=replace(event.facts, now_ns=_ExchangeClock(owner._repository).corrected_utc_ns()),
        )
        frozen = await manager.observe_guard(observed, journal_deadline_ns=deadline_ns)
        assert frozen.revision > saved.revision
        assert frozen.availability is ExecutionAvailability.FROZEN
        assert command in tuple(p.command for p in frozen.pending)
        (admission,) = admissions
        assert admission._revoked
        key = DispatchKey(command.intent.intent_id, DispatchPurpose.MANAGEMENT_CLOSE, 0, 0)
        operation_id = protection._owner.binding.economic.venue._dispatch_id(key)
        paper = owner._runtime._paper
        assert paper is not None
        actual_effect: PaperSaved | None = None
        retained: ManagementRecord | None = None
        handled: ManagementRecord | None = None
        handling_failure: BaseException | None = None
        diagnostic_errors: list[BaseException] = []
        effect_read_completed = False
        release.set()
        try:
            with pytest.raises(ManagementJournalConflictError) as refused:
                handled = await handling
            assert refused.value.args == ("MANAGEMENT_ADMISSION_UNAVAILABLE",)
        except BaseException as error:
            handling_failure = error
            raise
        finally:
            # These are the two original post-assert reads, with the original bound.
            try:
                actual_effect = await paper.owner.run(
                    lambda _writer: paper.operation(
                        protection._owner.binding.economic.venue.scope, operation_id
                    )
                )
                effect_read_completed = True
            except BaseException as error:  # noqa: BLE001 -- Observe both original reads without masking the handling failure.
                diagnostic_errors.append(error)
            try:
                retained = await manager.snapshot_async(
                    event.trade_ref, journal_deadline_ns=deadline_ns
                )
            except BaseException as error:  # noqa: BLE001 -- Preserve the second diagnostic failure as data on the original error.
                diagnostic_errors.append(error)
            facts: dict[str, object] = {
                "intent_id": command.intent.intent_id,
                "original_deadline_ns": deadline_ns,
                "handling_returned": handled is not None,
                "admission_operation_claimed": admission._operation is not None,
                "admission_revoked": admission._revoked,
                "admission_retired": admission._retired,
                "admission_command_original": admission._command == command,
                "command_horizon_original": command.operation_horizon == horizon,
                "owner_admission_clear": manager._owner._admission is None,
                "paper_read_completed": effect_read_completed,
                "paper_saved": None
                if actual_effect is None
                else {
                    "event_id": actual_effect.event_id,
                    "sequence": actual_effect.sequence,
                    "revision": actual_effect.revision,
                    "audit_sequence": actual_effect.audit_sequence,
                    "operation": actual_effect.transition.operation,
                },
                "command_submit_full_count": (
                    None
                    if not effect_read_completed
                    else int(
                        actual_effect is not None
                        and actual_effect.transition.operation == "SUBMIT_ORDER"
                    )
                ),
                "core_availability": None if retained is None else retained.availability.value,
                "core_revision": None if retained is None else retained.revision,
                "command_pending": (
                    None
                    if retained is None
                    else command in tuple(p.command for p in retained.pending)
                ),
                "retained_command_horizons_original": (
                    None
                    if retained is None
                    else [
                        p.command.operation_horizon == horizon
                        for p in retained.pending
                        if p.command == command
                    ]
                ),
                "command_completed": (
                    None if retained is None else command.intent.intent_id in retained.completed_ids
                ),
                "diagnostic_errors": [
                    {"type": type(error).__name__, "message": str(error)}
                    for error in diagnostic_errors
                ],
            }
            note = "P11-GUARD-ACTUAL-FATE " + json.dumps(
                facts, sort_keys=True, separators=(",", ":"), ensure_ascii=True
            )
            print(note)  # noqa: T201 -- Same-call actual Core/PAPER/admission diagnostics.
            if handling_failure is not None:
                handling_failure.add_note(note)
            elif diagnostic_errors:
                raise diagnostic_errors[0]
        assert actual_effect is None, (
            "ordinary management produced an actual PAPER FULL after Core FROZEN"
        )
        assert protection._owner.records.dispatch_state(key) == "SENT"
        assert retained is not None
        assert retained.availability is ExecutionAvailability.FROZEN
        assert command in tuple(p.command for p in retained.pending)
        assert command.intent.intent_id not in retained.completed_ids
        assert command.operation_horizon == horizon
        assert manager._owner._admission is None
    finally:
        release.set()
        if not waiting.done():
            waiting.cancel()
        await asyncio.gather(waiting, handling, return_exceptions=True)


async def _guard_after_actual_paper_claim(  # noqa: PLR0913, PLR0915 -- One original thread admission/retained FULL/cancellation/status lifetime.
    owner: NativePaperExecution,
    protection: NativePaperProtection,
    manager: NativeManagementRuntime,
    execution: NativePaperManagementExecution,
    *,
    event: ManagementEvent,
    horizon: ManagementOperationHorizonV1,
    deadline_ns: int,
    monkeypatch: pytest.MonkeyPatch,
    cancel_observer: bool,
) -> None:
    """Pause the actual PAPER Writer after its real final claim, outside its lock.

    The other thread commits scripted FROZEN DATA through the same Core owner.
    The already accepted retained attempt keeps its actual FULL and result;
    cancellation affects only its observer, and status issues no new attempt.
    """
    original_claim = paper_protection_source.claim_economic_stage
    entered, release = Event(), Event()
    operations: list[_EconomicOperation] = []

    def claimed(source: NativePaperFinancialSource, operation: _EconomicOperation) -> None:
        original_claim(source, operation)
        stage = operation.protection
        if isinstance(stage, paper_protection_source._ProtectionStage) and (
            stage.origin.management_command is not None
        ):
            assert not operations
            operations.append(operation)
            entered.set()
            assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

    monkeypatch.setattr(paper_protection_source, "claim_economic_stage", claimed)
    handling = asyncio.create_task(
        manager.handle(event, journal_deadline_ns=deadline_ns, operation_horizon=horizon)
    )
    waiting = asyncio.create_task(
        asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
    )
    try:
        done, _pending = await asyncio.wait(
            (handling, waiting),
            timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
            return_when=asyncio.FIRST_COMPLETED,
        )
        if handling in done:
            await handling
            raise AssertionError("actual management did not reach its final PAPER claim")
        assert waiting in done
        assert await waiting
        (operation,) = operations
        stage = operation.protection
        assert isinstance(stage, paper_protection_source._ProtectionStage)
        command, admission = stage.origin.management_command, stage.management_admission
        assert command is not None
        assert admission is not None
        assert admission._operation is operation
        assert admission._child is operation.caller
        assert operation.phase.physical is None
        parent = manager._job
        assert parent is not None
        assert parent is admission._parent
        if cancel_observer:
            handling.cancel()
            with pytest.raises(asyncio.CancelledError):
                await handling
            assert manager._job is parent
            assert not parent.done()
            assert protection._owner.pending[operation.caller] is parent
        saved = await manager.snapshot_async(event.trade_ref, journal_deadline_ns=deadline_ns)
        observed = replace(
            event,
            sequence=saved.event_sequence + 1,
            event_ref=event.event_ref + ":guard-after-claim",
            expected_state_ver=saved.state.state_ver,
            availability=ExecutionAvailability.FROZEN,
            facts=replace(event.facts, now_ns=_ExchangeClock(owner._repository).corrected_utc_ns()),
        )
        frozen = await manager.observe_guard(observed, journal_deadline_ns=deadline_ns)
        assert frozen.availability is ExecutionAvailability.FROZEN
        assert admission._revoked
        assert operation.phase.physical is None
        release.set()
        if cancel_observer:
            collected = await manager.handle(
                event, journal_deadline_ns=deadline_ns, operation_horizon=horizon
            )
        else:
            collected = await handling
        assert collected.availability is ExecutionAvailability.FROZEN
        assert operation.phase.reaped
        assert operation.phase.installed
        assert admission._retired
        assert manager._owner._admission is None
        assert not protection._owner.pending
        key = DispatchKey(command.intent.intent_id, DispatchPurpose.MANAGEMENT_CLOSE, 0, 0)
        operation_id = protection._owner.binding.economic.venue._dispatch_id(key)
        paper = owner._runtime._paper
        assert paper is not None
        actual_effect = await paper.owner.run(
            lambda _writer: paper.operation(operation.binding.venue.scope, operation_id)
        )
        assert actual_effect is not None
        assert actual_effect.transition.operation == "SUBMIT_ORDER"
        assert protection._owner.records.dispatch_state(key) == "OUTCOME"
        record = protection._owner.records.record(key)
        assert record is not None
        assert record.safety_exit is False
        status_calls: list[ManagementRequest] = []
        original_status = execution.status

        async def observed_status(request: ManagementRequest) -> ExecutionProgress:
            status_calls.append(request)
            return await original_status(request)

        monkeypatch.setattr(execution, "status", observed_status)
        recovered = await manager.recover(event.trade_ref, journal_deadline_ns=deadline_ns)
        assert status_calls == [command]
        assert recovered.availability is ExecutionAvailability.FROZEN
        assert all(p.command.operation_horizon == horizon for p in recovered.pending)
        assert manager._owner._admission is None
        assert (
            await paper.owner.run(
                lambda _writer: paper.operation(operation.binding.venue.scope, operation_id)
            )
            == actual_effect
        )
    finally:
        release.set()
        entered.set()
        await asyncio.gather(waiting, handling, return_exceptions=True)


async def _actual_read_shutdown_with_waiting_management_child(  # noqa: C901, PLR0913, PLR0915 -- One actual original READ/child/shutdown lifetime and its retained errors.
    owner: NativePaperExecution,
    protection: NativePaperProtection,
    manager: NativeManagementRuntime,
    event: ManagementEvent,
    horizon: ManagementOperationHorizonV1,
    deadline_ns: int,
    monkeypatch: pytest.MonkeyPatch,
    *,
    probe: list[dict[str, object]],
) -> None:
    original_read = owner._repository.capture_source_async
    original_close = protection.close
    ready, close_entered = asyncio.Event(), asyncio.Event()
    readers: list[asyncio.Task[NativePaperSourceV2]] = []
    gates: list[Event] = []
    children: list[asyncio.Task[object]] = []
    works: list[object] = []

    async def reading(
        expected: AdmissionStamp, *, deadline_ns: int | None = None
    ) -> NativePaperSourceV2:
        child = asyncio.current_task()
        stage = None if child is None else protection._owner.binding.stages.get(child)
        if (
            readers
            or stage is None
            or stage.origin.management_command is None
            or stage.request is None
        ):
            return cast(
                "NativePaperSourceV2", await original_read(expected, deadline_ns=deadline_ns)
            )
        assert child is not None
        assert not owner._repository._works
        with read_cases._returned_read_gate() as (returned, release):
            gates.append(release)
            first = asyncio.create_task(original_read(expected))
            readers.append(first)
            waiting = asyncio.create_task(returned.wait())
            try:
                done, _pending = await asyncio.wait(
                    (first, waiting),
                    timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if first in done:
                    await first
                    raise AssertionError("original native READ did not reach its physical return")
                assert waiting in done
                (work,) = owner._repository._works
                assert work._kind is NativePaperWorkKind.READ
                assert work._task is first
                assert work._physical_result is not None
                works.append(work)
                children.append(child)
                ready.set()
                return cast(
                    "NativePaperSourceV2", await original_read(expected, deadline_ns=deadline_ns)
                )
            finally:
                release.set()
                if not waiting.done():
                    waiting.cancel()
                await asyncio.gather(waiting, return_exceptions=True)

    async def closing() -> None:
        if works and not probe:
            (work,) = works
            (child,) = children
            stage = protection._owner.binding.stages[child]
            paper = owner._runtime._paper
            assert paper is not None
            probe.append(
                {
                    "publisher_pool_reaped": owner._runtime._job.physical_reaped,
                    "read_registered": work in owner._repository._works,
                    "read_return_registered": work in paper._native_returns,
                    "child_owned": child in protection._owner.pending,
                    "child_done": child.done(),
                    "financial_parent_owned": protection._owner.pending.get(child) is manager._job,
                    "original_horizon": stage.origin.management_command is not None
                    and stage.origin.management_command.operation_horizon == horizon,
                }
            )
            close_entered.set()
        await original_close()

    monkeypatch.setattr(owner._repository, "capture_source_async", reading)
    monkeypatch.setattr(protection, "close", closing)
    handling = asyncio.create_task(
        manager.handle(event, journal_deadline_ns=deadline_ns, operation_horizon=horizon)
    )
    waiting = asyncio.create_task(ready.wait())
    try:
        done, _pending = await asyncio.wait(
            (handling, waiting),
            timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
            return_when=asyncio.FIRST_COMPLETED,
        )
        if handling in done:
            await handling
            raise AssertionError("management ended before its actual native READ wait")
        assert waiting in done
        (child,) = children
        (work,) = works
        stage = protection._owner.binding.stages[child]
        command = stage.origin.management_command
        admission = stage.management_admission
        assert command is not None
        assert admission is not None
        assert admission._child is child
        assert admission._parent is manager._job
        assert admission._operation is None
        assert protection._owner.pending[child] is manager._job
        saved = await manager.snapshot_async(event.trade_ref, journal_deadline_ns=deadline_ns)
        assert command in tuple(p.command for p in saved.pending)
        receipt = owner._repository.lookup(EvaluationRequest(command.intent))
        assert receipt is not None
        assert receipt.answer.verdict.decision is VerdictDecision.APPROVED
        assert receipt.answer.verdict.effect is IntentEffect.RISK_REDUCING
        assert receipt.answer.verdict.book is RiskBook.PAPER
        assert not receipt.answer.verdict.dry_run
        while True:
            following = owner._repository.lookup(
                RecheckRequest(command.intent, receipt.records[-1].record_hash)
            )
            if following is None:
                break
            receipt = following
        assert receipt.records[-1] == stage.origin.management_risk_check
        check = receipt.records[-1]
        assert isinstance(check, RiskCheckRecord)
        check.verify()
        key = DispatchKey(command.intent.intent_id, DispatchPurpose.MANAGEMENT_CLOSE, 0, 0)
        actual_record = protection._owner.records.record(key)
        assert actual_record is not None
        assert not actual_record.safety_exit
        assert protection._owner.records.dispatch_state(key) == "SENT"
        origin = await _actual_management_tx1(owner, actual_record)
        assert origin.management_command == command
        first = readers[0]
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        assert owner._repository._closed
        assert work in owner._repository._works
        gates[0].set()
        retirement = owner._runtime._retirement
        assert retirement is not None
        entered = asyncio.create_task(close_entered.wait())
        try:
            done, _pending = await asyncio.wait(
                (retirement, entered),
                timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
                return_when=asyncio.FIRST_COMPLETED,
            )
            if retirement in done and not entered.done():
                await retirement
                raise AssertionError("native shutdown ended before joining its protection child")
            assert entered in done
            outcomes = await asyncio.gather(handling, retirement, return_exceptions=True)
            child_error, retirement_error = outcomes
            probe[0]["child_error_type"] = type(child_error).__name__
            probe[0]["child_error"] = (
                str(child_error) if isinstance(child_error, BaseException) else None
            )
            probe[0]["retirement_error_type"] = type(retirement_error).__name__
            probe[0]["retirement_error"] = (
                str(retirement_error) if isinstance(retirement_error, BaseException) else None
            )
        finally:
            if not entered.done():
                entered.cancel()
            await asyncio.gather(entered, return_exceptions=True)
    finally:
        for release in gates:
            release.set()
        if not waiting.done():
            waiting.cancel()
        for reader in readers:
            if not reader.done():
                reader.cancel()
        await asyncio.gather(waiting, handling, *readers, return_exceptions=True)


def _observe_checkpoint_images(monkeypatch: pytest.MonkeyPatch) -> None:
    original = protection_repo.checkpoint_consumption_candidate

    def observe(
        paper: PaperRepository,
        writer: WriterConnection,
        checkpoint: OutboxEvent,
        captured: object,
        image: protection_repo._CheckpointImage,
        current: PaperSaved,
    ) -> protection_repo.ProtectionDeliveryConsumption | None:
        capture = cast("paper_protection_source._Checkpoint", captured)
        body = cast("dict[str, object]", loads_strict(capture.image))
        delivery = capture.stage.origin.delivery_dispatch
        facts: dict[str, object] = {
            "status": image.status,
            "unsettled": image.unsettled,
            "flags": {
                key: body[key]
                for key in (
                    "closing",
                    "close_owed",
                    "cancels_owed",
                    "retry_pending",
                    "depth",
                    "extras",
                )
            },
            "trade_state": image.trade.state.value,
            "open_quantity": str(image.trade.open_quantity),
            "checkpoint_event_id": checkpoint.event_id,
            "origin_publication_id": capture.stage.origin.publication_id,
            "origin_event_ordinal": capture.stage.origin.event_ordinal,
            "original_deadline_ns": capture.stage.deadline_ns,
            "processing_saved_event_id": current.event_id,
            "processing_saved_sequence": current.sequence,
            "delivery_dispatch": None
            if delivery is None
            else {
                "purpose": delivery.key.purpose.value,
                "intent_id": delivery.key.intent_id,
                "client_id": delivery.client_id,
                "trade_id": delivery.trade_id,
            },
            "ledger": {
                "filled_quantity": str(image.trade.filled_quantity),
                "reduced_quantity": str(image.trade.reduced_quantity),
                "fill_ids": image.trade.fill_ids,
                "entry_client_ids": image.trade.entry_client_ids,
            },
            "native": [
                {
                    "symbol": engine.profile.key.symbol,
                    "quantity": str(engine.quantity),
                    "orders": [
                        {
                            "purpose": order.request.dispatch_key.purpose.value,
                            "intent_id": order.request.dispatch_key.intent_id,
                            "client_id": order.request.client_id,
                            "order_id": order.order_id,
                            "status": order.status.value,
                            "quantity": str(order.request.quantity),
                            "executed_quantity": str(order.executed_quantity),
                            "reduce_only": order.request.reduce_only,
                        }
                        for order in engine.orders
                    ],
                }
                for engine in current.transition.state.engines
                if engine.profile.key == image.trade.key
            ],
        }
        try:
            return original(paper, writer, checkpoint, captured, image, current)
        except AuditIntegrityError as error:
            if error.args == ("PAPER_PROTECTION_DELIVERY_EFFECTS_STILL_PENDING",):
                error.add_note(
                    "P11-CHECKPOINT-IMAGEFACTS "
                    + json.dumps(facts, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
                )
            raise

    monkeypatch.setattr(protection_repo, "checkpoint_consumption_candidate", observe)


def _run_original_ai_management(  # noqa: C901, PLR0913, PLR0915 -- One shared actual entry/fill/profile/Core/Risk/native execution chain.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: market_peer._CrossingPeer,
    capfd: pytest.CaptureFixture[str],
    *,
    guard_interleaving: bool = False,
    after_claim: bool = False,
    cancel_observer: bool = False,
    read_shutdown_probe: list[dict[str, object]] | None = None,
) -> None:
    # The existing binding witness imports this module; reuse it after collection.
    from tests.unit.service import test_management_first_fill_binding as binding_cases  # noqa: PLC0415

    _observe_checkpoint_images(monkeypatch)
    script = _ScriptedAgent.original()

    async def scenario() -> None:  # noqa: PLR0915 -- Preserve the single physical original entry/fill/profile/management lifetime.
        retained: list[
            tuple[
                _ScriptedAgent,
                BrainOrderAuthorities,
                str,
                Settings,
                ExecutionStoreRuntime,
                EvidencePack,
            ]
        ] = []
        with ExitStack() as journals, monkeypatch.context() as patch:

            def service_with_original_authority(
                settings: Settings, store: ExecutionStoreRuntime, **kwargs: Any
            ) -> NativePaperService:
                authorities, decision_id, published_script, pack = journals.enter_context(
                    _published_scripted_authorities(
                        tmp_path / "scripted-orders", store.clock, script
                    )
                )
                assert published_script.decision.model_dump(exclude={"pack_hash"}) == (
                    script.decision.model_dump(exclude={"pack_hash"})
                )
                health = store.health_snapshot()
                assert health is not None
                assert health[0] is store.clock
                retained.append(
                    (
                        published_script,
                        authorities,
                        decision_id,
                        settings,
                        store,
                        pack,
                    )
                )
                return NativePaperService(
                    settings, store, authorities=authorities.for_book(RiskBook.PAPER), **kwargs
                )

            # Only supply the actual optional authority constructor port. The
            # original helper's Service, native bootstrap and MANUAL path stay unchanged.
            patch.setattr(execution_cases, "NativePaperService", service_with_original_authority)
            async with (
                execution_cases._owner_case(
                    tmp_path / "native", monkeypatch, declared=True, healthy_brain=True
                ) as (service, owner),
            ):
                await service.start_execution()
                _record_actual_configuration_observation(owner, monkeypatch)
                _record_original_primary_query_source(owner, monkeypatch)
                (
                    published_script,
                    authorities,
                    decision_id,
                    _native_settings,
                    actual_store,
                    pack,
                ) = retained[0]
                pack_facts = pack.facts_of("BTCUSDT")
                assert pack_facts is not None
                observed = owner._hub.view.symbol("BTCUSDT")
                assert observed is not None
                assert observed.mark is not None
                assert observed.mark.mark == pack_facts.mark.mark
                assert observed.mark.index == pack_facts.mark.index
                book = owner._hub.view.book("BTCUSDT", 1)
                assert book is not None
                assert book.bids[0][0] == pack_facts.book.bid
                assert book.asks[0][0] == pack_facts.book.ask
                entry = published_script.intent(
                    authorities, decision_id, created_ns=owner._clock.now_utc_ns()
                )
                assert entry.origin is IntentOrigin.AI
                deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                prepared_settings = await service.prepare_settings(entry, deadline_ns=deadline)
                assert prepared_settings.verdict is SettingsVerdict.READY, prepared_settings
                setting_tx1 = await _actual_setting_tx1(owner, entry)
                with capfd.disabled():
                    print("P11-NORMAL-SYSTEM-TX1 " + json.dumps(setting_tx1, sort_keys=True))  # noqa: T201 -- Actual saved-row/audit identity and hash, never a MODEL receipt.
                with binding_cases._observe_original_binding(owner) as factory_binding:
                    submitted = await service.submit_tool(entry, deadline_ns=deadline)
                    assert submitted.report.status is ExecStatus.RECORDED, (
                        "ORIGINAL_AI_PRIMARY_API",
                        submitted.report,
                        submitted.verdict,
                    )
                    await _cross_actual_entry(owner, crossing_peer)
                    try:
                        await asyncio.wait_for(
                            factory_binding.opened.wait(),
                            timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1_000,
                        )
                    except TimeoutError:
                        _raise_actual_retained_native_errors(owner)
                        raise
                assert len(factory_binding.records) == 1
                protection = owner._runtime.require_native_protection()
                (cover,) = protection._owner.desk._covers.values()
                assert cover.status is ProtectionStatus.VERIFIED
                assert cover.trade.open_quantity > 0
                assert cover.algo is not None
                assert cover.trade.first_fill_mono_ns is not None
                assert cover.fills
                manager = owner._management
                assert manager is not None
                assert manager is service._management
                assert factory_binding.records[0].runtime is manager
                assert factory_binding.records[0].record.trade.trade_ref == cover.trade.trade_id
                journal_owner = manager._owner
                assert journal_owner._store is actual_store
                assert manager._manager._risk is owner.risk
                execution = manager._manager._execution
                assert isinstance(execution, NativePaperManagementExecution)
                assert execution._core is journal_owner
                assert execution._risk is owner.risk
                assert execution._protection is protection
                assert execution._runtime is manager
                exchange_clock = manager._manager._clock
                core_clock = journal_owner._clock
                identity_reader = journal_owner._identity
                assert identity_reader is not None
                identity = identity_reader.measure()
                issued_utc = core_clock.now_utc_ns()
                issued_mono = core_clock.monotonic_ns()
                duration = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                horizon = ManagementOperationHorizonV1(
                    original_request_ref="p11-scripted-management-close",
                    issued_utc_ns=issued_utc,
                    deadline_utc_ns=issued_utc + duration,
                    issued_mono_ns=issued_mono,
                    deadline_mono_ns=issued_mono + duration,
                    boot_id=identity.boot_id,
                    time_namespace=identity.time_namespace,
                )
                # Borrow the factory record; its first-fill profile and fill_ns
                # are immutable.
                opened = await manager.snapshot_async(
                    cover.trade.trade_id, journal_deadline_ns=core_clock.monotonic_ns() + duration
                )
                trade = opened.trade
                assert trade.trade_ref == cover.trade.trade_id
                assert trade.entry == entry
                recorded_risk = _RecordingRisk(owner.risk)
                monkeypatch.setattr(owner.risk, "evaluate", recorded_risk.evaluate)
                preview = service.preview_inputs
                assert type(preview) is NativePaperInputs
                assert preview is owner._preview
                _record_original_collect(preview, recorded_risk, monkeypatch)
                submitted_management: list[tuple[ManagementRequest, GateAnswer]] = []
                original_submit = execution.submit

                async def observe_submit(
                    command: ManagementRequest, answer: GateAnswer
                ) -> ExecutionProgress:
                    submitted_management.append((command, answer))
                    return await original_submit(command, answer)

                monkeypatch.setattr(execution, "submit", observe_submit)
                observed = owner._hub.view.symbol(entry.symbol)
                assert observed is not None
                assert observed.mark is not None
                facts = ManageFacts(
                    now_ns=exchange_clock.corrected_utc_ns(),
                    mark=observed.mark.mark,
                    atr=Decimal(100),
                    spread=Decimal("0.0001"),
                    cost_rt=Decimal("0.0012"),
                    bar_closed=False,
                    invalidation=(
                        InvalidationReading(truth=Truth.TRUE, evidence=EvidenceKind.DATA),
                    ),
                    funding=None,
                    session_close_ns=None,
                    session_close_weekend=False,
                    btc_shock_down=False,
                    cluster_longs=1,
                    cluster_cap_drift=False,
                    liquidation=None,
                    entry_working=False,
                )
                # Only the original invalidation predicate/quiet ancillary
                # facts are scripted DATA. PositionManager makes the command.
                event = ManagementEvent(
                    trade_ref=trade.trade_ref,
                    sequence=opened.event_sequence + 1,
                    event_ref="p11-scripted-invalidation",
                    kind=EventKind.POSITION_UPDATED,
                    expected_state_ver=opened.state.state_ver,
                    facts=facts,
                    availability=opened.availability,
                )
                handle_deadline = core_clock.monotonic_ns() + duration
                if read_shutdown_probe is not None:
                    try:
                        await _actual_read_shutdown_with_waiting_management_child(
                            owner,
                            protection,
                            manager,
                            event,
                            horizon,
                            handle_deadline,
                            monkeypatch,
                            probe=read_shutdown_probe,
                        )
                    except Exception as error:
                        await _actual_management_risk_note(
                            error,
                            manager,
                            recorded_risk,
                            owner._repository,
                            trade.trade_ref,
                            handle_deadline,
                        )
                        raise
                    return
                if guard_interleaving:
                    await _guard_during_actual_second_paper_capture(
                        owner, protection, manager, event, horizon, handle_deadline, monkeypatch
                    )
                    return
                if after_claim:
                    await _guard_after_actual_paper_claim(
                        owner,
                        protection,
                        manager,
                        execution,
                        event=event,
                        horizon=horizon,
                        deadline_ns=handle_deadline,
                        monkeypatch=monkeypatch,
                        cancel_observer=cancel_observer,
                    )
                    return
                try:
                    finished = await manager.handle(
                        event,
                        journal_deadline_ns=handle_deadline,
                        operation_horizon=horizon,
                    )
                except Exception as error:
                    await _actual_management_risk_note(
                        error,
                        manager,
                        recorded_risk,
                        owner._repository,
                        trade.trade_ref,
                        handle_deadline,
                    )
                    raise
                (command, original_answer) = submitted_management[0]
                if not finished.closed:
                    assert len(finished.pending) == 1
                    assert finished.pending[0].state is DispatchState.ACKNOWLEDGED
                    assert finished.pending[0].cumulative_filled == 0
                    # Native accept preserves the real configured exchange latency.
                    # Its next genuine market frame, not an ACK, supplies fills.
                    await _wait_original_market_after_ack(
                        owner, monkeypatch, symbol=entry.symbol, deadline_ns=handle_deadline
                    )
                    finished = await manager.recover(
                        trade.trade_ref, journal_deadline_ns=handle_deadline
                    )
                persisted = await manager.snapshot_async(
                    trade.trade_ref, journal_deadline_ns=core_clock.monotonic_ns() + duration
                )
                assert type(command) is ManagementRequest
                assert finished == persisted
                assert persisted.closed
                assert persisted.remaining_quantity == 0
                assert not persisted.pending
                assert command.intent.intent_id in persisted.completed_ids
                assert command.operation_horizon == horizon
                assert command.parent_decision_id == decision_id
                assert command.step.action is ManageAction.CLOSE
                assert command.step.reason is ManageReason.PLAN_INVALIDATED
                assert command.created_ns >= facts.now_ns
                assert not manager._manager._attempts
                assert not journal_owner.uncollected
                receipt = owner._repository.lookup(EvaluationRequest(command.intent))
                assert receipt is not None, "actual management Risk FULL receipt is required"
                assert receipt.answer == original_answer
                while True:
                    following = owner._repository.lookup(
                        RecheckRequest(command.intent, receipt.records[-1].record_hash)
                    )
                    if following is None:
                        break
                    receipt = following
                answer = receipt.answer
                check = receipt.records[-1]
                assert isinstance(check, RiskCheckRecord)
                check.verify()
                assert receipt.request_content == canonical_bytes(plain_object(command.intent))
                assert canonical_bytes(check.intent) == receipt.request_content
                assert canonical_bytes(check.verdict) == canonical_bytes(answer.verdict.to_record())
                assert answer.verdict.decision is VerdictDecision.APPROVED, answer.verdict
                assert answer.verdict.intent_id == command.intent.intent_id
                assert command.step.quantity is not None
                key = DispatchKey(command.intent.intent_id, DispatchPurpose.MANAGEMENT_CLOSE, 0, 0)
                record = protection._owner.records.record(key)
                assert record is not None
                assert record.origin is GateOrigin.SYSTEM
                assert record.key.purpose is DispatchPurpose.MANAGEMENT_CLOSE
                assert record.safety_exit is False
                assert protection._owner.records.dispatch_state(key) == "OUTCOME"
                native_origin = await _actual_management_tx1(owner, record)
                assert native_origin.management_command == command
                assert native_origin.management_risk_check == check
                assert native_origin.core_record_ref is not None
                assert native_origin.core_record_revision == 1
                assert native_origin.core_record_sha256 is not None
                with capfd.disabled():
                    print(  # noqa: T201 -- Actual committed source/Core/Risk identities and completed native effect.
                        "P11-NORMAL-MANAGEMENT-EFFECT "
                        + json.dumps(
                            {
                                "intent_id": command.intent.intent_id,
                                "trade_ref": command.intent.trade_ref,
                                "risk_check_hash": check.record_hash,
                                "core_record_ref": native_origin.core_record_ref,
                                "core_record_sha256": native_origin.core_record_sha256,
                                "core_final_revision": persisted.revision,
                                "decision": answer.verdict.decision.value,
                                "effect": answer.verdict.effect.value,
                                "dispatch_state": protection._owner.records.dispatch_state(key),
                                "closed": persisted.closed,
                            },
                            sort_keys=True,
                        )
                    )

    asyncio.run(scenario())


def test_original_ai_primary_reaches_ordinary_management_writer(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: market_peer._CrossingPeer,
    capfd: pytest.CaptureFixture[str],
) -> None:
    _run_original_ai_management(tmp_path, monkeypatch, crossing_peer, capfd)


def test_actual_guard_during_second_paper_capture_holds_ordinary_management(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: market_peer._CrossingPeer,
    capfd: pytest.CaptureFixture[str],
) -> None:
    """Consumer race over actual Core FULL; Guard availability is scripted DATA.

    This candidate has no production observe_guard caller. This proves neither
    a native Guard producer binding nor whole-phase acceptance.
    """
    _run_original_ai_management(
        tmp_path, monkeypatch, crossing_peer, capfd, guard_interleaving=True
    )


@pytest.mark.parametrize("cancel_observer", [False, True])
def test_actual_claim_retains_late_full_after_guard_and_observer_cancel(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: market_peer._CrossingPeer,
    capfd: pytest.CaptureFixture[str],
    cancel_observer: bool,
) -> None:
    _run_original_ai_management(
        tmp_path,
        monkeypatch,
        crossing_peer,
        capfd,
        after_claim=True,
        cancel_observer=cancel_observer,
    )


def _retirement_leaves(error: BaseException) -> Iterator[BaseException]:
    if isinstance(error, BaseExceptionGroup):
        for child in error.exceptions:
            yield from _retirement_leaves(child)
    else:
        yield error


def test_actual_reaped_read_retires_before_runtime_joins_waiting_management_child(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: market_peer._CrossingPeer,
    capfd: pytest.CaptureFixture[str],
) -> None:
    """Native shutdown keeps B's actual error/debt; it must retire reaped READ A first."""
    probe: list[dict[str, object]] = []
    with pytest.raises((InvalidCommit, BaseExceptionGroup)) as caught:
        _run_original_ai_management(
            tmp_path, monkeypatch, crossing_peer, capfd, read_shutdown_probe=probe
        )
    if not probe:
        raise caught.value  # Preserve any real pre-target Risk/receipt/Source failure.
    assert len(probe) == 1
    facts = probe[0]
    with capfd.disabled():
        print("P11-READ-MANAGEMENT-SHUTDOWN " + json.dumps(facts, sort_keys=True))  # noqa: T201 -- Actual lifecycle flags and public original errors, never supplied authority.
    assert facts["publisher_pool_reaped"] is True
    assert facts["child_owned"] is True
    assert facts["child_done"] is False
    assert facts["financial_parent_owned"] is True
    assert facts["original_horizon"] is True
    assert facts["read_registered"] is False
    assert facts["read_return_registered"] is False
    assert facts["child_error_type"] == "InvalidCommit"
    assert facts["child_error"] == "PAPER_PROTECTION_ORIGINAL_STAGE_CHANGED"
    assert any(
        isinstance(error, InvalidCommit)
        and str(error) == "PAPER_PROTECTION_PHYSICAL_RETIREMENT_DEBT"
        for error in _retirement_leaves(caught.value)
    )
    assert all(
        (
            isinstance(error, InvalidCommit)
            and str(error)
            in {
                "PAPER_PROTECTION_PHYSICAL_RETIREMENT_DEBT",
                "PAPER_PROTECTION_ORIGINAL_STAGE_CHANGED",
            }
        )
        or (isinstance(error, RuntimeError) and str(error) == "PAPER_RUNTIME_LIFETIME_CHANGED")
        for error in _retirement_leaves(caught.value)
    ), caught.value
