"""Original Store/IntentIntake/ExecEngine composition; synthetic refusal/paired-port seams only.

These negative controls grant no HUMAN session, LIVE or exchange-account acceptance. They prove
that the handler retains actual claims/results and calls the original intake before execution.
The approved order/native acceptance stays with the complete integrated production composition.
"""

import asyncio
import json
from collections.abc import Iterator
from pathlib import Path
from typing import NoReturn

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.e11_support import AnsweringGate, Vacant
from tests.unit.execution.test_engine import DEADLINE, Rig, engine_rig
from tests.unit.manual.test_manual_order import _context, _form
from tests.unit.manual.test_manual_repository import (
    MAX_PER_MIN,
    actor,
    mapped,
)
from tests.unit.manual.test_manual_repository import (
    manual_schema as manual_schema,  # noqa: PLC0414 -- Explicit pytest fixture registration.
)
from tests.unit.risk.input_support import make_spec
from tests.unit.risk.support import make_limits, make_verdict, verdict_fields
from trader.admin.api.manual_orders import ManualOrdersApi
from trader.execution.intake import IntentIntake
from trader.execution.manual import (
    ManualAccessRefusedError,
    ManualExecutionRuntime,
    ManualInputSnapshot,
    ManualSubmission,
)
from trader.store.repos.manual_requests import (
    ManualRequestActor,
    ManualRequestRepository,
    ManualRequestState,
)
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import decimal_text
from trader_domain.manual_order import FormRefusal, ManualOrderForm, map_form_to_intent
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import TradeIntent
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import UNSEALED
from trader_domain.risk_verdict import ApprovedOrderIntent, RiskVerdict


@pytest.fixture
def original_rig(tmp_path: Path, manual_schema: None) -> Iterator[Rig]:
    del manual_schema
    with engine_rig(tmp_path) as rig:
        yield rig


class SyntheticAccess:
    """Unit-only server seam; no actual paired/security acceptance is represented."""

    def __init__(
        self, verb: str = "orders.manual.submit", form: ManualOrderForm | None = None
    ) -> None:
        self.active = True
        self.verb = verb
        self.form = form

    def current(self) -> ManualRequestActor:
        if not self.active:
            raise ManualAccessRefusedError("SYNTHETIC_REQUEST_REVOKED")
        return actor(self.form, verb=self.verb)


class Source:
    def __init__(self, revoke: SyntheticAccess | None = None) -> None:
        self.calls = 0
        self.revoke = revoke

    async def capture(self, form: ManualOrderForm, *, deadline_ns: int) -> ManualInputSnapshot:
        del form, deadline_ns
        self.calls += 1
        if self.revoke is not None:
            self.revoke.active = False
        return ManualInputSnapshot(make_spec(), make_limits(), _context())


class RejectingRisk:
    """Real GateAnswer schema, rejecting absent brain health; never an executable approval."""

    def __init__(self, hold: asyncio.Event | None = None) -> None:
        self.evaluations = 0
        self.previews = 0
        self.entered = asyncio.Event()
        self.hold = hold

    @staticmethod
    def answer(intent: TradeIntent, *, dry_run: bool) -> GateAnswer:
        fields = verdict_fields(intent_id=intent.intent_id, book=intent.book, venue=intent.venue)
        fields.update(
            decision="REJECTED",
            reason_codes=(RiskCode.AI_UNAVAILABLE,),
            binding_constraint=None,
            approved_quantity=None,
            approved_notional_usd=None,
            approved_notional_fraction=None,
            effective_leverage=None,
            margin_type=None,
            margin_asset=None,
            valid_until_utc_ns=None,
            reservation_id=None,
            utilization=(),
            dry_run=dry_run,
        )
        return GateAnswer(verdict=RiskVerdict.model_validate(fields), approval=None)

    async def evaluate(self, intent: TradeIntent) -> GateAnswer:
        self.evaluations += 1
        self.entered.set()
        if self.hold is not None:
            await self.hold.wait()
        return self.answer(intent, dry_run=False)

    async def dry_run(self, intent: TradeIntent) -> GateAnswer:
        self.previews += 1
        return self.answer(intent, dry_run=True)

    async def recheck(self, intent: TradeIntent, prior: GateAnswer) -> GateAnswer:
        del prior
        return self.answer(intent, dry_run=False)

    async def feasibility(self, intent: TradeIntent) -> NoReturn:
        del intent
        raise AssertionError("manual handler never calls feasibility")


def runtime(rig: Rig, risk: RejectingRisk, source: Source | None = None) -> ManualExecutionRuntime:
    intake = IntentIntake(risk)
    return ManualExecutionRuntime(
        ManualRequestRepository(rig.runtime.core_writer, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
        source=Source() if source is None else source,
        risk=risk,
        intake=intake,
        engine=rig.engine(intake=intake),
        occupancy=Vacant(),
        max_per_min=MAX_PER_MIN,
    )


def deadline(rig: Rig) -> int:
    return rig.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


@pytest.mark.asyncio
async def test_double_post_uses_one_original_intake_and_retains_the_real_refusal(
    original_rig: Rig,
) -> None:
    risk = RejectingRisk()
    owner = runtime(original_rig, risk)
    api = ManualOrdersApi(owner)
    body = json.dumps(_form()).encode("utf-8")
    first, second = await asyncio.gather(
        api.handle(
            "orders.manual.submit", body, SyntheticAccess(), deadline_ns=deadline(original_rig)
        ),
        api.handle(
            "orders.manual.submit", body, SyntheticAccess(), deadline_ns=deadline(original_rig)
        ),
    )
    assert isinstance(first, ManualSubmission)
    assert isinstance(second, ManualSubmission)
    assert sum(not result.replayed for result in (first, second)) == 1
    assert risk.evaluations == 1
    replay = await api.handle(
        "orders.manual.submit", body, SyntheticAccess(), deadline_ns=deadline(original_rig)
    )
    assert isinstance(replay, ManualSubmission)
    assert replay.replayed is True
    result = loads_strict(replay.public_result())
    assert isinstance(result, dict)
    assert result["status"] == "REFUSED"
    assert result["code"] == RiskCode.AI_UNAVAILABLE.value
    assert original_rig.runtime.core_writer.call(
        lambda writer: writer.query("SELECT COUNT(*) FROM dispatch")
    ) == [(0,)]


@pytest.mark.asyncio
async def test_preview_uses_original_dry_run_without_claiming_request(original_rig: Rig) -> None:
    risk = RejectingRisk()
    owner = runtime(original_rig, risk)
    result = await owner.preview(
        ManualOrderForm.model_validate(_form()),
        SyntheticAccess("orders.manual.preview"),
        deadline_ns=deadline(original_rig),
    )
    assert isinstance(result, GateAnswer)
    assert result.verdict.dry_run is True
    assert result.approval is None
    assert risk.previews == 1
    assert risk.evaluations == 0
    assert original_rig.runtime.core_writer.call(
        lambda writer: writer.query("SELECT COUNT(*) FROM manual_request")
    ) == [(0,)]


@pytest.mark.asyncio
async def test_revoked_source_wait_never_claims_or_evaluates(original_rig: Rig) -> None:
    access = SyntheticAccess()
    risk = RejectingRisk()
    owner = runtime(original_rig, risk, Source(revoke=access))
    with pytest.raises(ManualAccessRefusedError, match="SYNTHETIC_REQUEST_REVOKED"):
        await owner.submit(
            ManualOrderForm.model_validate(_form()), access, deadline_ns=deadline(original_rig)
        )
    assert risk.evaluations == 0
    assert original_rig.runtime.core_writer.call(
        lambda writer: writer.query("SELECT COUNT(*) FROM manual_request")
    ) == [(0,)]


@pytest.mark.asyncio
async def test_cancelled_actual_intake_wait_retains_unknown_and_does_not_reexecute(
    original_rig: Rig,
) -> None:
    risk = RejectingRisk(asyncio.Event())
    owner = runtime(original_rig, risk)
    form = ManualOrderForm.model_validate(_form())
    task = asyncio.create_task(
        owner.submit(form, SyntheticAccess(), deadline_ns=deadline(original_rig))
    )
    async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
        await risk.entered.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    record = await owner.repository.lookup(form, actor=actor(form))
    assert record is not None
    assert record.state is ManualRequestState.UNKNOWN
    assert record.result is not None
    replay = await owner.submit(form, SyntheticAccess(), deadline_ns=deadline(original_rig))
    assert isinstance(replay, ManualSubmission)
    assert replay.replayed is True
    assert risk.evaluations == 1


@pytest.mark.asyncio
async def test_started_original_request_is_not_rebound_or_resubmitted(original_rig: Rig) -> None:
    risk = RejectingRisk()
    source = Source()
    owner = runtime(original_rig, risk, source)
    form = ManualOrderForm.model_validate(_form())
    await owner.repository.claim(
        form,
        _context(),
        mapped(form),
        actor=actor(form),
        deadline_ns=deadline(original_rig),
        max_per_min=MAX_PER_MIN,
    )
    replay = await owner.submit(form, SyntheticAccess(), deadline_ns=deadline(original_rig))
    assert isinstance(replay, ManualSubmission)
    assert replay.replayed is True
    assert source.calls == 0
    assert risk.evaluations == 0
    projected = loads_strict(replay.public_result())
    assert isinstance(projected, dict)
    assert projected["status"] == "UNKNOWN_OUTCOME"


@pytest.mark.asyncio
async def test_closed_verb_body_binding_rejects_a_submit_disguised_as_close(
    original_rig: Rig,
) -> None:
    risk = RejectingRisk()
    result = await ManualOrdersApi(runtime(original_rig, risk)).handle(
        "orders.manual.close",
        json.dumps(_form()).encode("utf-8"),
        SyntheticAccess("orders.manual.close"),
        deadline_ns=deadline(original_rig),
    )
    assert isinstance(result, FormRefusal)
    assert risk.evaluations == 0


@pytest.mark.asyncio
async def test_positive_original_engine_fixture_commits_and_hands_off_only_once(
    original_rig: Rig,
) -> None:
    """Actual Core journal/ExecEngine/face, synthetic native risk/gate as in E11's own factory.

    The original factory has no committed OMS order snapshot: the truthful result is UNKNOWN,
    never an invented ACK/FILL. This is keyless component evidence, not HUMAN/LIVE acceptance.
    """
    template = original_rig.approved
    assert template.entry_price is not None
    form = ManualOrderForm.model_validate(
        _form(
            price=decimal_text(template.entry_price),
            time_in_force=template.time_in_force,
            sizing=original_rig.intent.sizing,
            protection={
                "stop": {
                    "trigger_price": decimal_text(template.stop.trigger_price),
                    "working_type": "MARK_PRICE",
                },
                "take_profits": [],
                "trailing": None,
            },
        )
    )
    context = _context(strategy_version_id=original_rig.intent.strategy_version_id)
    mapping = map_form_to_intent(form, make_spec(), make_limits(), context=context)
    assert not isinstance(mapping, FormRefusal)
    verdict = make_verdict(intent_id=mapping.intent.intent_id, book=mapping.intent.book)
    approved = ApprovedOrderIntent.model_validate(
        {
            **template.model_dump(),
            "intent_id": mapping.intent.intent_id,
            "verdict_hash": verdict.verdict_hash,
            "approval_hash": UNSEALED,
        }
    ).sealed()
    answer = GateAnswer(verdict=verdict, approval=approved)
    risk = AnsweringGate({mapping.intent.intent_id: answer})
    intake = IntentIntake(risk)
    original_rig.admission.approved = approved

    class OriginalInputs:
        async def capture(
            self, request: ManualOrderForm, *, deadline_ns: int
        ) -> ManualInputSnapshot:
            assert request == form
            assert deadline_ns == DEADLINE
            return ManualInputSnapshot(make_spec(), make_limits(), context)

    owner = ManualExecutionRuntime(
        ManualRequestRepository(
            original_rig.runtime.core_writer, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        ),
        source=OriginalInputs(),
        risk=risk,
        intake=intake,
        engine=original_rig.engine(intake=intake),
        occupancy=Vacant(),
        max_per_min=MAX_PER_MIN,
    )
    first, second = await asyncio.gather(
        owner.submit(form, SyntheticAccess(form=form), deadline_ns=DEADLINE),
        owner.submit(form, SyntheticAccess(form=form), deadline_ns=DEADLINE),
    )
    assert isinstance(first, ManualSubmission)
    assert isinstance(second, ManualSubmission)
    assert len(original_rig.gate.calls) == 1
    assert original_rig.admission.admits == 1
    assert len(original_rig.admission.committed) == 1
    assert risk.evaluated == [mapping.intent.intent_id]
    assert risk.rechecked == [mapping.intent.intent_id]
    replay = await owner.submit(form, SyntheticAccess(form=form), deadline_ns=DEADLINE)
    assert isinstance(replay, ManualSubmission)
    result = loads_strict(replay.public_result())
    assert isinstance(result, dict)
    assert result["status"] == "UNKNOWN_OUTCOME"
    assert result["client_id"] is not None
    assert len(original_rig.gate.calls) == 1
