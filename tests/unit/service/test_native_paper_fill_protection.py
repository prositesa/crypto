"""Real delayed-fill normal protection and durable reducing-wire assertions."""

from __future__ import annotations

import asyncio
import json
from contextlib import suppress
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from tests.unit.service import test_native_paper_market_delivery as delivery
from tests.unit.service import test_native_paper_primary_effect_receiver as diagnostics
from trader.config.keys import PROTECT_VERIFY_DEADLINE_MS
from trader.execution import protection as protection_module
from trader.execution.guard import Guard
from trader.risk.memory_store import InvalidCommit
from trader.store.repos import paper_protection as protection_journal
from trader.sys.service import paper_protection_records as records_module
from trader.sys.service import paper_protection_source as source_module
from trader_domain import financial_job_scope as financial_scope
from trader_domain import paper_protection as plan_codec
from trader_domain.canonical_json import loads_strict
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_plan import ProtectionPlan, plan_protection
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_money import LiquidationStatus
from trader_domain.venue_models import AlgoRequest, OrderRequest

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.execution.guard import GuardJob, GuardResult
    from trader.store.connection import WriterConnection
    from trader.store.repos.events import OutboxEvent
    from trader.store.repos.paper import PaperRepository
    from trader.store.repos.paper_protection import PaperProtectionOrigin
    from trader.store.repos.paper_risk import PaperRiskPublication

initial_inputs = delivery.initial_inputs
crossing_peer = delivery.crossing_peer
__all__ = ["crossing_peer", "initial_inputs"]
PROTECTION_VERIFY_MS = 35_000


def _retain_guard_failure(rows: list[dict[str, Any]], error: Exception) -> None:
    """Existing finite failure projection, with only fixed physical-budget notes."""
    current = error.__traceback__
    try:
        frames: list[dict[str, object]] = []
        cover_facts: dict[str, object] | None = None
        for _ in range(30):
            if current is None:
                break
            code = current.tb_frame.f_code
            if cover_facts is None and code.co_name == "_checkpoint":
                cover = current.tb_frame.f_locals.get("cover")
                if isinstance(cover, protection_module.Cover):
                    cover_facts = {
                        "status": cover.status.value,
                        "depth": cover.depth,
                        "trade_state": cover.trade.state.value,
                        "first_fill_mono_ns": cover.trade.first_fill_mono_ns,
                        "verified_mono_ns": cover.trade.protection_verified_mono_ns,
                        "trade_deadline_mono_ns": cover.trade.protection_deadline_mono_ns,
                        "cover_deadline_mono_ns": cover.deadline_mono_ns,
                        "entry_to_stop_window_ns": cover.trade.entry_to_stop_window_ns,
                    }
            frames.append(
                {
                    "file": Path(code.co_filename).name,
                    "line": current.tb_lineno,
                    "function": code.co_name,
                }
            )
            current = current.tb_next
        rows.append(
            {
                "kind": "original_failed_call",
                "phase": "guard.run",
                "exception_type": type(error).__name__,
                "frames": frames,
                "cover_at_exception_unwind": cover_facts,
                "physical_read_notes": [
                    note[:192]
                    for note in getattr(error, "__notes__", ())[:2]
                    if note.startswith("PAPER_PROTECTION_READ_BUDGET ")
                ],
            }
        )
    except BaseException:  # noqa: BLE001 -- Observer failure cannot replace the original Guard exception.
        return
    finally:
        del current


def _protection_failure_note(error: Exception, rows: list[dict[str, Any]]) -> None:
    """Failure-only output from already captured fixture DATA, using existing observer fields."""
    try:
        failures = [row for row in rows if row["kind"] == "original_failed_call"][:1]
        observed: list[dict[str, object]] = []
        for row in rows[:12]:
            if row["kind"] == "result":
                observed.append(row)
            elif row["kind"] == "plan":
                observed.append({"kind": "plan", "result_type": type(row["result"]).__name__})
            elif row["kind"] == "submit":
                result = row.get("_result")
                outcome = None if result is None else result.outcome
                rule = None if outcome is None else outcome.rule
                observed.append(
                    {
                        "kind": "submit",
                        "purpose": row["purpose"].value,
                        "venue_outcome_class": None
                        if outcome is None
                        else outcome.outcome_class.value,
                        "venue_fixed_classification": rule
                        if rule
                        in (
                            "write:indeterminate:paper:committed_reply_lost",
                            "dispatch:unclassified_write_failure",
                        )
                        else "UNRECORDED",
                    }
                )
        error.add_note(
            "ORIGINAL_PROTECTION_CAUSE "
            + json.dumps(
                {"first_guard_failure": failures, "rows": observed, "row_cap": 12}, sort_keys=True
            )
        )
    except BaseException:  # noqa: BLE001 -- Classification must preserve the original outward failure.
        return


@pytest.fixture
def protection_cause(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Retain only the real plan and submit DATA used by the assertions below."""
    rows: list[dict[str, Any]] = []
    plan = plan_protection
    submit = source_module.submit_protection
    payload = source_module.outcome_payload
    guard = Guard._run

    async def captured_guard(owner: Guard, job: GuardJob) -> GuardResult:
        try:
            result = await guard(owner, job)
        except Exception as error:
            _retain_guard_failure(rows, error)
            raise
        # Observer failure cannot replace the original Guard result.
        with suppress(BaseException):
            rows.append(
                {
                    "kind": "result",
                    "job": job.kind.value,
                    "status": None if result.status is None else result.status.value,
                    "error_present": result.error is not None,
                }
            )
        return result

    def captured_payload(records: Any, proof: Any, *, deadline_ns: int) -> str:
        # An actual retained FULL cannot authorize recording beyond that request's
        # own deadline; the real captured report budget still records its truth.
        expired = records_module._cleanup_owned(records).clock.monotonic_ns()
        with pytest.raises(InvalidCommit) as refusal_1:
            payload(records, proof, deadline_ns=expired)
        assert refusal_1.value.args == ("PAPER_PROTECTION_STAGE_HORIZON_EXPIRED",)
        return payload(records, proof, deadline_ns=deadline_ns)

    def captured_plan(context: Any, fills: Any, capabilities: Any) -> Any:
        result = plan(context, fills, capabilities)
        rows.append({"kind": "plan", "context": context, "result": result})
        return result

    async def captured_submit(
        source: Any, venue: Any, token: Any, request: Any, **kwargs: Any
    ) -> Any:
        task = asyncio.current_task()
        binding = source_module._BINDINGS.get(source, {}).get(venue.scope)
        stage = None if binding is None or task is None else binding.stages.get(task)
        row: dict[str, Any] = {
            "kind": "submit",
            "purpose": request.dispatch_key.purpose,
            "_request": request,
        }
        if stage is not None:
            row.update(
                _machine=stage.binding.records._owner.repository._machine_snapshot,
                _origin=stage.origin,
            )
        rows.append(row)
        result = await submit(source, venue, token, request, **kwargs)
        row["_result"] = result
        return result

    monkeypatch.setattr(protection_module, "plan_protection", captured_plan)
    monkeypatch.setattr(source_module, "submit_protection", captured_submit)
    monkeypatch.setattr(source_module, "outcome_payload", captured_payload)
    monkeypatch.setattr(Guard, "_run", captured_guard)
    return rows


def _wrong_money_request(
    request: AlgoRequest | OrderRequest, origin: PaperProtectionOrigin
) -> AlgoRequest | OrderRequest:
    data = dict(request)
    if isinstance(request, OrderRequest):
        data["quantity"] = request.quantity + request.quantity
        return OrderRequest.model_validate(data, strict=True)
    assert request.trigger_price is not None
    data["trigger_price"] = request.trigger_price + origin.spec.tick
    return AlgoRequest.model_validate(data, strict=True)


def _assert_durable_reducing_bindings(rows: list[dict[str, Any]]) -> None:
    checked = 0
    accepted = 0
    for row in rows:
        if row["kind"] != "submit" or not isinstance(row["_request"], (AlgoRequest, OrderRequest)):
            continue
        request = row["_request"]
        machine = row["_machine"]
        origin = row["_origin"]
        assert machine is not None
        assert dict(machine.dispatch_states).get(request.dispatch_key) == "SENT"
        body = dict(machine.dispatches).get(request.dispatch_key)
        assert body is not None
        record = DispatchRecord.from_body(loads_strict(body.encode("ascii")))
        result = row.get("_result")
        accepted += int(
            result is not None and result.outcome.outcome_class is OutcomeClass.ACCEPTED
        )
        # This exact real TX2 row permits its actual request, including a rebuilt bound DTO.
        records_module.check_reducing_dispatch(record, request, origin)
        if isinstance(request, AlgoRequest):
            assert record.safety_exit is True
            # Read compatibility for original FULL rows from before EX-16's fix.
            records_module.check_reducing_dispatch(
                replace(record, safety_exit=False), request, origin
            )
        # A valid external request with different money is not the command this FULL stored.
        wrong_money = _wrong_money_request(request, origin)
        with pytest.raises(InvalidCommit, match="PAPER_PROTECTION_IMMUTABLE_WIRE_CHANGED"):
            records_module.check_reducing_dispatch(record, wrong_money, origin)
        # The opening trade's genuine PRIMARY row cannot serve as a reducing SYSTEM row.
        with pytest.raises(
            InvalidCommit, match="PAPER_PROTECTION_ORIGINAL_REDUCING_SCOPE_REQUIRED"
        ):
            records_module.check_reducing_dispatch(origin.dispatch, request, origin)
        checked += 1
    assert checked > 0
    assert accepted > 0, "the real safety write must complete its original paired economic commit"


def _assert_normal_cover(rows: list[dict[str, Any]]) -> None:
    plans = [row for row in rows if row["kind"] == "plan"]
    assert plans
    assert isinstance(plans[0]["result"], ProtectionPlan)
    assert plans[0]["context"].position.liquidation_price is None
    assert plans[0]["context"].liquidation_status is LiquidationStatus.NONE
    assert all(
        row["kind"] != "submit" or row["purpose"] is not DispatchPurpose.EMERGENCY for row in rows
    ), "this normal-cover control must not pass through an emergency flattening"
    assert any(
        row["kind"] == "submit"
        and row["purpose"] is DispatchPurpose.PROTECT_STOP
        and row.get("_result") is not None
        and row["_result"].outcome.outcome_class is OutcomeClass.ACCEPTED
        for row in rows
    )


def test_delayed_fill_reaches_durable_cover_or_flat(  # noqa: PLR0915 -- Keep the real native scenario together.
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: delivery._CrossingPeer,
    protection_cause: list[dict[str, Any]],
) -> None:
    # Count only the actual plan-field uses/builds in the original Writer jobs.
    original_fields = plan_codec.primary_plan_fields
    jobs: list[tuple[object, str, list[int]]] = []

    def counted_fields(
        text: str, build: Callable[[], plan_codec.PrimaryPlanFields]
    ) -> plan_codec.PrimaryPlanFields:
        frame = financial_scope._JOB.get()
        if frame is None:
            return original_fields(text, build)
        counts = next(
            (counts for owner, raw, counts in jobs if owner is frame and raw == text), None
        )
        if counts is None:
            counts = [0, 0]
            jobs.append((frame, text, counts))
        counts[0] += 1
        current = counts

        def counted_build() -> plan_codec.PrimaryPlanFields:
            current[1] += 1
            return build()

        return original_fields(text, counted_build)

    monkeypatch.setattr(plan_codec, "primary_plan_fields", counted_fields)
    monkeypatch.setattr(protection_journal, "primary_plan_fields", counted_fields)
    # Count actual SYSTEM origin joins inside each original same-Writer job.
    original_system = protection_journal.check_system_origin
    original_origin = protection_journal._protection_origin_at
    system_jobs: list[tuple[object, str, list[int]]] = []
    active_systems: dict[int, list[int]] = {}

    def counted_system(
        paper: PaperRepository,
        writer: WriterConnection,
        text: str,
        *,
        checkpoint: OutboxEvent | None = None,
    ) -> tuple[PaperProtectionOrigin, str]:
        frame = financial_scope._JOB.get()
        if frame is None:
            return original_system(paper, writer, text, checkpoint=checkpoint)
        counts = next(
            (counts for owner, raw, counts in system_jobs if owner is frame and raw == text),
            None,
        )
        if counts is None:
            counts = [0, 0]
            system_jobs.append((frame, text, counts))
        counts[0] += 1
        active_systems[id(frame)] = counts
        try:
            return original_system(paper, writer, text, checkpoint=checkpoint)
        finally:
            active_systems.pop(id(frame), None)

    def counted_origin(
        paper: PaperRepository,
        writer: WriterConnection,
        publication_id: str,
        event_ordinal: int,
        at: PaperRiskPublication,
        *,
        at_sequence: int | None = None,
        source_publication_id: str | None = None,
    ) -> PaperProtectionOrigin:
        frame = financial_scope._JOB.get()
        counts = None if frame is None else active_systems.get(id(frame))
        if counts is not None:
            counts[1] += 1
        return original_origin(
            paper,
            writer,
            publication_id,
            event_ordinal,
            at,
            at_sequence=at_sequence,
            source_publication_id=source_publication_id,
        )

    monkeypatch.setattr(protection_journal, "check_system_origin", counted_system)
    monkeypatch.setattr(protection_journal, "_protection_origin_at", counted_origin)
    # Reuse the exact genuine ENTRY/peer crossing/FULL/debt assertions, with no fake state.
    initial_inputs = diagnostics._functional_volatile_inputs(initial_inputs, "protection")
    assert initial_inputs[2].get(PROTECT_VERIFY_DEADLINE_MS) == PROTECTION_VERIFY_MS
    try:
        with diagnostics._functional_volatile_market(initial_inputs, monkeypatch, "protection"):
            delivery.test_delayed_primary_fill_is_observed_and_protected_before_market_ack(
                initial_inputs, monkeypatch, crossing_peer
            )
    except Exception as error:
        _protection_failure_note(error, protection_cause)
        raise
    _assert_normal_cover(protection_cause)
    _assert_durable_reducing_bindings(protection_cause)
    summary = tuple((uses, builds) for _owner, _raw, (uses, builds) in jobs)
    assert any(uses >= 3 and builds == 1 for uses, builds in summary), summary
    # Distinct original jobs must construct afresh; no extra operation is issued.
    assert all(builds >= 1 for _uses, builds in summary), summary
    assert len({id(owner) for owner, _raw, _counts in jobs}) >= 2, summary
    system_summary = tuple((uses, joins) for _owner, _raw, (uses, joins) in system_jobs)
    assert any(uses >= 2 and joins == 1 for uses, joins in system_summary), system_summary
    assert all(joins >= 1 for _uses, joins in system_summary), system_summary
    assert len({id(owner) for owner, _raw, _counts in system_jobs}) >= 2, system_summary
