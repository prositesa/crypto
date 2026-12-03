"""Mode selection over actual configured Runtime routes, never native authority.

The original HUMAN/STATUS/account/PROBE fixture supplies each route unchanged.
Selection itself issues no call, appends no journal row and changes no setting.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import discussion_builders as answers
from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Existing short owned Unix-path fixture.
from tests.unit.brain.test_admin import request as admin_request
from tests.unit.config.support import HUMAN, row
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Existing actual STATUS fixture.
from tests.unit.service.paper_v3_fixture import _p9_59_world as world
from tests.unit.service.paper_v3_fixture import _p9_122_accepted_probe, drive, production_world
from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.ensemble_modes import (
    EnsembleModeHold,
    EnsembleSelection,
    select_ensemble_mode,
)
from trader.config.brain_keys import (
    AI_EARLY_CADENCE_S,
    DEBATE_ROUNDS,
    ENSEMBLE_POOL_MIN_OK,
    EnsembleMode,
)
from trader.sys.service.brain_cycle import cycle_policy, ensemble_policy
from trader_domain import brain_adminwire as aw
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ensemble import (
    DEFAULT_CHAINS,
    DecisionSource,
    EnsemblePolicy,
    NoDecision,
    NoDecisionReason,
    Quorum,
    RoleRouting,
    SeatState,
    decide_quorum,
    discussion_outcome,
)
from trader_domain.brain_outputs import DecisionAction
from trader_domain.brain_records import (
    AdminVerb,
    AiCallPlannedRecord,
    AiDispatchRecordV3,
    BaselineCohortRecord,
    CycleSkippedRecord,
    CycleStartedRecordV3,
    DecisionRecordV3,
    EpisodeOpenedRecord,
)

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from tests.unit.service.paper_v3_fixture import _P9ProducerWorld4 as ProducerWorld
    from trader.agent.brain.routing import DecisionRoute, ForecastRoute
    from trader_domain.clock import ClockBracketRead


P = ProviderId.CLAUDE_CLI
Q = ProviderId.CODEX_CLI
R = ProviderId.GROK_CLI
ROLES = (Role.BULL, Role.BEAR, Role.RISK, Role.FINAL)


@dataclass(frozen=True)
class CapturedRoutes:
    forecasts: tuple[ForecastRoute, ...]
    decisions: Mapping[Role, tuple[DecisionRoute, ...]]
    states: Mapping[ProviderId, SeatState]


def capture(given: ProducerWorld) -> CapturedRoutes:
    forecasts = given.runtime.forecast_routes()
    decisions = {role: given.runtime.decision_routes(role) for role in ROLES}
    accounts = AccountBook(given.journal.replay())
    states: dict[ProviderId, SeatState] = {}
    # Existing DiscussionEngine._routes exact-account plan join. No caller
    # invents a plan from route metadata, which does not carry one.
    for routes in decisions.values():
        for route in routes:
            current = accounts.current(route.provider_id, given.clock.now_utc_ns())
            assert current is not None
            assert current.account_id == route.account_id
            account = accounts.account(route.provider_id, route.account_id)
            assert account is not None
            states[route.provider_id] = SeatState(ready=True, plan=account.plan)
    return CapturedRoutes(forecasts, decisions, states)


def choose(
    mode: str, routing: RoleRouting, policy: EnsemblePolicy, captured: CapturedRoutes
) -> EnsembleSelection | EnsembleModeHold:
    return select_ensemble_mode(
        mode,
        routing=routing,
        policy=policy,
        forecast_routes=captured.forecasts,
        decision_routes=captured.decisions,
        seat_states=captured.states,
    )


def test_single_uses_configured_final_order_and_actual_role_models_without_a_call(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with production_world(tmp_path, owned_status_files) as (given, _, _, _):
            captured = capture(given)
            prefix, generation = given.journal.replay(), given.files.current_digest
            policy = ensemble_policy(given.files, cycle_policy(given.files))[2]
            assert captured.forecasts[0].provider_id is P
            assert Q in {route.provider_id for route in captured.forecasts}
            routing = RoleRouting({**DEFAULT_CHAINS, Role.FINAL: (R, Q, P)})
            assert R not in {route.provider_id for route in captured.decisions[Role.FINAL]}
            selected = choose(EnsembleMode.SINGLE.value, routing, policy, captured)
            assert isinstance(selected, EnsembleSelection)
            assert selected.mode == "SINGLE"
            assert selected.single_provider is Q
            assert selected.configured_policy is policy
            assert replace(selected.effective_policy, debate_rounds=policy.debate_rounds) == policy
            assert selected.effective_policy.debate_rounds == 1
            assert selected.forecast_routes == tuple(
                route for route in captured.forecasts if route.provider_id is Q
            )
            assert selected.forecast_routes[0] is next(
                route for route in captured.forecasts if route.provider_id is Q
            )
            assert selected.routing.forecasters == frozenset({Q})
            for role in ROLES:
                (route,) = selected.decision_routes[role]
                original = next(
                    route for route in captured.decisions[role] if route.provider_id is Q
                )
                assert route is original
                assert selected.routing.chain(role, captured.states) == (Q,)
                forecast = selected.forecast_routes[0]
                assert (route.account_id, route.activation_sha256, route.context_generation) == (
                    forecast.account_id,
                    forecast.activation_sha256,
                    forecast.context_generation,
                )
            assert given.journal.replay() == prefix
            assert given.files.current_digest == generation
            assert all(channel.sent.empty() for channel in given.channels.values())

    asyncio.run(run())


def test_single_requires_real_risk_and_one_side_and_honours_forecaster_scope(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with production_world(tmp_path, owned_status_files) as (given, _, _, _):
            captured = capture(given)
            policy = ensemble_policy(given.files, cycle_policy(given.files))[2]
            routing = RoleRouting({**DEFAULT_CHAINS, Role.FINAL: (Q, P)})
            prefix = given.journal.replay()
            for missing in ((Role.RISK,), (Role.BULL, Role.BEAR)):
                filtered = {
                    role: tuple(
                        route
                        for route in routes
                        if role not in missing or route.provider_id is not Q
                    )
                    for role, routes in captured.decisions.items()
                }
                selected = choose("SINGLE", routing, policy, replace(captured, decisions=filtered))
                assert isinstance(selected, EnsembleSelection)
                assert selected.single_provider is P
            for side in (Role.BULL, Role.BEAR):
                filtered = {**captured.decisions, side: ()}
                selected = choose("SINGLE", routing, policy, replace(captured, decisions=filtered))
                assert isinstance(selected, EnsembleSelection)
                assert selected.single_provider is Q
                assert selected.routing.chains[side] == ()
            limited = RoleRouting(routing.chains, forecasters=frozenset({P}))
            selected = choose("SINGLE", limited, policy, captured)
            assert isinstance(selected, EnsembleSelection)
            assert selected.single_provider is P
            held = choose("SINGLE", RoleRouting({Role.FINAL: (R,)}), policy, captured)
            assert held == EnsembleModeHold("ENSEMBLE_SINGLE_SCOPE_UNAVAILABLE")
            assert choose("CONSENSUS", routing, policy, captured) == EnsembleModeHold(
                "ENSEMBLE_MODE_UNKNOWN"
            )
            assert choose("SINGLE", routing, policy, replace(captured, forecasts=())) == (
                EnsembleModeHold("ENSEMBLE_FORECAST_UNAVAILABLE")
            )
            assert given.journal.replay() == prefix

    asyncio.run(run())


def test_multi_preserves_routes_and_human_limits_discussion_keeps_identity(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with production_world(tmp_path, owned_status_files) as (given, _, _, _):
            captured = capture(given)
            routing = RoleRouting()
            policy = ensemble_policy(given.files, cycle_policy(given.files))[2]
            prefix = given.journal.replay()
            multi = choose(EnsembleMode.MULTI.value, routing, policy, captured)
            discussion = choose(EnsembleMode.DISCUSSION.value, routing, policy, captured)
            assert isinstance(multi, EnsembleSelection)
            assert isinstance(discussion, EnsembleSelection)
            assert multi.forecast_routes is discussion.forecast_routes is captured.forecasts
            assert multi.routing is discussion.routing is routing
            assert multi.single_provider is discussion.single_provider is None
            assert multi.configured_policy is discussion.configured_policy is policy
            assert discussion.effective_policy is policy
            assert multi.effective_policy.debate_rounds == 1
            assert replace(multi.effective_policy, debate_rounds=policy.debate_rounds) == policy
            for role in ROLES:
                assert multi.decision_routes[role] is captured.decisions[role]
                assert discussion.decision_routes[role] is captured.decisions[role]
                assert multi.routing.chain(role, captured.states) == routing.chain(
                    role, captured.states
                )
            assert given.journal.replay() == prefix

    asyncio.run(run())


def test_one_provider_keeps_actual_two_round_setting_min_ok_and_existing_quorum_veto(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        rows = (
            row(DEBATE_ROUNDS, "2", actor=HUMAN),
            row(ENSEMBLE_POOL_MIN_OK, "2", actor=HUMAN),
        )
        async with world(tmp_path, owned_status_files, extra_rows=rows) as given:
            captured = capture(given)
            policy = ensemble_policy(given.files, cycle_policy(given.files))[2]
            assert policy.debate_rounds == policy.min_ok == 2
            selected = choose("SINGLE", RoleRouting(), policy, captured)
            assert isinstance(selected, EnsembleSelection)
            assert selected.single_provider is P
            assert selected.configured_policy is policy
            assert selected.effective_policy.min_ok == 2
            assert selected.effective_policy.debate_rounds == 1
            assert replace(selected.effective_policy, debate_rounds=2) == policy
            for role in (Role.FINAL, Role.RISK, Role.BULL):
                assert selected.routing.chain(role, captured.states) == (P,)
            # Structured synthetic answers exercise the unchanged pure quorum;
            # none are journal records or evidence of native/financial calls.
            scope = selected.forecast_routes[0]
            final = answers.role_answer(Role.FINAL, P, answers.ruling(), account=scope.account_id)
            bull = answers.role_answer(
                Role.BULL, P, answers.advice("BULL"), account=scope.account_id
            )
            risk = answers.role_answer(
                Role.RISK, P, answers.advice("RISK", "HOLD", "BLOCKING"), account=scope.account_id
            )
            quorum = decide_quorum(
                (final, bull, risk), pack_ref=answers.PACK_REF, symbol=answers.SYMBOL
            )
            assert isinstance(quorum, Quorum)
            veto = discussion_outcome(
                (final, bull, risk), pack_ref=answers.PACK_REF, symbol=answers.SYMBOL
            )
            assert veto.action is DecisionAction.NO_TRADE
            assert veto.source is DecisionSource.SYSTEM
            assert decide_quorum(
                (final, bull), pack_ref=answers.PACK_REF, symbol=answers.SYMBOL
            ) == (NoDecision(NoDecisionReason.AI_UNAVAILABLE))
            assert decide_quorum(
                (final, risk), pack_ref=answers.PACK_REF, symbol=answers.SYMBOL
            ) == (NoDecision(NoDecisionReason.AI_UNAVAILABLE))
            multi = choose("MULTI", RoleRouting(), policy, captured)
            discussion = choose("DISCUSSION", RoleRouting(), policy, captured)
            assert isinstance(multi, EnsembleSelection)
            assert isinstance(discussion, EnsembleSelection)
            assert multi.effective_policy.debate_rounds == 1
            assert discussion.effective_policy is policy
            assert policy.debate_rounds == 2

    asyncio.run(run())


def test_actual_human_write_withdraws_canaries_and_stale_forecast_cannot_fill_roles(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with production_world(tmp_path, owned_status_files) as (given, _, _, _):
            captured = capture(given)
            original = ensemble_policy(given.files, cycle_policy(given.files))[2]
            assert original.debate_rounds == 1
            assert given.runtime.settings.configured_cadence_s == 1800
            assert isinstance(
                choose("SINGLE", RoleRouting(), original, captured), EnsembleSelection
            )
            before = given.files.current_digest
            reply = given.status_owner.controller.handle(
                aw.AdminWriteV2(
                    v=2,
                    request_id="mode-canary-withdrawal-DATA",
                    verb=AdminVerb.CYCLE_SET,
                    device_id="synthetic-human-device",
                    provider_id=None,
                    if_settings_sha256=before,
                    changes=(aw.SettingChangeV2(key=AI_EARLY_CADENCE_S.name, value=1200),),
                )
            )
            assert isinstance(reply, aw.AdminStateV2)
            assert reply.state == "APPLIED"
            assert given.files.current_digest != before
            assert given.runtime.settings.configured_cadence_s == 1200
            assert given.runtime.forecast_routes() == ()
            assert all(given.runtime.decision_routes(role) == () for role in ROLES)
            prefix = given.journal.replay()
            withdrawn = capture(given)
            selected = choose(
                "SINGLE",
                RoleRouting(),
                original,
                replace(withdrawn, forecasts=captured.forecasts),
            )
            assert selected == EnsembleModeHold("ENSEMBLE_SINGLE_SCOPE_UNAVAILABLE")
            assert given.journal.replay() == prefix
            assert all(channel.sent.empty() for channel in given.channels.values())

    asyncio.run(run())


def test_single_boundary_keeps_the_selected_account_through_the_durable_decision(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with production_world(
            tmp_path, owned_status_files, ensemble_mode=EnsembleMode.SINGLE, native_invocations=True
        ) as (given, cycle, pack, boundary):
            current = capture(given)
            expected = next(route for route in current.forecasts if route.provider_id is P)
            assert any(route.provider_id is Q for route in current.forecasts)

            def before_receiving_the_forecast() -> None:
                (start,) = (
                    row.record
                    for row in given.journal.replay()
                    if isinstance(row.record, CycleStartedRecordV3)
                )
                assert start.original_ensemble_mode == "SINGLE"
                assert start.providers == (P,)
                scope = start.original_single_scope
                assert scope is not None
                assert (
                    scope.provider_id,
                    scope.account_id,
                    scope.activation_sha256,
                    scope.context_generation,
                    scope.forecast_model_id,
                ) == (
                    expected.provider_id,
                    expected.account_id,
                    expected.activation_sha256,
                    expected.context_generation,
                    expected.model_id,
                )

            completed = await drive(
                given,
                cycle,
                pack,
                boundary,
                mode="no_trade",
                after_first_forecast=before_receiving_the_forecast,
            )
            records = {row.record_hash: row.record for row in given.journal.replay()}
            (decision_hash,) = completed.result.decision_record_hashes
            decision = records[decision_hash]
            assert isinstance(decision, DecisionRecordV3)
            assert decision.original_ensemble_mode == "SINGLE"
            assert decision.outcome.action is DecisionAction.NO_TRADE
            opened = records[decision.episode_opened_record_hash]
            assert isinstance(opened, EpisodeOpenedRecord)
            started = records[opened.started_record_hash]
            assert isinstance(started, CycleStartedRecordV3)
            assert opened.original_ensemble_mode == started.original_ensemble_mode
            assert opened.original_single_scope == started.original_single_scope
            scope = opened.original_single_scope
            assert scope is not None
            debits = tuple(
                row
                for row in records.values()
                if isinstance(row, AiDispatchRecordV3) and row.cycle_id == started.cycle_id
            )
            assert {row.role for row in debits} >= {Role.FORECASTER, Role.RISK, Role.FINAL}
            assert {row.role for row in debits} & {Role.BULL, Role.BEAR}
            for debit in debits:
                assert (debit.provider_id, debit.account_id, debit.context_generation) == (
                    P,
                    scope.account_id,
                    scope.context_generation,
                )
                assert debit.model_id == scope.model_for(debit.role)

    asyncio.run(run())


async def _leave_only_grok_forecast(given: ProducerWorld) -> None:
    for provider in (P, Q):
        disabled = given.status_owner.controller.handle(
            admin_request(
                given.files, verb=AdminVerb.PROVIDER_DISABLE, provider=provider, changes=()
            )
        )
        assert isinstance(disabled, aw.AdminStateV2)
        assert disabled.state == "APPLIED"
    account = AccountBook.of(given.journal).current(R, given.clock.now_utc_ns())
    assert account is not None
    await _p9_122_accepted_probe(given, R, account.account_id, index=3)
    assert tuple(route.provider_id for route in given.runtime.forecast_routes()) == (R,)
    assert given.runtime.decision_routes(Role.FINAL) == ()


@pytest.mark.parametrize(
    ("mode", "reason"),
    [
        pytest.param(EnsembleMode.DISCUSSION, "ENSEMBLE_FORECAST_UNAVAILABLE", id="no-ready-route"),
        pytest.param(EnsembleMode.SINGLE, "ENSEMBLE_SINGLE_SCOPE_UNAVAILABLE", id="single-hold"),
    ],
)
def test_actual_timed_skip_precedes_window_capture_when_no_route_is_admitted(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: EnsembleMode,
    reason: str,
) -> None:
    async def run() -> None:
        async with production_world(
            tmp_path, owned_status_files, ensemble_mode=mode, native_invocations=True
        ) as (given, cycle, pack, boundary):
            if mode is EnsembleMode.SINGLE:
                await _leave_only_grok_forecast(given)
            else:
                predict_only = given.status_owner.controller.handle(
                    admin_request(
                        given.files,
                        changes=(aw.SettingChangeV2(key="ai.book", value="PREDICT_ONLY"),),
                    )
                )
                assert isinstance(predict_only, aw.AdminStateV2)
                assert predict_only.state == "APPLIED"
                assert given.runtime.forecast_routes() == ()

            before = given.journal.replay()
            attempted: list[int] = []

            def unavailable_bracket() -> ClockBracketRead:
                attempted.append(given.clock.monotonic_ns())
                raise OSError("declared unavailable clock bracket DATA")

            with monkeypatch.context() as blocked:
                blocked.setattr(given.clock, "read_bracket", unavailable_bracket)
                result = await cycle.run_boundary(boundary)
            assert result.state == "CAPABILITY_UNAVAILABLE"
            assert result.handoff_reason == reason
            assert attempted == []
            after = given.journal.replay()
            assert after[: len(before)] == before
            added = tuple(row.record for row in after[len(before) :])
            (cohort,) = (row for row in added if isinstance(row, BaselineCohortRecord))
            assert cohort.boundary_exch_ms == boundary
            assert cohort.pack_sha256 == pack.content_sha256()
            (skipped,) = (row for row in added if isinstance(row, CycleSkippedRecord))
            assert skipped.cycle_id == result.cycle_id
            assert skipped.reason_codes == (f"CORE.{reason}", "NTC.AI_UNAVAILABLE")
            assert added.index(cohort) < added.index(skipped)
            assert not any(
                isinstance(row, (CycleStartedRecordV3, AiCallPlannedRecord, AiDispatchRecordV3))
                for row in added
            )

    asyncio.run(run())
