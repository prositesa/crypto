"""Historical observation DATA and genuine no-fill refusal; never closure acceptance.

MODEL rows below come from the original E2/H1 calculation with explicit model
coordinates. They test only the bounded observation decoder. The real PRIMARY
case tests that historical provenance does not query the pending-effect index.
A protected-fill -> genuine V2 completion -> later checkpoint/SYSTEM/reopen
positive still requires the actual integrated producer and is not fabricated here.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.unit.service import test_native_paper_market_refresh as market_cases
from tests.unit.service.native_paper_ack_proof import assert_ack_query_full
from tests.unit.store import test_paper_primary_effect_completion as model_cases
from tests.unit.store import test_paper_protection_checkpoint as cover_cases
from trader.store.audit_db import AuditIntegrityError
from trader.store.repos import paper_protection as protection
from trader.store.repos.events import OutboxEvent
from trader.store.repos.paper_risk import PAPER_RISK_EVENT_KIND, PaperRiskRepository
from trader_domain.canonical_json import loads_strict
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.risk_records import plain_object

if TYPE_CHECKING:
    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from tests.unit.store.test_paper_primary_effect_completion import _Model
    from trader.store.connection import WriterConnection
    from trader.store.repos.paper_risk import PaperRiskEvent

model = model_cases.model
physical_writer = cover_cases.physical_writer
initial_inputs = market_cases.initial_inputs
__all__ = ["initial_inputs", "model", "physical_writer"]


def _model_row(value: PaperRiskEvent) -> OutboxEvent:
    """Explicit MODEL coordinates: this is not a committed publication or checkpoint."""
    return OutboxEvent(
        10, "f" * 64, PAPER_RISK_EVENT_KIND, plain_object(loads_strict(value.to_bytes())), 9
    )


def test_model_protect_fill_observation_decodes_without_pending_or_completion_data(
    model: _Model, physical_writer: WriterConnection
) -> None:
    """Original E2/H1 DATA only; no pending list, receipt or financial closure is supplied."""
    calculation, value = model_cases._partial(model)
    event = _model_row(value)
    observed, dispatch = protection._protection_observation_at(physical_writer, event, 10, 0)
    assert dispatch == model[2]
    assert observed["event_ordinal"] == 0
    assert calculation.effects
    assert observed["fill_ids_json"] == '["MODEL-fill-0"]'


@pytest.mark.parametrize("changed", ["kind", "future", "ordinal", "bool", "no_fill"])
def test_historical_observation_rejects_one_wrong_coordinate_or_absent_fill_obligation(
    model: _Model, physical_writer: WriterConnection, changed: str
) -> None:
    """Mutants: remove kind/head/ordinal/PROTECT_FILL joins -> that case no longer refuses."""
    _, value = model_cases._partial(model)
    event, head, ordinal = _model_row(value), 10, 0
    reason = "PAPER_PROTECTION_EFFECT_COORDINATES_CHANGED"
    if changed == "kind":
        event = replace(event, kind="MODEL_OTHER_EVENT")
        reason = "PAPER_PROTECTION_ORIGINAL_OBSERVATION_EVENT_REQUIRED"
    elif changed == "future":
        head = event.sequence - 1
        reason = "PAPER_PROTECTION_FUTURE_OBSERVATION_REFUSED"
    elif changed == "ordinal":
        ordinal = 1
    elif changed == "bool":
        ordinal = False
    else:
        _, value = model_cases._acked(model)
        event = _model_row(value)
    with pytest.raises(AuditIntegrityError, match=reason):
        protection._protection_observation_at(physical_writer, event, head, ordinal)


async def _actual_no_fill_history(inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch) -> None:
    async with market_cases._actual_primary(inputs, monkeypatch) as actual:
        paper = actual.original.active.case.paper
        debts = await actual.records.pending_primary_effects(
            deadline_ns=market_cases._deadline(actual)
        )
        assert debts == ()
        key = DispatchKey(actual.original.intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
        completions = await assert_ack_query_full(paper, key)
        calls = []

        def pending_must_not_run(*_args: object) -> object:
            calls.append(True)
            pytest.fail("historical provenance must not consult outstanding debt status")

        def examine(writer: WriterConnection) -> None:
            paper._sync(writer, paper._financial_scopes)
            current = paper._risk_publication
            assert current is not None
            with monkeypatch.context() as patch:
                patch.setattr(PaperRiskRepository, "primary_effects_pending", pending_must_not_run)
                # The genuine ACKED/no-fill source remains refused, regardless of pending status.
                for completion in completions:
                    with pytest.raises(
                        AuditIntegrityError, match="PAPER_PROTECTION_EFFECT_COORDINATES_CHANGED"
                    ):
                        protection._protection_origin_at(
                            paper,
                            writer,
                            completion.publication_id,
                            completion.event_ordinal,
                            current,
                        )
            assert calls == []

        await paper.owner.run(examine)
        assert (
            await actual.records.pending_primary_effects(deadline_ns=market_cases._deadline(actual))
            == debts
        )


def test_genuine_unfilled_primary_history_does_not_query_pending_or_fabricate_protection(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mutants: retain pending-only historical lookup or accept no PROTECT_FILL -> RED."""
    asyncio.run(_actual_no_fill_history(initial_inputs, monkeypatch))


def test_financial_wire_literals_are_independently_pinned() -> None:
    """Keep financial fixture and verdict oracles independent of subject constants."""
    assert PAPER_RISK_EVENT_KIND == "PAPER_RISK_PUBLICATION_V2"
