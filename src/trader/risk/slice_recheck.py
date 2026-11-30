"""Fresh native PAPER child checks inside the genuine original schedule.

The registry is one bounded per-Task observation owned by its actual RiskEngine.
It is not a ledger, cache of permission, replacement reservation or LIVE path.
The original native owner consumes the observation at its physical child FULL.
"""

from __future__ import annotations

import asyncio
import weakref
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from trader.risk.commit_admission import commit_admission, commit_moment, same_financial_root
from trader.risk.engine import (
    _ATTEMPTS,
    _STAGE_YIELD_S,
    RiskEngine,
    _bind,
    _bound_scope,
    _copied_stamp,
    _derived,
    _increasing_view,
    _model,
    _moved_since,
    _Reading,
    _seen,
    observe_before_tx1,
)
from trader.risk.memory_store import InvalidCommit
from trader.risk.native_paper import NativePaperRiskRepository
from trader_domain.exec_ids import DispatchKey
from trader_domain.financial_job_scope import financial_job_scope
from trader_domain.risk_book import RiskScope
from trader_domain.risk_continuation import SliceContinuation, continuation_quantities
from trader_domain.risk_evaluate import evaluate_slice_continuation
from trader_domain.risk_inputs import NativePaperSourceV2
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import content_hash
from trader_domain.risk_replay import DecisionContextV3, capture_decision_context
from trader_domain.risk_reservations import reservation_views
from trader_domain.risk_slice_evidence import slice_evidence_json
from trader_domain.venues import venue_of

if TYPE_CHECKING:
    from trader.risk.memory_store import DecisionReceipt, _Root
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.risk_verdict import ApprovedOrderIntent


@dataclass(frozen=True, slots=True)
class _SliceRecheck:
    task: weakref.ReferenceType[asyncio.Task[object]]
    repository: NativePaperRiskRepository
    intent: TradeIntent
    parent: DecisionReceipt
    continuation: SliceContinuation
    root: _Root
    seen: object
    answer: GateAnswer
    context: DecisionContextV3
    evidence_json: str


def _registered(engine: RiskEngine, task: object, capture: object | None = None) -> _SliceRecheck:
    if not isinstance(task, asyncio.Task):
        raise InvalidCommit("PAPER_SLICE_ORIGINAL_TASK_REQUIRED")
    held = engine._slice_rechecks.get(task)  # noqa: SLF001 - original RiskEngine-owned registry
    if (
        type(held) is not _SliceRecheck or held.task() is not task
        or held.repository is not engine._repository  # noqa: SLF001
        or (capture is not None and held is not capture)
    ):
        raise InvalidCommit("PAPER_SLICE_ORIGINAL_RECHECK_REQUIRED")
    return held


async def recheck_slice(
    engine: RiskEngine, intent: TradeIntent, prior: GateAnswer, *, key: DispatchKey,
) -> GateAnswer:
    """Read a fresh full risk cut; retain the original reservation and parent receipt."""
    if (
        type(intent) is not TradeIntent or type(prior) is not GateAnswer
        or type(key) is not DispatchKey
    ):
        raise TypeError("slice recheck requires exact TradeIntent, GateAnswer and DispatchKey")
    repository = engine._repository  # noqa: SLF001 - actual original owner, not a supplied port
    if type(repository) is not NativePaperRiskRepository or intent.book is not RiskBook.PAPER:
        return engine._recheck_refusal(intent, "slice-native-owner")  # noqa: SLF001
    original, held = _model(TradeIntent, intent), _model(GateAnswer, prior)
    found = engine._prior(original, held)  # noqa: SLF001 - real committed parent receipt
    if found is None or found[0].answer.approval is None:
        return engine._recheck_refusal(original, "slice-parent-receipt")  # noqa: SLF001
    task = asyncio.current_task()
    if task is None:
        raise InvalidCommit("PAPER_SLICE_ORIGINAL_TASK_REQUIRED")
    engine._slice_rechecks.pop(task, None)  # noqa: SLF001 - replace one observation, never a ledger
    continuation = SliceContinuation(found[0].answer, key)
    for _attempt in range(_ATTEMPTS):
        read = await _read_slice(engine, original, repository)
        if read is None:
            continue
        answer, context = await _decide_slice(engine, original, continuation, read)
        if _moved_since(repository, original.book, read.seen):
            continue
        if context is None:
            return answer
        evidence = slice_evidence_json(found[0].answer, found[0].records[-1], key, context)
        engine._slice_rechecks[task] = _SliceRecheck(  # noqa: SLF001 - one native Task observation
            weakref.ref(task), repository, original, found[0], continuation, read.root, read.seen,
            answer, context, evidence,
        )
        return answer
    return engine._recheck_refusal(original, "slice-financial-race")  # noqa: SLF001


async def _read_slice(
    engine: RiskEngine, original: TradeIntent, repository: NativePaperRiskRepository,
) -> _Reading | None:
    await observe_before_tx1()
    root, expected, seen = _seen(repository, original.book)
    packet = await engine._source.collect(  # noqa: SLF001 - same original risk collector
        _model(TradeIntent, original), _copied_stamp(expected),
    )
    _bind(packet, content_hash(original), expected, original.book)
    if _moved_since(repository, original.book, seen):
        return None
    snapshot = _increasing_view(repository, original.book)
    source = packet.inputs.native_paper
    if (
        snapshot.stamp != expected or type(source) is not NativePaperSourceV2
        or source.evaluation_ledger != snapshot.ledger
        or content_hash(packet.inputs.reservations)
        != content_hash(reservation_views(snapshot.ledger).views)
    ):
        raise InvalidCommit("PAPER_SLICE_CURRENT_SOURCE_LEDGER_REQUIRED")
    return _Reading(root, expected, snapshot, None, packet, seen)


async def _decide_slice(
    engine: RiskEngine, original: TradeIntent, continuation: SliceContinuation, read: _Reading,
) -> tuple[GateAnswer, DecisionContextV3 | None]:
    packet, snapshot = read.packet, read.snapshot
    scope = RiskScope.of_venue(venue_of(original.venue))
    state = next((row for row in snapshot.states if row.scope == scope), None)
    if state is None or packet.policy is None or packet.limits is None:
        return engine._recheck_refusal(original, "slice-complete-current-facts"), None  # noqa: SLF001
    with financial_job_scope():
        quantities = continuation_quantities(original, packet.inputs, continuation)
        policy = replace(packet.policy, dry_run=False, reservation_id=quantities.reservation_id)
        derived = _derived(packet, packet.inputs)
    await asyncio.sleep(_STAGE_YIELD_S)
    with financial_job_scope():
        answer = evaluate_slice_continuation(
            original, packet.inputs, packet.limits, state, derived, policy,
            continuation=continuation, aggregate=_bound_scope(packet, snapshot),
        )
    if answer.approval is None:
        return answer, None
    if derived is None or engine._release is None:  # noqa: SLF001 - original release pin
        return engine._recheck_refusal(original, "slice-complete-evidence"), None  # noqa: SLF001
    await asyncio.sleep(_STAGE_YIELD_S)
    with financial_job_scope():
        context = capture_decision_context(
            original, packet.inputs, packet.limits, state, derived, policy,
            original_ceiling=policy.ceiling, original_guard=policy.guard,
            expected_answer=answer, release_sha256=engine._release,  # noqa: SLF001
            record_prev_hash=read.expected.audit_head, record_at_utc_ns=packet.inputs.now_utc_ns,
            aggregate=_bound_scope(packet, snapshot), verify_answer=False,
        )
    if type(context) is not DecisionContextV3:
        raise InvalidCommit("PAPER_SLICE_NATIVE_EVIDENCE_REQUIRED")
    return answer, context


def slice_candidate(engine: RiskEngine, intent: TradeIntent, key: DispatchKey) -> GateAnswer:
    capture = _registered(engine, asyncio.current_task())
    if capture.continuation.key != key or content_hash(capture.intent) != content_hash(intent):
        raise InvalidCommit("PAPER_SLICE_ORIGINAL_REQUEST_REQUIRED")
    return capture.answer


def capture_slice_recheck(
    engine: RiskEngine, approved: ApprovedOrderIntent, key: DispatchKey,
) -> object:
    capture = _registered(engine, asyncio.current_task())
    if capture.continuation.key != key or capture.answer.approval is not approved:
        raise InvalidCommit("PAPER_SLICE_ORIGINAL_CANDIDATE_REQUIRED")
    return capture


def slice_recheck_json(engine: RiskEngine, capture: object) -> str:
    if type(capture) is not _SliceRecheck:
        raise InvalidCommit("PAPER_SLICE_ORIGINAL_RECHECK_REQUIRED")
    return _registered(engine, capture.task(), capture).evidence_json


def check_slice_recheck(  # noqa: PLR0913 - actual native FULL boundary inputs are explicit
    engine: RiskEngine, capture: object, *, repository: object, root: _Root, task: object,
    now_utc_ns: int, now_mono_ns: int, record: DispatchRecord,
) -> None:
    """Consume only the original observation at its actual physical FULL boundary.

    Financial content/coordinate must still match. Volatile Root movement is
    accepted only through the existing current quality/clock/kill/guard/slippage
    admission checks, never by pointer equality or an invented freshness margin.
    """
    held = _registered(engine, task, capture)
    if (
        repository is not held.repository or not same_financial_root(held.root, root)
        or _moved_since(held.repository, RiskBook.PAPER, held.seen)
        or record.key != held.continuation.key or record.instrument != held.intent.instrument_key
        or record.scope.book is not RiskBook.PAPER or record.quantity is None
        or held.answer.approval is None or record.quantity > held.answer.approval.quantity
        or type(now_utc_ns) is not int or type(now_mono_ns) is not int
        or min(now_utc_ns, now_mono_ns) < 0
    ):
        raise InvalidCommit("PAPER_SLICE_CURRENT_FINANCIAL_BOUNDARY_REQUIRED")
    # Native FULL supplies the original clock; read its current usability rather
    # than trusting caller-supplied scalar DATA as clock authority.
    moment = commit_moment(root, held.repository._clock_controller._clock)  # noqa: SLF001
    if moment is None:
        raise InvalidCommit("PAPER_SLICE_ORIGINAL_CLOCK_REQUIRED")
    refusal = commit_admission(held.context, held.answer, root, moment)
    if refusal is not None:
        raise InvalidCommit("PAPER_SLICE_CURRENT_RESTRICTION:" + refusal)
