"""Original Engine/SYSTEM census and actual Source/FULL controls.

The primitive controls reach the native census through the original V2 issuer.
The whole receiver uses historical native TX1/TX2 and the actual current Source;
its private peer facts are DATA, never Source, financial or LIVE authority.
Actual SystemClock from first write; original source30s and shared functional seed allowance.
This is controlled genuine P4/Source proof, never default readiness or AAL.
N1 profiles only its original first evaluation; timing overhead is unqualified.
"""

from __future__ import annotations

import asyncio
import cProfile
import json
import sys
from contextlib import contextmanager
from dataclasses import dataclass, replace
from hashlib import sha256
from types import CodeType
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.recon_real_clock import declared_world_at, system_clock_receipt
from trader.store.audit_db import AuditLog
from trader.store.journal_db import DbJournal, system_orders_for
from trader_domain.clock import SystemClock
from trader_domain.exec_machine import OrderState

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from tests.unit.risk.test_engine_evaluate import World
    from tests.unit.service.test_native_recon_absence_receiver import _Receiver
    from trader.adapters.base.sbox_verbs import GateReadRequest
    from trader.risk.engine import PreviewPacket
    from trader.risk.memory_store import AdmissionStamp
    from trader.store.audit_db import AuditHead
    from trader.store.connection import WriterConnection
    from trader.store.runtime import ExecutionStoreRuntime
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.guard_wire import GateOutcome
    from trader_domain.risk_intent import TradeIntent


@dataclass(frozen=True)
class _SystemClockSourceHistory:
    """Original durable history facts, never a current Source or admission owner."""

    directory: Path
    clock: SystemClock
    world: World
    boot_id: str
    record: DispatchRecord
    plan_sha256: str
    audit_sequence: int
    audit_row_hash: str


def _seed_system_clock_primary_history(  # noqa: C901, PLR0915 -- Preserve the original native producer inputs and complete close before reopening its SQLite.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> _SystemClockSourceHistory:
    """Use the original fixture593 producer, losing observation only after TX2.

    Synthetic market/Guard facts remain explicit DATA. Neither these nor the
    historical producer fixture establish current Source/LIVE readiness.
    """
    from pydantic import TypeAdapter  # noqa: PLC0415

    from tests.support.recon_real_clock import system_clock_projection_data  # noqa: PLC0415
    from tests.unit.execution.test_reservations_handoff import (  # noqa: PLC0415
        HandoffRig,
        HandoffSource,
    )
    from tests.unit.marketdata.support import mark_event, tick, top_event  # noqa: PLC0415
    from tests.unit.risk.fakes import StaticGuard, StaticLeverage  # noqa: PLC0415
    from tests.unit.risk.test_collector import _terms  # noqa: PLC0415
    from tests.unit.risk.test_engine_evaluate import RELEASE  # noqa: PLC0415
    from tests.unit.service.test_binance_capabilities import _native_parts, _publish_data  # noqa: PLC0415
    from tests.unit.service.test_order_records import compose_records  # noqa: PLC0415
    from tests.unit.store.test_order_machine import native_machine_risk  # noqa: PLC0415
    from trader.adapters.base.sbox_client import SignedVenueClient  # noqa: PLC0415
    from trader.execution.engine import ExecEngine  # noqa: PLC0415
    from trader.marketdata.state import ApplyResult, SourceClass  # noqa: PLC0415
    from trader.risk.engine import RiskEngine  # noqa: PLC0415
    from trader.risk.inputs import GuardSources, OwnedInstruments, RepositoryClock  # noqa: PLC0415
    from trader.store.repos.native import intent_copy  # noqa: PLC0415
    from trader.sys.power.boot import read_boot_id  # noqa: PLC0415
    from trader.sys.service.risk_wiring import DurableRiskPublication  # noqa: PLC0415
    from trader.sys.service.runtime_inputs import (  # noqa: PLC0415
        NativeMarketPlans,
        RuntimeInputsUnavailableError,
        _NativeDispatchReads,
    )
    from trader.sys.service.sbox_channel import NativeImageRegistry  # noqa: PLC0415
    from trader_domain.canonical_json import canonical_bytes  # noqa: PLC0415
    from trader_domain.guard_wire import GuardFacts  # noqa: PLC0415
    from trader_domain.risk_codes import RiskCode  # noqa: PLC0415
    from trader_domain.risk_inputs import GuardLeverageBound  # noqa: PLC0415
    from trader_domain.risk_intent import parse_intent_json  # noqa: PLC0415
    from trader_domain.risk_ports import AuditWriteError  # noqa: PLC0415
    from trader_domain.risk_records import plain_object  # noqa: PLC0415
    from trader_domain.risk_verdict import ApprovedOrderIntent  # noqa: PLC0415
    from trader_domain.venue_models import VenueFill, VenuePosition, VenueResult  # noqa: PLC0415
    from trader_domain.venues import InstrumentKey  # noqa: PLC0415

    directory = tmp_path / "history"
    directory.mkdir(mode=0o700, parents=True)
    real_clock = SystemClock()
    initial_world = declared_world_at(real_clock)
    _publish_data(monkeypatch)
    history: _SystemClockSourceHistory | None = None
    with native_machine_risk(
        directory,
        requested_leverage=1,
        journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        fixture_clock=real_clock,
        fixture_world=initial_world,
    ) as baseline:
        writer_owner = baseline.runtime.core_writer
        intent_data = plain_object(intent_copy(baseline.world.intents[0]))
        intent_data["time_in_force"] = "IOC"
        initial = baseline.world.intents[0]
        market = next(
            row
            for row in baseline.world.inputs.markets
            if row.key == InstrumentKey(initial.venue, initial.symbol)
        )
        assert market.liquidity.top is not None
        intent_data["entry_price"] = str(market.liquidity.top.best_ask)
        original = replace(
            baseline,
            world=replace(
                baseline.world,
                intents=(parse_intent_json(canonical_bytes(intent_data)),),
            ),
        )
        clock = original.runtime.clock
        assert type(clock) is SystemClock
        assert clock is real_clock

        async def seed() -> _SystemClockSourceHistory:  # noqa: C901, PLR0915 -- One genuine native producer lifetime, with no donated origin.
            async with _native_parts(
                tmp_path / "market", original, prepare_risk=True, fixture_clock=clock
            ) as (
                capabilities,
                _clock,
            ):
                bundle, source, hub = (
                    capabilities._bundle,
                    capabilities._source,
                    capabilities._hub,
                )
                financial = bundle.financial
                assert type(financial) is DurableRiskPublication
                key = InstrumentKey(initial.venue, initial.symbol)
                captured = source.reader.capture_risk_listing(key.segment)
                assert captured is not None
                native_spec = OwnedInstruments(bundle.repository.market_source()).instrument(key)
                assert native_spec is not None
                assert native_spec == captured.listing.spec(key.symbol)
                fresh = declared_world_at(clock, state=original.world.state)
                consumed_world = replace(
                    fresh,
                    inputs=fresh.inputs.model_copy(
                        update={
                            "instruments": tuple(
                                native_spec if item.key == key else item
                                for item in fresh.inputs.instruments
                            )
                        }
                    ),
                )

                class FirstSystemClockHandoffSource(HandoffSource):
                    """One NEW pre-decision observation, never a retained-context refresh."""

                    observed_world: World | None = None

                    async def collect(
                        self, selected_intent: TradeIntent, expected: AdmissionStamp
                    ) -> PreviewPacket:
                        if self.observed_world is None:
                            assert not self.calls
                            assert intake.latest(selected_intent) is None
                            assert self.world is consumed_world
                            first = declared_world_at(real_clock, state=consumed_world.state)
                            native_fields = {
                                name: getattr(first.inputs, name)
                                for name in type(first.inputs).model_fields
                            }
                            native_fields["instruments"] = tuple(
                                native_spec if item.key == key else item
                                for item in first.inputs.instruments
                            )
                            first_inputs = type(first.inputs).model_validate(
                                native_fields, strict=True
                            )
                            observed_world = replace(
                                first, intents=consumed_world.intents, inputs=first_inputs
                            )
                            assert observed_world.intents is consumed_world.intents
                            assert observed_world.state is consumed_world.state
                            assert observed_world.limits == consumed_world.limits
                            assert observed_world.derived == consumed_world.derived
                            self.world, self.observed_world = observed_world, observed_world
                        return await super().collect(selected_intent, expected)

                handoff_source = FirstSystemClockHandoffSource(consumed_world, bundle.repository)
                actual = HandoffRig(
                    original.runtime,
                    financial,
                    RiskEngine(
                        bundle.repository,
                        handoff_source,
                        release_sha256=RELEASE,
                    ),
                    consumed_world,
                )
                intent = actual.world.intents[0]
                observed = next(row for row in actual.world.inputs.markets if row.key == key)
                assert observed.mark is not None
                assert observed.liquidity.top is not None
                event_ms = clock.now_utc_ns() // 1_000_000
                hub._store.apply_book_top(
                    top_event(
                        symbol=intent.symbol,
                        event_ms=event_ms,
                        bid=str(observed.liquidity.top.best_bid),
                        ask=str(observed.liquidity.top.best_ask),
                    ),
                    system_clock_receipt(clock),
                    source_class=SourceClass.REALTIME,
                    connection="fstream/public",
                )
                hub._store.apply_mark(
                    mark_event(
                        tick(
                            symbol=intent.symbol,
                            event_ms=event_ms,
                            mark=observed.mark.mark_price,
                        )
                    ),
                    system_clock_receipt(clock),
                    connection="fstream/market",
                )
                policy = actual.world.policy_of(intent)
                assert policy.ceiling is not None
                assert type(policy.guard) is GuardFacts
                assert policy.guard_leverage is not None
                guard_data = StaticGuard(view=policy.ceiling, snapshot=policy.guard)
                leverage_data = StaticLeverage({policy.guard_leverage.key: policy.guard_leverage})
                registry_source = capabilities._registry.source
                assert type(registry_source) is NativeImageRegistry
                settings = registry_source._settings
                from trader.execution.intake import (  # noqa: PLC0415
                    IntentIntake,
                    OccupiedInstruments,
                )

                intake = IntentIntake(actual.engine)
                async with system_clock_projection_data(
                    monkeypatch, settings, actual.runtime, financial, key
                ) as (projection, _read_calls):
                    plans = NativeMarketPlans(
                        settings,
                        bundle,
                        source,
                        hub,
                        scope=capabilities._scope,
                        intake=intake,
                        capabilities=capabilities,
                        guards=GuardSources(
                            live_ceilings=guard_data,
                            live_facts=guard_data,
                            live_leverage=leverage_data,
                        ),
                        terms=_terms(policy),
                        projection=projection,
                    )
                    async with compose_records(
                        settings, actual, plans=plans, intake=intake, evaluate=False
                    ) as current:
                        # Graph setup completes before the FIRST original P4 evaluation.
                        compose_yield_utc = clock.now_utc_ns()
                        # No original decision exists yet. These are NEW
                        # synthetic observations through the original ports; the earlier
                        # immutable records and admitted decision/context remain unchanged.
                        live_observed_utc = clock.now_utc_ns()
                        live_event_ms = live_observed_utc // 1_000_000
                        old_ceiling, old_guard, old_bound = (
                            policy.ceiling,
                            policy.guard,
                            policy.guard_leverage,
                        )
                        new_ceiling = replace(old_ceiling, as_of_ns=live_observed_utc)
                        new_guard = replace(
                            old_guard,
                            as_of_ns=live_observed_utc,
                            venues={
                                venue: replace(facts, permission_read_at_ns=live_observed_utc)
                                for venue, facts in old_guard.venues.items()
                            },
                        )
                        new_bound = GuardLeverageBound(
                            symbol=old_bound.symbol,
                            venue=old_bound.venue,
                            m_eff=old_bound.m_eff,
                            bracket_sha256=old_bound.bracket_sha256,
                            max_leverage=old_bound.max_leverage,
                            as_of_utc_ns=live_observed_utc,
                        )
                        guard_data.view, guard_data.snapshot = new_ceiling, new_guard
                        leverage_data.bounds = {new_bound.key: new_bound}
                        assert old_ceiling.as_of_ns == actual.world.inputs.now_utc_ns
                        assert old_guard.as_of_ns == actual.world.inputs.now_utc_ns
                        assert old_bound.as_of_utc_ns == actual.world.inputs.now_utc_ns
                        assert guard_data.snapshot is not old_guard
                        assert leverage_data.bounds[old_bound.key] is not old_bound
                        assert (
                            hub._store.apply_book_top(
                                top_event(
                                    symbol=intent.symbol,
                                    update_id=101,
                                    event_ms=live_event_ms,
                                    bid=str(observed.liquidity.top.best_bid),
                                    ask=str(observed.liquidity.top.best_ask),
                                ),
                                system_clock_receipt(clock),
                                source_class=SourceClass.REALTIME,
                                connection="fstream/public",
                            )
                            is ApplyResult.APPLIED
                        )
                        assert (
                            hub._store.apply_mark(
                                mark_event(
                                    tick(
                                        symbol=intent.symbol,
                                        event_ms=live_event_ms,
                                        mark=observed.mark.mark_price,
                                    )
                                ),
                                system_clock_receipt(clock),
                                connection="fstream/market",
                            ).applied
                            == 1
                        )
                        live_snapshot = hub.view.symbol(intent.symbol)
                        assert live_snapshot is not None

                        def first_eval_profile_rows(
                            profile: cProfile.Profile,
                        ) -> list[dict[str, str | int | float]]:
                            profile_rows: list[tuple[str, str, int, int, float, float]] = []
                            for entry in profile.getstats():
                                original_code = entry.code
                                if type(original_code) is not CodeType:
                                    continue
                                filename = original_code.co_filename.replace("\\", "/")
                                shown_filename: str | None = None
                                for marker in ("/src/trader/", "/src/trader_domain/", "/pydantic/"):
                                    if marker in filename:
                                        shown_filename = filename[filename.index(marker) + 1 :]
                                        break
                                if shown_filename is None:
                                    leaf = filename.rsplit("/", 1)[-1]
                                    if leaf in {
                                        "typing.py",
                                        "typing_extensions.py",
                                        "copy.py",
                                        "copyreg.py",
                                        "dataclasses.py",
                                    }:
                                        shown_filename = leaf
                                if shown_filename is None:
                                    continue
                                profile_rows.append(
                                    (
                                        shown_filename,
                                        original_code.co_name,
                                        original_code.co_firstlineno,
                                        entry.callcount,
                                        entry.inlinetime,
                                        entry.totaltime,
                                    )
                                )
                            selected_rows = sorted(
                                profile_rows, key=lambda row: (-row[5], row[0], row[2], row[1])
                            )[:10]
                            for row in sorted(
                                profile_rows, key=lambda row: (-row[4], row[0], row[2], row[1])
                            )[:10]:
                                if row not in selected_rows:
                                    selected_rows.append(row)
                            return [
                                {
                                    "filename": row[0],
                                    "function": row[1],
                                    "line": row[2],
                                    "callcount": row[3],
                                    "inlinetime_seconds": row[4],
                                    "totaltime_seconds": row[5],
                                }
                                for row in selected_rows
                            ]

                        @contextmanager
                        def profile_first_evaluation() -> Iterator[None]:
                            first_profile = cProfile.Profile()
                            first_profile.enable(subcalls=False, builtins=False)
                            try:
                                yield
                            finally:
                                first_profile.disable()
                                print(  # noqa: T201 -- At most20 original Code metadata/timing rows; no values, callers or raw profile dump.
                                    "SYSTEMCLOCK_FIRST_EVAL_PROFILE "
                                    + json.dumps(
                                        {
                                            "profile_overhead_unqualified": True,
                                            "current_thread_only": True,
                                            "subcalls": False,
                                            "builtins": False,
                                            "selection": "top10 cumulative plus top10 inline",
                                            "rows": first_eval_profile_rows(first_profile),
                                        },
                                        sort_keys=True,
                                    )
                                )

                        first_evaluation = await intake.evaluate(intent, OccupiedInstruments({}))
                        assert first_evaluation.answer is not None
                        assert first_evaluation.answer.approval is not None
                        retained_selection = intake.latest(intent)
                        retained_answer = (
                            None if retained_selection is None else retained_selection.answer
                        )
                        retained_approval = (
                            None if retained_answer is None else retained_answer.approval
                        )
                        lifetime_values: dict[str, int | bool] = {
                            "original_inputs_utc_ns": handoff_source.world.inputs.now_utc_ns,
                            "original_policy_verdict_max_age_ns": (
                                handoff_source.world.policy_of(intent).verdict_max_age_ns
                            ),
                            "original_approval_valid_until_utc_ns": 0
                            if type(retained_approval) is not ApprovedOrderIntent
                            else retained_approval.valid_until_utc_ns,
                            "compose_yield_utc_ns": compose_yield_utc,
                            "before_submit_utc_ns": 0,
                            "audit_failure_utc_ns": 0,
                            "latest_approval_valid_until_utc_ns": 0,
                            "latest_approval_is_original": False,
                            "source_world_same": (
                                type(actual.engine._source) is FirstSystemClockHandoffSource
                                and actual.engine._source is handoff_source
                                and handoff_source.world is handoff_source.observed_world
                            ),
                            "clock_same_actual_store": clock is actual.runtime.clock,
                            "diagnostic_complete": type(retained_approval) is ApprovedOrderIntent,
                        }
                        # Observe the original send coroutine AFTER real TX2.
                        # No return, signed reply, NOT_SENT or readiness is supplied.
                        code = SignedVenueClient.write.__code__
                        reached: list[CodeType] = []
                        phase_codes = (
                            ("PRECONDITIONS", ExecEngine._preconditions.__code__),
                            ("STORED", ExecEngine._stored.__code__),
                            ("COMMIT", ExecEngine._commit.__code__),
                            ("PLAN_INPUTS", NativeMarketPlans.inputs.__code__),
                        )
                        phase_returns: list[tuple[str, int, str, str | None]] = []
                        phase_origin = clock.monotonic_ns()
                        phase_overflow = False

                        def phase_return(
                            actual_code: CodeType, _offset: int, value: object
                        ) -> None:
                            nonlocal phase_overflow
                            if len(phase_returns) == 16:
                                phase_overflow = True
                                return
                            label = next(
                                label for label, original in phase_codes if actual_code is original
                            )
                            kind = "NONE" if value is None else "RETURNED"
                            risk_code = None
                            if type(value) is RiskCode:
                                kind, risk_code = "RISK_CODE", value.value
                            phase_returns.append(
                                (label, clock.monotonic_ns() - phase_origin, kind, risk_code)
                            )

                        @contextmanager
                        def profile_original_prior() -> Iterator[None]:  # noqa: C901, PLR0915 -- One fixed synchronous original Code and one diagnostic tool lifetime.
                            from threading import get_ident  # noqa: PLC0415

                            prior_code = RiskEngine._prior.__code__
                            owner_thread, owner_task = get_ident(), asyncio.current_task()
                            prior_profile = cProfile.Profile()
                            starts = finishes = 0
                            active = False
                            invalid = owner_task is None or sys.getprofile() is not None
                            available = tuple(
                                i for i in range(6) if sys.monitoring.get_tool(i) is None
                            )
                            prior_tool = available[0] if available and not invalid else None

                            def started(actual_code: CodeType, _offset: int) -> None:
                                nonlocal starts, active, invalid
                                if actual_code is not prior_code:
                                    return
                                if (
                                    get_ident() != owner_thread
                                    or asyncio.current_task() is not owner_task
                                ):
                                    invalid = True
                                    return
                                starts += 1
                                if starts != 1 or active or sys.getprofile() is not None:
                                    invalid = True
                                    return
                                active = True
                                prior_profile.enable(subcalls=False, builtins=False)

                            def stop(actual_code: CodeType) -> None:
                                nonlocal finishes, active, invalid
                                if actual_code is not prior_code:
                                    return
                                if (
                                    get_ident() != owner_thread
                                    or asyncio.current_task() is not owner_task
                                ):
                                    invalid = True
                                    return
                                if not active:
                                    invalid = True
                                    return
                                prior_profile.disable()
                                active = False
                                finishes += 1

                            def returned(
                                actual_code: CodeType, _offset: int, _value: object
                            ) -> None:
                                stop(actual_code)

                            def unwound(
                                actual_code: CodeType, _offset: int, _error: BaseException
                            ) -> None:
                                # GLOBAL-only unwind: Code identity precedes state access.
                                if actual_code is not prior_code:
                                    return
                                stop(actual_code)

                            try:
                                if prior_tool is not None:
                                    sys.monitoring.use_tool_id(
                                        prior_tool, "original-sync-prior-profile"
                                    )
                                    sys.monitoring.register_callback(
                                        prior_tool, sys.monitoring.events.PY_START, started
                                    )
                                    sys.monitoring.register_callback(
                                        prior_tool, sys.monitoring.events.PY_RETURN, returned
                                    )
                                    sys.monitoring.register_callback(
                                        prior_tool, sys.monitoring.events.PY_UNWIND, unwound
                                    )
                                    sys.monitoring.set_events(
                                        prior_tool, sys.monitoring.events.PY_UNWIND
                                    )
                                    sys.monitoring.set_local_events(
                                        prior_tool,
                                        prior_code,
                                        sys.monitoring.events.PY_START
                                        | sys.monitoring.events.PY_RETURN,
                                    )
                                yield
                            finally:
                                if active:
                                    prior_profile.disable()
                                    active, invalid = False, True
                                if prior_tool is not None:
                                    sys.monitoring.set_events(prior_tool, 0)
                                    sys.monitoring.set_local_events(prior_tool, prior_code, 0)
                                    sys.monitoring.register_callback(
                                        prior_tool, sys.monitoring.events.PY_START, None
                                    )
                                    sys.monitoring.register_callback(
                                        prior_tool, sys.monitoring.events.PY_RETURN, None
                                    )
                                    sys.monitoring.register_callback(
                                        prior_tool, sys.monitoring.events.PY_UNWIND, None
                                    )
                                    sys.monitoring.free_tool_id(prior_tool)
                                complete = (
                                    prior_tool is not None
                                    and starts == finishes == 1
                                    and not invalid
                                )
                                print(  # noqa: T201 -- Fixed max20 original Code/count/time metadata, no args/locals/callers or raw profile dump.
                                    "SYSTEMCLOCK_ORIGINAL_PRIOR_PROFILE "
                                    + json.dumps(
                                        {
                                            "grade": "BOUNDED" if complete else "UNKNOWN",
                                            "profile_overhead_unqualified": True,
                                            "target": "RiskEngine._prior",
                                            "synchronous_only": True,
                                            "starts": starts,
                                            "finishes": finishes,
                                            "subcalls": False,
                                            "builtins": False,
                                            "rows": first_eval_profile_rows(prior_profile)
                                            if complete
                                            else [],
                                        },
                                        sort_keys=True,
                                    )
                                )

                        def lose_observer(actual_code: CodeType, _offset: int) -> None:
                            assert actual_code is code
                            reached.append(actual_code)
                            raise asyncio.CancelledError("controlled observation loss after TX2")

                        available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
                        assert available
                        tool = available[0]
                        sys.monitoring.use_tool_id(tool, "historical-primary-post-tx2")
                        try:
                            sys.monitoring.register_callback(
                                tool, sys.monitoring.events.PY_START, lose_observer
                            )
                            sys.monitoring.set_local_events(
                                tool, code, sys.monitoring.events.PY_START
                            )
                            sys.monitoring.register_callback(
                                tool, sys.monitoring.events.PY_RETURN, phase_return
                            )
                            for _label, original_code in phase_codes:
                                sys.monitoring.set_local_events(
                                    tool, original_code, sys.monitoring.events.PY_RETURN
                                )
                            with pytest.raises(asyncio.CancelledError):  # noqa: PT012 -- Preserve the original raises predicate and diagnose only an unexpected return.
                                submit_started = clock.monotonic_ns()
                                submit_mono = clock.monotonic_ns()
                                submit_deadline = (
                                    submit_mono + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                                )
                                corrected_before = RepositoryClock(
                                    financial.repository
                                ).now_utc_ns()
                                try:
                                    lifetime_values["before_submit_utc_ns"] = clock.now_utc_ns()
                                    with profile_original_prior():
                                        returned = await current.engine.submit(
                                            intent,
                                            deadline_ns=submit_deadline,
                                        )
                                except RuntimeInputsUnavailableError as caught_error:
                                    if caught_error.args == (
                                        "NATIVE_DISPATCH_REGISTERED_READ_CONTEXT_REQUIRED",
                                    ):
                                        # Inspect exact context before Task cleanup.
                                        # These booleans never enter any product or readiness port.
                                        context_flags = dict.fromkeys(
                                            (
                                                "origin_present",
                                                "context_exact_type",
                                                "owner_same",
                                                "task_same",
                                                "registered_present",
                                                "context_identity",
                                                "seal_equal",
                                                "positions_identity",
                                                "fills_identity",
                                                "position_snapshot_identity",
                                                "fills_snapshot_identity",
                                                "position_element_identity",
                                                "reader_identity",
                                                "fills_received_in_original_deadline",
                                                "boot_equal",
                                                "positions_hash_equal",
                                                "fills_hash_equal",
                                                "position_tuple_equal",
                                                "store_owner_identity",
                                                "generation_identity",
                                                "scope_equal",
                                                "key_equal",
                                                "record_boot_equal",
                                                "diagnostic_complete",
                                            ),
                                            False,
                                        )
                                        task = asyncio.current_task()
                                        origin = None if task is None else plans._origins.get(task)
                                        context_flags["origin_present"] = origin is not None
                                        if origin is not None:
                                            value = origin.read_context
                                            context_flags["context_exact_type"] = (
                                                type(value) is _NativeDispatchReads
                                            )
                                            registered = (
                                                plans._dispatch_reads.get(value.task)
                                                if type(value) is _NativeDispatchReads
                                                else None
                                            )
                                            context_flags["registered_present"] = (
                                                registered is not None
                                            )
                                            if (
                                                type(value) is _NativeDispatchReads
                                                and registered is not None
                                            ):
                                                # Sample time before hash cost.
                                                check_mono = clock.monotonic_ns()
                                                context_flags[
                                                    "fills_received_in_original_deadline"
                                                ] = value.fills_mono <= check_mono < value.deadline
                                                context_flags["owner_same"] = value.owner is plans
                                                context_flags["task_same"] = task is value.task
                                                context_flags["context_identity"] = (
                                                    registered.context is value
                                                )
                                                context_flags["positions_identity"] = (
                                                    registered.positions is value.positions
                                                )
                                                context_flags["fills_identity"] = (
                                                    registered.fills is value.fills
                                                )
                                                context_flags["position_snapshot_identity"] = (
                                                    value.positions.snapshot
                                                    is registered.position_snapshot
                                                )
                                                context_flags["fills_snapshot_identity"] = (
                                                    value.fills.snapshot
                                                    is registered.fills_snapshot
                                                )
                                                context_flags["position_element_identity"] = (
                                                    bool(registered.position_snapshot)
                                                    and value.position
                                                    is registered.position_snapshot[0]
                                                )
                                                context_flags["position_tuple_equal"] = (
                                                    value.positions.snapshot == (value.position,)
                                                )
                                                context_flags["scope_equal"] = (
                                                    value.position.scope == plans._scope
                                                )
                                                context_flags["key_equal"] = (
                                                    value.key == origin.record.instrument
                                                    and value.position.key == value.key
                                                )
                                                context_flags["record_boot_equal"] = (
                                                    origin.record.tx2_boot_id == value.boot_id
                                                )
                                                dispatch_store = plans._dispatch_store
                                                context_flags["store_owner_identity"] = (
                                                    dispatch_store is not None
                                                    and dispatch_store._core
                                                    is plans._dispatch_owner
                                                )
                                                context_flags["generation_identity"] = (
                                                    dispatch_store is not None
                                                    and dispatch_store._generation
                                                    is plans._dispatch_generation
                                                )
                                                try:
                                                    context_flags["reader_identity"] = (
                                                        plans._private_dispatch_reader()
                                                        is value.reader
                                                    )
                                                    context_flags["boot_equal"] = (
                                                        read_boot_id() == value.boot_id
                                                    )
                                                    context_flags["seal_equal"] = (
                                                        registered.seal
                                                        == plans._dispatch_read_seal(value)
                                                    )
                                                    context_flags["positions_hash_equal"] = (
                                                        sha256(
                                                            TypeAdapter(
                                                                VenueResult[
                                                                    tuple[VenuePosition, ...]
                                                                ]
                                                            ).dump_json(
                                                                value.positions, warnings="error"
                                                            )
                                                        ).hexdigest()
                                                        == value.positions_sha
                                                    )
                                                    context_flags["fills_hash_equal"] = (
                                                        sha256(
                                                            TypeAdapter(
                                                                VenueResult[tuple[VenueFill, ...]]
                                                            ).dump_json(
                                                                value.fills, warnings="error"
                                                            )
                                                        ).hexdigest()
                                                        == value.fills_sha
                                                    )
                                                    context_flags["diagnostic_complete"] = True
                                                except (
                                                    TypeError,
                                                    ValueError,
                                                    RuntimeError,
                                                    OSError,
                                                ):
                                                    # Keep original refusal.
                                                    context_flags["diagnostic_complete"] = False
                                        print(  # noqa: T201 -- Fixed24 booleans only; no values/IDs/hash strings or authority.
                                            "SYSTEMCLOCK_REGISTERED_CONTEXT_BOOL "
                                            + json.dumps(context_flags, sort_keys=True)
                                        )
                                    raise
                                except AuditWriteError:
                                    # Sample SAME original Clock before metadata reads/cleanup.
                                    lifetime_values["audit_failure_utc_ns"] = clock.now_utc_ns()
                                    failure_selection = intake.latest(intent)
                                    failure_answer = (
                                        None
                                        if failure_selection is None
                                        else failure_selection.answer
                                    )
                                    failure_approval = (
                                        None if failure_answer is None else failure_answer.approval
                                    )
                                    lifetime_values["latest_approval_is_original"] = (
                                        failure_approval is retained_approval
                                    )
                                    if type(failure_approval) is ApprovedOrderIntent:
                                        lifetime_values["latest_approval_valid_until_utc_ns"] = (
                                            failure_approval.valid_until_utc_ns
                                        )
                                    else:
                                        lifetime_values["diagnostic_complete"] = False
                                    print(  # noqa: T201 -- Fixed11 numeric/bool lifetime DATA only; no approval renewal/IDs/payload.
                                        "SYSTEMCLOCK_APPROVAL_LIFETIME_DIAG "
                                        + json.dumps(lifetime_values, sort_keys=True)
                                    )
                                    raise
                                if not reached:
                                    submit_elapsed = clock.monotonic_ns() - submit_started
                                    submit_after = clock.monotonic_ns()
                                    corrected_after = RepositoryClock(
                                        financial.repository
                                    ).now_utc_ns()
                                    latest = intake.latest(intent)
                                    answer = None if latest is None else latest.answer
                                    reasons = () if answer is None else answer.verdict.reason_codes
                                    print(  # noqa: T201 -- Fixed failure-only result/code/timing DATA, no payload.
                                        "SYSTEMCLOCK_SEED_RETURN_DIAG "
                                        + json.dumps(
                                            {
                                                "status": returned.status.value,
                                                "code": None
                                                if returned.code is None
                                                else returned.code.value,
                                                "order_state": None
                                                if returned.order_state is None
                                                else returned.order_state.value,
                                                "intake_refusal": None
                                                if latest is None or latest.refusal is None
                                                else latest.refusal.value,
                                                "decision": None
                                                if answer is None
                                                else answer.verdict.decision.value,
                                                "approval_present": answer is not None
                                                and answer.approval is not None,
                                                "reason_codes": [
                                                    item.value for item in reasons[:32]
                                                ],
                                                "reason_overflow": len(reasons) > 32,
                                                "submit_elapsed_ns": submit_elapsed,
                                                "submit_before_mono_ns": submit_mono,
                                                "submit_after_mono_ns": submit_after,
                                                "submit_deadline_ns": submit_deadline,
                                                "remaining_ns": submit_deadline - submit_after,
                                                "actual_utc_ns": clock.now_utc_ns(),
                                                "intent_created_utc_ns": intent.created_utc_ns,
                                                "new_observed_utc_ns": live_observed_utc,
                                                "new_top_received_mono_ns": (
                                                    live_snapshot.top_received_mono_ns
                                                ),
                                                "new_mark_received_mono_ns": (
                                                    live_snapshot.mark_received_mono_ns
                                                ),
                                                "declared_inputs_utc_ns": (
                                                    handoff_source.world.inputs.now_utc_ns
                                                ),
                                                "original_approval_valid_until_utc_ns": (
                                                    lifetime_values[
                                                        "original_approval_valid_until_utc_ns"
                                                    ]
                                                ),
                                                "corrected_before_ns": corrected_before,
                                                "corrected_after_ns": corrected_after,
                                                "phase_returns": phase_returns,
                                                "phase_overflow": phase_overflow,
                                            }
                                        )
                                    )
                        finally:
                            sys.monitoring.set_local_events(tool, code, 0)
                            sys.monitoring.register_callback(
                                tool, sys.monitoring.events.PY_START, None
                            )
                            for _label, original_code in phase_codes:
                                sys.monitoring.set_local_events(tool, original_code, 0)
                            sys.monitoring.register_callback(
                                tool, sys.monitoring.events.PY_RETURN, None
                            )
                            sys.monitoring.free_tool_id(tool)
                        assert reached == [code]
                        assert sys.monitoring.get_tool(tool) is None
                        journal = current.engine._journal
                        assert type(journal) is DbJournal
                        record = await asyncio.to_thread(journal.record, current.key)
                        assert record is not None
                        assert record.tx2_boot_id == read_boot_id()
                        assert await asyncio.to_thread(journal.dispatch_state, current.key) in {
                            "SENT",
                            "UNKNOWN",
                        }
                        raw = await asyncio.to_thread(
                            current.records._machine._plan_origin_owned, current.key
                        )
                        assert raw is not None

                        def audit_sequence(writer: WriterConnection) -> AuditHead:
                            assert writer is writer_owner._writer
                            assert writer_owner.audit_connection_is_owned(writer)
                            return AuditLog(writer, clock).verify()

                        sequence = await asyncio.to_thread(
                            writer_owner.call,
                            audit_sequence,
                            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                        )
                        return _SystemClockSourceHistory(
                            directory,
                            clock,
                            handoff_source.world,
                            record.tx2_boot_id,
                            record,
                            sha256(raw).hexdigest(),
                            sequence.sequence,
                            sequence.row_hash,
                        )

        history = asyncio.run(seed())

        # Capture the real final physical prefix AFTER original actor/worker
        # cleanup; that cleanup is allowed to append its own genuine records.
        def final_sequence(writer: WriterConnection) -> AuditHead:
            assert writer is writer_owner._writer
            assert writer_owner.audit_connection_is_owned(writer)
            return AuditLog(writer, clock).verify()

        final = writer_owner.call(final_sequence, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        history = replace(
            history,
            audit_sequence=final.sequence,
            audit_row_hash=final.row_hash,
        )
    assert writer_owner.closed
    assert history is not None
    return history


@contextmanager
def _reopen_system_clock_history(
    history: _SystemClockSourceHistory,
) -> Iterator[ExecutionStoreRuntime]:
    """Open the SAME real SQLite and original Clock, without a state reconstruction."""
    from trader.store import core_database_settings  # noqa: PLC0415
    from trader.store.runtime import ExecutionStoreRuntime  # noqa: PLC0415
    from trader.sys.power.boot import read_boot_id  # noqa: PLC0415

    assert read_boot_id() == history.boot_id
    assert (history.directory / "core.db").is_file()
    store = ExecutionStoreRuntime(history.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        store.open_writer(
            core_database_settings(history.directory, busy_timeout_ms=500),
            wait_for_dead_holder=True,
        )
        assert store.clock is history.clock
        writer_owner = store.core_writer
        grade = store.grade()

        def verify(writer: WriterConnection) -> None:
            assert writer is writer_owner._writer
            assert writer_owner.audit_connection_is_owned(writer)
            audit = AuditLog(writer, history.clock)
            head = audit.verify()
            assert head.sequence == history.audit_sequence + 1
            assert writer.query(
                "SELECT row_hash FROM audit_log WHERE seq=?", (history.audit_sequence,)
            ) == [(history.audit_row_hash,)]
            assert writer.query(
                "SELECT action,book,actor,component,prev_hash FROM audit_log WHERE seq=?",
                (head.sequence,),
            ) == [
                (
                    "SQLITE_STARTUP_GRADE",
                    "LIVE",
                    "SYSTEM",
                    "execution.store.startup",
                    history.audit_row_hash,
                )
            ]
            assert audit.payload(head.sequence) == grade.to_audit_payload()

        writer_owner.call(verify, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        yield store
    finally:
        store.close()


@contextmanager
def _system_clock_receiver(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[_Receiver, _SystemClockSourceHistory]]:
    """Keep the actual Source22 startup/owner graph, borrowing historical real SQL."""
    from tests.unit.service.test_native_recon_absence_receiver import _receiver  # noqa: PLC0415

    history = _seed_system_clock_primary_history(tmp_path / "seed", monkeypatch)
    with (
        _reopen_system_clock_history(history) as store,
        _receiver(tmp_path / "receiver", monkeypatch, preopened=(store, history.world)) as world,
    ):
        yield world, history


def test_actual_system_clock_source_adopts_prior_and_current_system_fills_once(  # noqa: C901, PLR0915 -- Keep actual historical producer, Source passes, private facts and physical custody in one lifetime.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Actual partial financial FULL precedes a later flat close; not LIVE readiness.

    The synthetic peer supplies ordinary private-read business facts. No Source
    result, plan origin, Cover, TradeRow, signing answer or readiness is donated.
    """
    from decimal import Decimal  # noqa: PLC0415

    from tests.unit.adapters.binance.test_recon_reads import _position_facts_body, sent  # noqa: PLC0415
    from trader.adapters.base.sbox_client import SignedVenueClient  # noqa: PLC0415
    from trader.adapters.base.sbox_verbs import SboxGateReader, read_request_body  # noqa: PLC0415
    from trader.adapters.binance.recon_reads import BinanceReconReads  # noqa: PLC0415
    from trader.execution.protection import CloseRole  # noqa: PLC0415
    from trader.store.repos.base import load_row  # noqa: PLC0415
    from trader.store.repos.models import FillRow  # noqa: PLC0415
    from trader.sys.venues.start import VenueStart  # noqa: PLC0415
    from trader_domain.exchange_models import OrderKind, Side  # noqa: PLC0415
    from trader_domain.exec_machine import TradeState  # noqa: PLC0415
    from trader_domain.guard_wire import MarginMode, WriteRequest, decode  # noqa: PLC0415

    with _system_clock_receiver(tmp_path, monkeypatch) as (world, history):
        store, inputs = world.risk.runtime, world.inputs
        writer_owner = store.core_writer
        assert store.clock is history.clock
        clock = history.clock
        assert type(clock) is SystemClock
        record = history.record
        assert record.client_id is not None
        assert record.quantity is not None
        assert record.side is not None
        price = history.world.intents[0].entry_price
        assert price is not None
        entry_wire = decode(WriteRequest, record.canonical_request)
        entry_envelope = entry_wire.envelope
        assert entry_envelope is not None
        assert entry_envelope.margin_type is MarginMode.ISOLATED
        margin_label = entry_envelope.margin_type.value
        target_leverage = entry_envelope.target_leverage
        assert type(target_leverage) is int
        orders: list[dict[str, object]] = []
        fills: list[dict[str, object]] = []
        signed_quantity = [record.quantity if record.side is Side.BUY else -record.quantity]

        async def scenario() -> None:  # noqa: C901, PLR0915 -- All real owners and every admitted physical job retire here.
            owner = world.factory.create(world.settings, store)
            signed_tool: int | None = None
            unknown_sends: list[CodeType] = []
            try:
                await owner.start()
                world.factory.bind(owner)
                await inputs.financial.repository.clock_source().probe_once()
                await inputs.start_execution(owner)
                assert len(world.lanes) == len(world.engines) == 1
                actual = world.lanes[0]
                source, recon = actual.local, actual.recon
                assert source._system_query is not None
                assert source._guard_binding is not None
                assert source._guard_binding_error is None
                assert type(inputs._startup) is VenueStart
                assert not inputs._startup.report.aggregate_open
                reader = recon._reads[record.scope.segment]
                assert type(reader) is BinanceReconReads
                gate = reader._reader
                assert type(gate) is SboxGateReader
                original_exchange = gate._exchange

                def order_body(
                    original: DispatchRecord,
                    order_id: int,
                    *,
                    cumulative: Decimal | None = None,
                    status: str = "FILLED",
                ) -> dict[str, object]:
                    assert original.side is not None
                    assert original.quantity is not None
                    return {
                        "symbol": original.instrument.symbol,
                        "orderId": order_id,
                        "clientOrderId": original.client_id,
                        "side": original.side.value,
                        "type": "MARKET" if original.reduce_only else "LIMIT",
                        "timeInForce": "IOC",
                        "status": status,
                        "origQty": str(original.quantity),
                        "executedQty": str(original.quantity if cumulative is None else cumulative),
                        "price": "0" if original.reduce_only else str(price),
                        "avgPrice": str(price),
                        "reduceOnly": original.reduce_only,
                        "closePosition": False,
                        "positionSide": "BOTH",
                        "time": clock.now_utc_ns() // 1_000_000,
                        "updateTime": clock.now_utc_ns() // 1_000_000,
                    }

                def fill_body(
                    original: DispatchRecord,
                    order_id: int,
                    trade_id: int,
                    *,
                    pnl: str,
                    commission: str,
                    quantity: Decimal | None = None,
                ) -> dict[str, object]:
                    assert original.side is not None
                    assert original.quantity is not None
                    return {
                        "id": trade_id,
                        "orderId": order_id,
                        "symbol": original.instrument.symbol,
                        "side": original.side.value,
                        "qty": str(original.quantity if quantity is None else quantity),
                        "price": str(price),
                        "quoteQty": str(
                            (original.quantity if quantity is None else quantity) * price
                        ),
                        "commission": commission,
                        "commissionAsset": "USDT",
                        "realizedPnl": pnl,
                        "time": clock.now_utc_ns() // 1_000_000,
                        "buyer": original.side is Side.BUY,
                        "maker": False,
                    }

                orders.append(order_body(record, 1001))
                fills.append(fill_body(record, 1001, 2001, pnl="0", commission="0.01"))

                async def exchange(
                    request: GateReadRequest, body: bytes, deadline_ns: int
                ) -> GateOutcome:
                    assert body == read_request_body(request)
                    assert clock.monotonic_ns() < deadline_ns
                    result: object
                    if request.read_id == "BN-UM-R-ALL-ORDERS":
                        result = orders
                    elif request.read_id == "BN-UM-R-OPEN-ORDERS":
                        result = [
                            row for row in orders if row["status"] in {"NEW", "PARTIALLY_FILLED"}
                        ]
                    elif request.read_id == "BN-UM-R-USER-TRADES":
                        result = fills
                    elif request.read_id == "BN-UM-R-ORDER":
                        params = dict(request.params)
                        matched = [
                            row
                            for row in orders
                            if str(row["orderId"]) == params.get("orderId")
                            or row["clientOrderId"] == params.get("origClientOrderId")
                        ]
                        if not matched:
                            return sent(
                                request.request_id,
                                {"code": -2013, "msg": "Order does not exist"},
                                400,
                            )
                        assert len(matched) == 1
                        result = matched[0]
                    elif request.read_id == "BN-UM-R-SYMBOL-CONFIG":
                        result = [
                            {
                                "symbol": record.instrument.symbol,
                                "marginType": margin_label,
                                "isAutoAddMargin": "false",
                                "leverage": target_leverage,
                                "maxNotionalValue": "INF",
                            }
                        ]
                    elif request.read_id == "BN-UM-R-POSITION-RISK":
                        row = _position_facts_body(record.instrument.symbol)
                        row.update(
                            positionAmt=str(signed_quantity[0]),
                            entryPrice=str(price) if signed_quantity[0] else "0",
                            markPrice=str(price),
                            unRealizedProfit="0",
                            notional=str(signed_quantity[0] * price),
                            updateTime=clock.now_utc_ns() // 1_000_000,
                        )
                        result = [row]
                    else:
                        return await original_exchange(request, body, deadline_ns)
                    world.requests.append(request.read_id)
                    return sent(request.request_id, result)

                # Only the external peer seam changes. Original Source/read
                # parser, pass receipts, OMS and physical callbacks all run.
                monkeypatch.setattr(gate, "_exchange", exchange)
                first = await recon.full(
                    "SYSTEM_SOURCE_PRIMARY_QUERY_FILL", boot=True, execute=False
                )
                assert first is not None
                signed_code = SignedVenueClient.write.__code__

                def lose_write_observation(actual_code: CodeType, _offset: int) -> None:
                    assert actual_code is signed_code
                    unknown_sends.append(actual_code)
                    # A real exception after original TX2; only the original
                    # dispatcher classifies it and the original Desk acts on it.
                    raise OSError("declared post-TX2 observation loss")

                available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
                assert available
                signed_tool = available[0]
                sys.monitoring.use_tool_id(signed_tool, "source-b2-original-write-loss")
                sys.monitoring.register_callback(
                    signed_tool, sys.monitoring.events.PY_START, lose_write_observation
                )
                sys.monitoring.set_local_events(
                    signed_tool, signed_code, sys.monitoring.events.PY_START
                )
                second = await recon.full(
                    "SYSTEM_SOURCE_ORIGINAL_FIRST_COVER", boot=True, execute=False
                )
                assert second is not None
                desk = source._desks[record.scope]
                covers = desk.covers()
                assert len(covers) == 1
                cover = covers[0]
                assert cover.binding.intent_id == record.key.intent_id
                assert cover.trade.entry_client_id == record.client_id
                assert cover.trade.filled_quantity == record.quantity
                assert cover.trade.first_fill_mono_ns is not None
                assert cover.trade.reduced_quantity == 0
                assert desk._checkpoint_owner is source
                quantity = cover.trade.filled_quantity - cover.trade.reduced_quantity
                original_first = cover.trade.first_fill_mono_ns
                original_deadline = cover.trade.protection_deadline_mono_ns
                await desk.emergency(cover.trade.trade_id, CloseRole.KILL)
                before_trade = cover.trade
                assert before_trade.state in {TradeState.CLOSING, TradeState.UNKNOWN}
                flight = cover.closing
                assert flight is not None
                journal = world.engines[0]._journal
                assert type(journal) is DbJournal

                def original_closing_record() -> DispatchRecord:
                    records = tuple(journal.record(key) for key in journal.load_keys())
                    selected = tuple(
                        row
                        for row in records
                        if row is not None
                        and row.client_id == flight.client_id
                        and row.kind is OrderKind.ORDER
                        and row.reduce_only
                        and row.trade_id == cover.trade.trade_id
                    )
                    assert len(selected) == 1
                    return selected[0]

                system = await asyncio.to_thread(original_closing_record)
                assert await asyncio.to_thread(journal.dispatch_state, system.key) in {
                    "SENT",
                    "UNKNOWN",
                }
                assert system.side is not cover.trade.entry_side
                assert unknown_sends
                sys.monitoring.set_local_events(signed_tool, signed_code, 0)
                sys.monitoring.register_callback(signed_tool, sys.monitoring.events.PY_START, None)
                sys.monitoring.free_tool_id(signed_tool)
                signed_tool = None

                partial_quantity = quantity / 2
                remaining_quantity = quantity - partial_quantity
                assert 0 < partial_quantity < quantity
                assert remaining_quantity > 0
                system_row = order_body(
                    system, 1002, cumulative=partial_quantity, status="PARTIALLY_FILLED"
                )
                orders.append(system_row)
                original_fill = fill_body(
                    system,
                    1002,
                    2002,
                    pnl="3.5",
                    commission="-0.01",
                    quantity=partial_quantity,
                )
                fills.append(original_fill)
                original_fill_time = original_fill["time"]
                signed_quantity[0] = (
                    remaining_quantity if record.side is Side.BUY else -remaining_quantity
                )
                prior_started, prior_mono = clock.monotonic_ns(), clock.monotonic_ns()
                prior_pass = await recon.full(
                    "SYSTEM_SOURCE_GENUINE_PARTIAL_PRIOR_FULL", boot=True, execute=False
                )
                assert prior_pass is not None
                prior_elapsed = clock.monotonic_ns() - prior_started
                assert clock.monotonic_ns() > prior_mono
                prior_trade = cover.trade
                assert prior_trade.state is not TradeState.CLOSED

                def partial_cause(writer: WriterConnection) -> tuple[FillRow, int, int, str]:
                    assert writer is writer_owner._writer
                    assert writer_owner.audit_connection_is_owned(writer)
                    assert not writer.transaction_active
                    audit = AuditLog(writer, clock)
                    audit.verify()
                    key = (
                        system.scope.venue_id.value,
                        system.instrument.segment.value,
                        system.instrument.symbol,
                        "2002",
                    )
                    row = load_row(writer, FillRow, key, clock)
                    assert row is not None
                    assert row.trade_ref == cover.trade.trade_id
                    assert row.qty == partial_quantity
                    assert row.realized_pnl == Decimal("3.5")
                    assert row.commission == Decimal("-0.01")
                    physical = writer.query(
                        "SELECT audit_seq FROM fill WHERE venue_id=? AND venue=? "
                        "AND symbol=? AND trade_id=?",
                        key,
                    )
                    assert len(physical) == 1
                    sequence = physical[0][0]
                    assert type(sequence) is int
                    markers = writer.query(
                        "SELECT seq FROM audit_log WHERE action=? AND seq>? ORDER BY seq LIMIT 1",
                        ("reconciliation.native.full_pass", sequence),
                    )
                    assert len(markers) == 1
                    marker_sequence = markers[0][0]
                    assert type(marker_sequence) is int
                    publication = source._financial_store._read(writer)
                    assert publication is not None
                    marker = audit.payload(marker_sequence)
                    assert marker["financial_after_sha256"] == publication.sha256
                    assert publication.sha256 == inputs.financial.repository._digest
                    snapshots = system_orders_for(journal)
                    assert snapshots is not None
                    current = snapshots.current_pending(writer, system)
                    assert current.state is OrderState.PARTIALLY_FILLED
                    assert current.cumulative_quantity == partial_quantity
                    return row, sequence, marker_sequence, publication.sha256

                old_fill, old_sequence, old_marker, old_financial = await asyncio.to_thread(
                    writer_owner.call,
                    partial_cause,
                    wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
                # The next complete packet retains the original old trade facts.
                # It supplies neither prior Source membership nor a close receipt.
                system_row.update(status="FILLED", executedQty=str(quantity))
                fills.append(
                    fill_body(
                        system,
                        1002,
                        2003,
                        pnl="4",
                        commission="-0.01",
                        quantity=remaining_quantity,
                    )
                )
                signed_quantity[0] = Decimal(0)
                assert original_fill["time"] == original_fill_time
                final_started, final_mono = clock.monotonic_ns(), clock.monotonic_ns()
                final_pass = await recon.full(
                    "SYSTEM_SOURCE_CLOSE_WITH_GENUINE_PRIOR_FULL_FILL", boot=True, execute=False
                )
                assert final_pass is not None
                final_elapsed = clock.monotonic_ns() - final_started
                final_real_elapsed = clock.monotonic_ns() - final_mono
                assert final_real_elapsed > 0
                with capsys.disabled():
                    print(  # noqa: T201 -- Fixed timing DATA only; no payload or authority.
                        "SYSTEMCLOCK_B3_TIMING "
                        + json.dumps(
                            {
                                "old_causes": 1,
                                "prior_ns": prior_elapsed,
                                "final_ns": final_elapsed,
                                "final_clock_ns": final_real_elapsed,
                            }
                        )
                    )
                # This is the functional subject, not a guessed refusal string.
                # Either original partial adoption or later historical adoption
                # must preserve exactly-once identities and all original policy.
                assert cover.trade.state is TradeState.CLOSED
                assert cover.trade.reduced_quantity == quantity
                assert cover.trade.open_quantity == 0
                assert cover.trade.first_fill_mono_ns == original_first
                assert cover.trade.protection_deadline_mono_ns == original_deadline
                assert cover.trade.fill_ids.count(("1002", "2002")) == 1
                assert cover.trade.fill_ids.count(("1002", "2003")) == 1
                assert cover.trade.fill_ids[: len(prior_trade.fill_ids)] == prior_trade.fill_ids
                assert source._physical_pass is None
                assert source._captured_pass is None
                assert source._owned_jobs is not None
                assert not source._owned_jobs.uncollected
                assert desk._native_recon_prepared == {}
                assert not desk._locks[cover.trade.trade_id].locked()

                def final_causes(writer: WriterConnection) -> None:
                    assert writer is writer_owner._writer
                    assert writer_owner.audit_connection_is_owned(writer)
                    assert not writer.transaction_active
                    audit = AuditLog(writer, clock)
                    audit.verify()
                    rows: list[FillRow] = []
                    sequences: list[int] = []
                    for identity in ("2002", "2003"):
                        key = (
                            system.scope.venue_id.value,
                            system.instrument.segment.value,
                            system.instrument.symbol,
                            identity,
                        )
                        row = load_row(writer, FillRow, key, clock)
                        assert row is not None
                        assert row.trade_ref == cover.trade.trade_id
                        rows.append(row)
                        found = writer.query(
                            "SELECT audit_seq FROM fill WHERE venue_id=? AND venue=? "
                            "AND symbol=? AND trade_id=?",
                            key,
                        )
                        assert len(found) == 1
                        sequence = found[0][0]
                        assert type(sequence) is int
                        sequences.append(sequence)
                    assert rows[0] == old_fill
                    assert sequences[0] == old_sequence
                    assert rows[1].qty == remaining_quantity
                    assert rows[1].realized_pnl == Decimal(4)
                    assert rows[1].commission == Decimal("-0.01")
                    assert sum(row.qty for row in rows) == quantity
                    first_pnl, last_pnl = rows[0].realized_pnl, rows[1].realized_pnl
                    first_fee, last_fee = rows[0].commission, rows[1].commission
                    assert first_pnl is not None
                    assert last_pnl is not None
                    assert first_fee is not None
                    assert last_fee is not None
                    assert first_pnl + last_pnl == Decimal("7.5")
                    assert first_fee + last_fee == Decimal("-0.02")
                    assert writer.query(
                        "SELECT COUNT(*) FROM fill WHERE venue_id=? AND venue=? "
                        "AND symbol=? AND client_id=?",
                        (
                            system.scope.venue_id.value,
                            system.instrument.segment.value,
                            system.instrument.symbol,
                            system.client_id,
                        ),
                    ) == [(2,)]
                    markers = writer.query(
                        "SELECT seq FROM audit_log WHERE action=? AND seq>? ORDER BY seq",
                        ("reconciliation.native.full_pass", old_marker),
                    )
                    assert len(markers) == 1
                    final_marker = markers[0][0]
                    assert type(final_marker) is int
                    assert old_sequence < old_marker < sequences[1] < final_marker
                    marker = audit.payload(final_marker)
                    assert set(marker) == {
                        "format",
                        "native_pass_sha256",
                        "financial_before_sha256",
                        "financial_after_sha256",
                        "position_absence_effects",
                    }
                    assert marker["financial_before_sha256"] == old_financial
                    publication = source._financial_store._read(writer)
                    assert publication is not None
                    assert marker["financial_after_sha256"] == publication.sha256
                    assert publication.sha256 == inputs.financial.repository._digest
                    snapshots = system_orders_for(journal)
                    assert snapshots is not None
                    current = snapshots.current_pending(writer, system)
                    assert current.state is OrderState.FILLED
                    assert current.cumulative_quantity == quantity

                await asyncio.to_thread(
                    writer_owner.call,
                    final_causes,
                    wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
                assert not inputs._startup.report.aggregate_open
            finally:
                if signed_tool is not None:
                    sys.monitoring.set_local_events(
                        signed_tool, SignedVenueClient.write.__code__, 0
                    )
                    sys.monitoring.register_callback(
                        signed_tool, sys.monitoring.events.PY_START, None
                    )
                    sys.monitoring.free_tool_id(signed_tool)
                inputs.revoke()
                try:
                    await inputs.quiesce()
                finally:
                    await owner.reap()
                    await world.opener.close()
                    await world.profile.close()
                    assert owner.physical_reaped
                    assert owner.disposal_ready

        asyncio.run(scenario())
