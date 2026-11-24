"""Actual delayed PRIMARY fills, retained SYSTEM delivery and terminal FULL rollback."""

from __future__ import annotations

import asyncio
import json
import sys
import traceback
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import test_native_paper_market_refresh as market_cases
from tests.unit.service import test_native_paper_order_records as actor_cases
from tests.unit.service import test_native_paper_system_journal as system_cases
from trader.risk import engine as risk_engine
from trader.risk import native_paper as native_risk
from trader.risk.inputs import RiskCollector
from trader.risk.memory_store import (
    CashBudgetRejected,
    EvaluationRequest,
    RecheckRequest,
    bound_decision_context,
)
from trader.store.repos.paper import _native_event_cursor_pending
from trader.store.repos.paper_protection import PROTECTION_CONSUMPTION_KIND
from trader.sys.service import paper_financial_source, paper_protection_source
from trader_domain import risk_evaluate as risk_kernel
from trader_domain.exec_machine import EffectKind, OrderState
from trader_domain.risk_ceilings import PaperNativeGuardFacts
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import NativePaperSourceV2
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import ReservationPhase

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from tests.unit.service.test_native_paper_read_data import _Active
    from tests.unit.service.test_native_paper_system_journal import _ActualSettingChain
    from trader.risk.inputs import _Read
    from trader.risk.memory_store import ContextBinding
    from trader.store.connection import Row
    from trader_domain.paper_financial import PaperFinancialCut
    from trader_domain.risk_inputs import AccountState, NativePaperSource, PaperAccountState
    from trader_domain.risk_reservations import ReservationLedger
    from trader_domain.venues import InstrumentKey

initial_inputs = market_cases.initial_inputs
__all__ = ["initial_inputs"]


@pytest.fixture(autouse=True)
def _current_collection_reads(monkeypatch: pytest.MonkeyPatch) -> None:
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
                await actor_cases._refresh_reads_as_production(actual.original, deadline)
                return await read(book, keys, accounts)

            with monkeypatch.context() as patch:
                patch.setattr(collector, "_read", current_read)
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


def _economic_delta(before: object, after: object, path: str = "") -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    if isinstance(before, dict) and isinstance(after, dict):
        for key in sorted(before.keys() | after.keys()):
            rows.extend(_economic_delta(before.get(key), after.get(key), f"{path}/{key}"))
    elif isinstance(before, list) and isinstance(after, list):
        if len(before) != len(after):
            rows.append({"path": path + "/length", "decided": len(before), "current": len(after)})
        for index, (left, right) in enumerate(zip(before, after, strict=False)):
            rows.extend(_economic_delta(left, right, f"{path}/{index}"))
    elif before != after:
        rows.append({"path": path, "decided": str(before)[:240], "current": str(after)[:240]})
    return rows


def _measure_economic_predecessor(monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: C901, PLR0915 -- Temporary actual-failure observer, removed before delivery.
    original = native_risk._entry_economic_predecessor_holds

    def measured(
        decided: NativePaperSource,
        current: NativePaperSource,
        reservation_id: str | None,
        risk_ledger: ReservationLedger,
    ) -> bool:
        result = original(decided, current, reservation_id, risk_ledger)
        if not result:
            then, now = decided.validated_originals()[0], current.validated_originals()[0]
            own = (
                None
                if reservation_id is None
                else native_risk._entry_own_reservation(then, now, reservation_id, risk_ledger)
            )
            print(  # noqa: T201 -- Temporary decoded PAPER-only economic delta for the owned Linux diagnostic.
                "ECONOMIC-CUT-DIAG "
                + json.dumps(
                    {
                        "reservation_id": reservation_id,
                        "own_reservation": None if own is None else sorted(own),
                        "engines_hold": native_risk._entry_engines_unchanged(then, now),
                        "pools_hold": None
                        if own is None
                        else native_risk._entry_pools_hold(then, now, own),
                        "delta": _economic_delta(
                            json.loads(decided.cut_json), json.loads(current.cut_json)
                        ),
                        "decided_policy": decided.policy_json,
                        "current_policy": current.policy_json,
                    },
                    sort_keys=True,
                )
            )
        return result

    monkeypatch.setattr(native_risk, "_entry_economic_predecessor_holds", measured)
    monkeypatch.setattr(risk_engine, "_entry_economic_predecessor_holds", measured)
    fault, refusal = risk_engine.RiskEngine._evaluate_fault, risk_engine.RiskEngine._recheck_refusal
    commit, verified = risk_engine.RiskEngine._commit, risk_engine.RiskEngine._judge_verification

    def show(stage: str, exc: BaseException | None) -> None:
        print(  # noqa: T201 -- Temporary real recheck failure observation.
            "RISK-FAULT-DIAG "
            + json.dumps(
                {
                    "stage": stage,
                    "exception": None if exc is None else type(exc).__name__,
                    "message": None if exc is None else str(exc)[:2400],
                    "frames": []
                    if exc is None
                    else [
                        f"{row.filename}:{row.lineno}:{row.name}"
                        for row in traceback.extract_tb(exc.__traceback__)[-6:]
                    ],
                }
            )
        )

    def observed_fault(*args: Any, **kwargs: Any) -> Any:
        show("evaluate:" + str(args[-1]), sys.exception())
        return fault(*args, **kwargs)

    def observed_refusal(*args: Any, **kwargs: Any) -> Any:
        show("recheck-refusal:" + str(args[-1]), sys.exception())
        return refusal(*args, **kwargs)

    async def observed_commit(*args: Any, **kwargs: Any) -> Any:
        try:
            result = await commit(*args, **kwargs)
        except BaseException as exc:
            show("commit", exc)
            raise
        if isinstance(result, CashBudgetRejected):
            show("cash-budget:" + str(result.reason), None)
        return result

    def observed_verification(*args: Any, **kwargs: Any) -> Any:
        result = verified(*args, **kwargs)
        if result is not None:
            show("verification-refused", None)
        return result

    monkeypatch.setattr(risk_engine.RiskEngine, "_evaluate_fault", observed_fault)
    monkeypatch.setattr(risk_engine.RiskEngine, "_recheck_refusal", observed_refusal)
    monkeypatch.setattr(risk_engine.RiskEngine, "_commit", observed_commit)
    monkeypatch.setattr(risk_engine.RiskEngine, "_judge_verification", observed_verification)
    evaluate, require = risk_kernel.evaluate, risk_kernel._GateRun.require

    def evaluated(*args: Any, **kwargs: Any) -> Any:
        answer = evaluate(*args, **kwargs)
        if any(
            code in answer.verdict.reason_codes
            for code in (RiskCode.CALC_FAILURE, RiskCode.LIQUIDITY_UNKNOWN)
        ):
            inputs, policy = args[1], args[5]
            guard = None if policy is None else policy.guard
            source = getattr(guard, "source", None)
            native = inputs.native_paper
            without_recheck = (
                None
                if not isinstance(native, NativePaperSourceV2)
                else native.model_copy(update={"recheck": None})
            )
            print(  # noqa: T201 -- Temporary real L0 refusal operands.
                "L0-RECHECK-DIAG "
                + json.dumps(
                    {
                        "gates": None
                        if answer.verdict.gates is None
                        else answer.verdict.gates.model_dump(mode="json"),
                        "native_source_equal": source == native,
                        "source_without_recheck_equal": source == without_recheck,
                        "guard_recheck": isinstance(source, NativePaperSourceV2)
                        and source.recheck is not None,
                        "input_recheck": isinstance(native, NativePaperSourceV2)
                        and native.recheck is not None,
                        "guard_as_of_ns": getattr(guard, "as_of_ns", None),
                        "input_now_ns": inputs.now_utc_ns,
                        "guard_origin_hash_equal": guard is not None
                        and policy.guard_origin is not None
                        and policy.guard_origin.virtual_account_hash
                        == getattr(guard, "virtual_account_hash", None),
                    }
                )
            )
        return answer

    def required(self: Any, condition: object, code: RiskCode) -> None:
        if not condition and code in (RiskCode.CALC_FAILURE, RiskCode.LIQUIDITY_UNKNOWN):
            frame = traceback.extract_stack(limit=3)[-2]
            print(  # noqa: T201 -- Actual failed financial predicate callsite only.
                "L0-FAILED-PREDICATE "
                + json.dumps({"file": frame.filename, "line": frame.lineno, "function": frame.name})
            )
        if not condition and code is RiskCode.LIQUIDITY_UNKNOWN and self.market is not None:
            liquidity = self.market.liquidity
            depth, volume, top = liquidity.depth, liquidity.volume, liquidity.top
            print(  # noqa: T201 -- Actual unchanged liquidity refusal operands.
                "LIQUIDITY-INPUT-DIAG "
                + json.dumps(
                    {
                        "now_utc_ns": self.inputs.now_utc_ns,
                        "source": liquidity.source.value,
                        "spec": None
                        if self.spec is None
                        else self.spec.model_dump(
                            mode="json",
                            include={
                                "symbol",
                                "venue",
                                "quantity_unit",
                                "margin_asset",
                                "contract_size",
                                "contract_value",
                                "tick",
                                "step",
                                "as_of_utc_ns",
                                "onboard_ms",
                                "min_notional",
                            },
                        ),
                        "volume": None if volume is None else volume.model_dump(mode="json"),
                        "top": None if top is None else top.model_dump(mode="json"),
                        "depth": None if depth is None else depth.model_dump(mode="json"),
                        "volume_age_ns": None
                        if volume is None
                        else self.inputs.now_utc_ns - volume.as_of_utc_ns,
                        "top_age_ns": None
                        if top is None
                        else self.inputs.now_utc_ns - top.as_of_utc_ns,
                        "depth_age_ns": None
                        if depth is None
                        else self.inputs.now_utc_ns - depth.as_of_utc_ns,
                        "price_age_limit_ns": self.policy.book_terms.max_price_age_ns,
                        "depth_age_limit_ns": self.settings.depth_snapshot_max_age_ns,
                        "depth_band_fraction": None if depth is None else str(depth.band_fraction),
                        "volume_notional_share_limit": str(
                            self.limits.max_notional_share_of_volume_24h
                        ),
                    }
                )
            )
        require(self, condition, code)

    monkeypatch.setattr(risk_engine, "evaluate", evaluated)
    monkeypatch.setattr(risk_kernel._GateRun, "require", required)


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
    assert any(
        context.origin == "SYSTEM" and context.dispatch_key.intent_id == intent.intent_id
        for state in after_cut.states
        for context in state.contexts
    )
    ledger = {item.spec.original.reservation_id: item for item in replacement.ledger_after.items}
    assert ledger[old.reservation_id].phase is ReservationPhase.EXPIRED
    assert ledger[old.reservation_id].retained_units == 0
    assert ledger[new.reservation_id].phase is ReservationPhase.RESERVED
    current = owner.read(intent.book)
    assert current is not None
    dispatched = next(
        item
        for item in current.ledger.items
        if item.spec.original.reservation_id == new.reservation_id
    )
    assert dispatched.phase is ReservationPhase.DISPATCHED


def test_delayed_primary_fill_is_observed_and_protected_before_market_ack(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    _measure_economic_predecessor(monkeypatch)

    async def run() -> None:
        async with market_cases._actual_primary(
            initial_inputs, monkeypatch, observe_cost=False
        ) as actual:
            _assert_setting_recheck(actual)
            case = actual.original.active.case
            _mount(actual)
            saved = await case.financial.refresh_market(
                case.runtime, deadline_ns=market_cases._deadline(actual)
            )
            assert saved.transition.operation == "MARKET"
            assert saved.transition.fills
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
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with market_cases._actual_primary(
            initial_inputs, monkeypatch, observe_cost=False
        ) as actual:
            case = actual.original.active.case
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
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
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
