"""Real delayed-fill protection, with bounded first-cause forwarding during repair."""

from __future__ import annotations

import asyncio
import json
import traceback
from typing import TYPE_CHECKING, Any

import pytest

from tests.unit.service import test_native_paper_market_delivery as delivery
from trader.execution import protection as protection_module
from trader.execution.guard import Guard
from trader.risk.memory_store import InvalidCommit
from trader.sys.service import paper_protection_records as records_module
from trader.sys.service import paper_protection_source as source_module
from trader_domain.canonical_json import loads_strict
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_plan import plan_protection
from trader_domain.outcomes import OutcomeClass
from trader_domain.venue_models import AlgoRequest, OrderRequest

if TYPE_CHECKING:
    from collections.abc import Iterator

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.store.repos.paper_protection import PaperProtectionOrigin

initial_inputs = delivery.initial_inputs
crossing_peer = delivery.crossing_peer
__all__ = ["crossing_peer", "initial_inputs"]


def _error(error: BaseException) -> dict[str, object]:
    return {
        "type": type(error).__name__,
        "message": str(error),
        "trace": [
            {"path": frame.filename, "line": frame.lineno, "name": frame.name}
            for frame in traceback.extract_tb(error.__traceback__)[-10:]
        ],
    }


@pytest.fixture
def protection_cause(  # noqa: C901, PLR0915 -- One bounded temporary install/teardown; all original returns/exceptions forwarded unchanged.
    monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> Iterator[list[dict[str, Any]]]:
    rows: list[dict[str, Any]] = []
    plan = plan_protection
    place = protection_module.ProtectionDesk._place_stop_once
    run_job = Guard._run
    run_due = Guard.run_due
    submit = source_module.submit_protection
    now = protection_module.ProtectionDesk._now
    active_place: dict[int, dict[str, Any]] = {}
    overflow = 0

    def append(row: dict[str, Any]) -> None:
        nonlocal overflow
        if len(rows) < 16:
            rows.append(row)
        else:
            overflow += 1

    def observed_now(desk: Any) -> int:
        value = now(desk)
        row = active_place.get(id(desk))
        if row is not None:
            row.setdefault("actual_first_now_ns", value)
        return value

    def observed_plan(context: Any, fills: Any, capabilities: Any) -> Any:
        result = plan(context, fills, capabilities)
        # Hold the existing immutable planning DATA; decompose only after the horizon.
        append({"kind": "plan", "context": context, "result": result})
        return result

    async def observed_place(desk: Any, cover: Any) -> None:
        row: dict[str, Any] = {
            "kind": "place",
            "deadline_ns": cover.deadline_mono_ns,
            "first_fill_ns": cover.trade.first_fill_mono_ns,
            "attempt": cover.attempt,
        }
        append(row)
        previous = active_place.get(id(desk))
        active_place[id(desk)] = row
        try:
            await place(desk, cover)
        except BaseException as error:
            row["original_exception"] = error
            raise
        finally:
            row.update(
                status=cover.status,
                incidents=tuple(cover.incidents),
                alarms=tuple(cover.alarms),
            )
            if previous is None:
                del active_place[id(desk)]
            else:
                active_place[id(desk)] = previous

    async def observed_job(guard: Any, job: Any) -> Any:
        try:
            return await run_job(guard, job)
        except BaseException as error:
            append({"kind": "guard_exception", "original_exception": error})
            raise

    async def observed_due(guard: Any) -> Any:
        results = await run_due(guard)
        append({"kind": "guard_results", "results": results})
        return results

    async def observed_submit(
        source: Any, venue: Any, token: Any, request: Any, **kwargs: Any
    ) -> Any:
        task = asyncio.current_task()
        binding = source_module._BINDINGS.get(source, {}).get(venue.scope)
        stage = None if binding is None or task is None else binding.stages.get(task)
        row: dict[str, Any] = {
            "kind": "submit",
            "purpose": request.dispatch_key.purpose,
            "deadline_ns": kwargs["deadline_ns"],
            "_stage": stage,
            "_task": task,
            "_token_key": token.key,
            "_request_key": request.dispatch_key,
            "_request": request,
        }
        if binding is not None:
            runtime = binding.owners.binding
            row.update(
                economic_operations=len(binding.economic.operations),
                economic_issued=len(binding.economic.issued),
                economic_failures=len(binding.economic.failures),
                operating_pending=len(runtime.operating_pending),
                operating_cuts=len(runtime.operating_cuts),
            )
        if stage is not None:
            row.update(
                stage_deadline_ns=stage.deadline_ns,
                _stage_caller=stage.caller,
                _stage_request=stage.request,
                # Retain installed DATA only; strict read/negative controls run after the horizon.
                _machine=stage.binding.records._owner.repository._machine_snapshot,
                _origin=stage.origin,
                stage_revoked=stage.revoked,
            )
        append(row)
        try:
            result = await submit(source, venue, token, request, **kwargs)
        except BaseException as error:
            row["original_exception"] = error
            if binding is not None:
                row["at_error"] = {
                    "economic_operations": len(binding.economic.operations),
                    "economic_issued": len(binding.economic.issued),
                    "economic_failures": len(binding.economic.failures),
                    "operating_pending": len(binding.owners.binding.operating_pending),
                    "operating_cuts": len(binding.owners.binding.operating_cuts),
                }
            raise
        else:
            row["_result"] = result
            return result

    monkeypatch.setattr(protection_module, "plan_protection", observed_plan)
    monkeypatch.setattr(protection_module.ProtectionDesk, "_place_stop_once", observed_place)
    monkeypatch.setattr(protection_module.ProtectionDesk, "_now", observed_now)
    monkeypatch.setattr(Guard, "_run", observed_job)
    monkeypatch.setattr(Guard, "run_due", observed_due)
    monkeypatch.setattr(source_module, "submit_protection", observed_submit)
    yield rows
    report = []
    for captured in rows:
        row = dict(captured)
        error = row.pop("original_exception", None)
        if error is not None:
            row["exception"] = _error(error)
        if row["kind"] == "place":
            row["status"] = row["status"].value
            row["alarms"] = [code.value for code in row["alarms"]]
        elif row["kind"] == "plan":
            context, result = row.pop("context"), row.pop("result")
            row.update(
                result_kind=type(result).__name__,
                refusal_code=getattr(getattr(result, "code", None), "value", None),
                now_ns=context.now_mono_ns,
                position_observed_ns=context.position_observed_mono_ns,
                max_position_age_ns=context.max_position_age_ns,
                first_fill_ns=context.trade.first_fill_mono_ns,
                protection_deadline_ns=context.trade.protection_deadline_mono_ns,
                signed_quantity=str(context.position.signed_quantity),
                mark_price=str(context.position.mark_price),
                liquidation_price=str(context.position.liquidation_price),
                reference_price=str(context.trade.reference_price),
                stop=repr(context.trade.stop),
            )
        elif row["kind"] == "submit":
            stage = row.pop("_stage")
            task = row.pop("_task")
            request = row.pop("_request")
            result = row.pop("_result", None)
            row["returned_outcome"] = None if result is None else result.outcome.outcome_class.value
            row["purpose"] = row["purpose"].value
            row["stage_present"] = stage is not None
            row["token_key_matches"] = row.pop("_token_key") == row.pop("_request_key")
            if stage is not None:
                row["caller_matches"] = task is row.pop("_stage_caller")
                row["request_matches"] = request is row.pop("_stage_request")
                machine = row.pop("_machine")
                row.pop("_origin")
                row["durable_row_state"] = (
                    None
                    if machine is None
                    else dict(machine.dispatch_states).get(request.dispatch_key)
                )
        elif row["kind"] == "guard_results":
            row["results"] = [
                {
                    "kind": result.job.kind.value,
                    "status": None if result.status is None else result.status.value,
                    "code": None if result.code is None else result.code.value,
                    "error": result.error,
                }
                for result in row["results"]
            ]
        report.append(row)
    with capfd.disabled():
        print(  # noqa: T201 -- Buffered original results/flags, decomposed only after the real horizon.
            "FILL-PROTECTION-FIRST-CAUSE "
            + json.dumps({"events": report, "overflow": overflow}, sort_keys=True)
        )


def _wrong_money_request(
    request: AlgoRequest | OrderRequest, origin: PaperProtectionOrigin
) -> AlgoRequest | OrderRequest:
    data = request.model_dump(mode="python")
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


def test_delayed_fill_reaches_durable_cover_or_flat(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: delivery._CrossingPeer,
    protection_cause: list[dict[str, Any]],
) -> None:
    # Reuse the exact genuine ENTRY/peer crossing/FULL/debt assertions, with no fake state.
    delivery.test_delayed_primary_fill_is_observed_and_protected_before_market_ack(
        initial_inputs, monkeypatch, crossing_peer
    )
    _assert_durable_reducing_bindings(protection_cause)
