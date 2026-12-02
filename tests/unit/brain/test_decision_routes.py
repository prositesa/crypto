"""Decision seats use actual Core-owned facts; unit DATA proves no native authority."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain import record_builders as old
from tests.unit.brain.test_admin_accounts import add, moved
from tests.unit.brain.test_budget import P, debit, policy
from tests.unit.brain.test_runtime import TREE, Channel
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Explicit existing native-file fixture, not altered shared defaults.
from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.routing import DecisionRoute
from trader.agent.brain.runtime import (
    AccountOperationHeldError,
    BrainRuntime,
    InstallationHeldError,
    RuntimeRefusedError,
    Session,
)
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_records import (
    AdminVerb,
    BrainAdminRecord,
    DisabledReason,
    ProviderBookState,
    ProviderStateRecord,
    SwitchReason,
)
from trader_domain.brain_specs import CLAUDE_SPEC
from trader_domain.brain_wire import (
    AccountOperationReportV1,
    BrainReason,
    CallPurpose,
    ProviderStatusReport,
)
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


@dataclass
class InstallationData:
    """Declared installation port substitute over synthetic tree DATA only."""

    clock: ManualClock
    held: bool = False

    def check(self, _provider: ProviderId) -> None:
        if self.held:
            raise InstallationHeldError


class OperationData:
    held = False

    def check_provider_idle(self, _provider: ProviderId) -> None:
        if self.held:
            raise AccountOperationHeldError

    def retire_provider(self, _provider: ProviderId) -> None:
        pass

    def observe_runner_report(self, _session: Session, _report: AccountOperationReportV1) -> None:
        pass


@dataclass(frozen=True)
class RouteData:
    runtime: BrainRuntime
    journal: BrainJournal
    clock: ManualClock
    channel: Channel
    connected: status_data.CompletedData
    installation: InstallationData
    status_owner: status_data.StatusOwnerData


@asynccontextmanager
async def ready(
    tmp_path: Path,
    context_root: Path,
    *,
    charter: bool = True,
    final_model: str = old.MODEL,
) -> AsyncIterator[RouteData]:
    clock = ManualClock(old.AT_NS)
    directory = tmp_path / "journal"
    directory.mkdir(mode=0o700)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        specs = {P: replace(CLAUDE_SPEC, tree_sha256=TREE)}
        runtime = BrainRuntime(
            journal,
            clock,
            policy(),
            specs,
            {(P, "forecaster"): old.MODEL, (P, "advisor"): old.MODEL, (P, "final"): final_model},
            prompt_guard=lambda _text: False,
            charter_hash=(lambda: "c" * 64) if charter else None,
        )
        installation = InstallationData(clock)
        runtime._bind_installation(installation)
        runtime._installation_resume(installation, specs, frozenset({P}))
        async with status_data.owned_runtime(runtime, context_root, tmp_path) as status_owner:
            channel = Channel(journal)
            connected = await status_owner.connect(channel)
            assert runtime.decision_routes(Role.FINAL) == ()
            await runtime.start()
            job = connected.probe(clock)
            future = runtime.submit(job)
            await asyncio.wait_for(channel.sent.get(), WAIT_S)
            receipt = runtime.receive(connected.session, connected.answer(clock, job))
            assert await future is receipt
            yield RouteData(runtime, journal, clock, channel, connected, installation, status_owner)


def test_actual_status_activation_model_canary_facts_produce_read_only_role_routes(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files) as data:
            before, budget = data.journal.tip, data.runtime.budget.view(P)
            with pytest.raises(RuntimeRefusedError) as invalid:
                # Deliberately non-native external input.
                data.runtime.decision_routes("FINAL")  # type: ignore[arg-type]
            assert invalid.value.code == "NATIVE_ROLE_REQUIRED"
            for role in Role:
                routes = data.runtime.decision_routes(role)
                assert len(routes) == 1
                route = routes[0]
                assert route.provider_id is P
                assert route.account_id == data.connected.account
                assert route.model_id == old.MODEL
                assert route.context_generation >= 1
                assert route.activation_sha256 != TREE
            assert data.runtime.budget.view(P) == budget
            assert data.journal.tip == before
            assert data.channel.sent.empty()
            await data.runtime.close()
            assert data.runtime.decision_routes(Role.FINAL) == ()

    asyncio.run(run())


def test_actual_charter_owner_is_required_even_after_a_completed_canary(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files, charter=False) as data:
            assert data.runtime.decision_routes(Role.FINAL) == ()
            assert data.runtime.decision_routes(Role.FORECASTER) == ()

    asyncio.run(run())


def test_role_group_model_needs_its_own_canary_not_another_configured_model(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files, final_model="claude-opus-4-5") as data:
            assert data.runtime.decision_routes(Role.FINAL) == ()
            assert len(data.runtime.decision_routes(Role.BULL)) == 1
            assert len(data.runtime.decision_routes(Role.FORECASTER)) == 1

    asyncio.run(run())


@pytest.mark.parametrize("withdrawn", ["session", "completed_status"])
def test_route_withdraws_after_actual_session_detach_or_negative_status(
    tmp_path: Path, owned_status_files: Path, withdrawn: str
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files) as data:
            assert len(data.runtime.decision_routes(Role.FINAL)) == 1
            session = data.connected.session
            if withdrawn == "session":
                data.runtime.detach(session)
                with pytest.raises(RuntimeRefusedError) as unavailable:
                    data.runtime.runner_session(P)
                assert unavailable.value.code == "RUNNER_UNAVAILABLE"
            else:
                data.runtime.status(
                    session,
                    ProviderStatusReport(
                        provider_id=P,
                        account_id=data.connected.account,
                        installed=True,
                        cli_version=session.hello.cli_version,
                        tree_sha256=session.hello.tree_sha256,
                        version_ok=True,
                        signed_in=False,
                        auth_method=None,
                        reason=BrainReason.NOT_SIGNED_IN,
                        observed_utc_ns=data.clock.now_utc_ns(),
                    ),
                )
                assert data.runtime.runner_session(P) is session
                state = data.runtime.book.state_record(P, data.connected.account)
                assert state is not None
                assert state.state is ProviderBookState.OK
                with pytest.raises(RuntimeRefusedError) as missing:
                    data.runtime._completed_status(session, data.connected.account)
                assert missing.value.code == "SIGNED_IN_CONTEXT_REQUIRED"
            assert data.runtime.decision_routes(Role.FINAL) == ()

    asyncio.run(run())


def test_current_account_and_generation_are_read_from_the_actual_journal(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files) as data:
            original = data.runtime.decision_routes(Role.FINAL)[0]
            spare = add(data.status_owner.controller)
            moved(data.journal, data.clock, spare, ProviderBookState.OK)
            before = AccountBook.of(data.journal)
            account = before.account(P, spare)
            assert account is not None
            assert data.runtime.decision_routes(Role.FINAL) == (original,)
            # Explicit reducer DATA isolates a fresh AccountBook read from the
            # runtime's separate switch-cache retirement. It grants no sign-in,
            # canary, native operation or admission authority to the spare account.
            candidate = BrainAdminRecord(
                at_utc_ns=data.clock.now_utc_ns(),
                verb=AdminVerb.ACCOUNT_ACTIVATE,
                actor="HUMAN",
                device_id="synthetic-route-activation-reducer-DATA",
                provider_id=P,
                account_id=spare,
                before_sha256=before.digest(),
                after_sha256="0" * 64,
                terms_status=account.terms_status,
                switch_reason=SwitchReason.BLOCKED,
                code_chars=None,
            )
            fields = {**candidate.body(), "after_sha256": before.with_record(candidate).digest()}
            entry = data.journal.append(BrainAdminRecord.model_validate(fields, strict=True))
            current = AccountBook.of(data.journal).current(P, data.clock.now_utc_ns())
            assert current is not None
            assert current.account_id == spare
            assert current.generation == original.context_generation + 1
            assert current.record_hash == entry.record_hash != original.activation_sha256
            assert data.runtime.runner_session(P) is data.connected.session
            status = data.runtime._completed_status(data.connected.session, original.account_id)
            assert status.signed_in is True
            assert data.runtime.decision_routes(Role.FINAL) == ()

    asyncio.run(run())


def test_installation_and_account_operation_holds_are_rechecked_on_each_read(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files) as data:
            assert len(data.runtime.decision_routes(Role.FINAL)) == 1
            data.installation.held = True
            assert data.runtime.decision_routes(Role.FINAL) == ()
            data.installation.held = False
            assert len(data.runtime.decision_routes(Role.FINAL)) == 1
            operations = OperationData()
            data.runtime.bind_account_operation_retirement(operations)
            operations.held = True
            assert data.runtime.decision_routes(Role.FINAL) == ()
            operations.held = False
            assert len(data.runtime.decision_routes(Role.FINAL)) == 1

    asyncio.run(run())


@pytest.mark.parametrize(
    "state",
    [ProviderBookState.DISABLED, ProviderBookState.UNAVAILABLE, ProviderBookState.NOT_INSTALLED],
)
def test_current_provider_state_cannot_be_seated(
    tmp_path: Path, owned_status_files: Path, state: ProviderBookState
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files) as data:
            data.journal.append(
                ProviderStateRecord(
                    at_utc_ns=data.clock.now_utc_ns(),
                    provider_id=P,
                    account_id=data.connected.account,
                    previous=ProviderBookState.OK,
                    state=state,
                    until_utc_ns=None,
                    disabled_reason=DisabledReason.USER
                    if state is ProviderBookState.DISABLED
                    else None,
                    cause=None,
                    consecutive_faults=0,
                )
            )
            assert data.runtime.decision_routes(Role.FINAL) == ()

    asyncio.run(run())


def test_current_cooldown_uses_its_durable_state_deadline(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files) as data:
            assert len(data.runtime.decision_routes(Role.FINAL)) == 1
            # Synthetic recorded state, not a new policy-duration measurement.
            deadline = debit(data.clock).deadline_utc_ns
            data.journal.append(
                ProviderStateRecord(
                    at_utc_ns=data.clock.now_utc_ns(),
                    provider_id=P,
                    account_id=data.connected.account,
                    previous=ProviderBookState.OK,
                    state=ProviderBookState.ERROR,
                    until_utc_ns=deadline,
                    disabled_reason=None,
                    cause=BrainReason.CLI_ERROR,
                    consecutive_faults=3,
                )
            )
            assert data.runtime.decision_routes(Role.FINAL) == ()
            data.clock.advance_ns(deadline - data.clock.now_utc_ns())
            assert len(data.runtime.decision_routes(Role.FINAL)) == 1

    asyncio.run(run())


def test_forecast_cadence_or_pending_budget_does_not_become_role_health(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files) as data:
            row = debit(
                data.clock,
                1,
                account_id=data.connected.account,
                purpose=CallPurpose.DECISION,
                output_schema_id="brain.forecast.v1",
                pack_sha256="d" * 64,
                pack_ref="pk_" + "d" * 16,
                charter_sha256="c" * 64,
            )
            data.runtime.budget.reserve(row)
            assert data.runtime.forecast_routes() == ()
            assert len(data.runtime.decision_routes(Role.FINAL)) == 1
            assert len(data.runtime.decision_routes(Role.FORECASTER)) == 1

    asyncio.run(run())


def test_route_requires_native_role_and_typed_metadata() -> None:
    with pytest.raises(ValueError, match="NATIVE_DECISION_ROUTE_REQUIRED"):
        DecisionRoute(P, "acc_" + "0" * 26, old.MODEL, "a" * 64, context_generation=True)
    with pytest.raises(ValueError, match="NATIVE_DECISION_ROUTE_REQUIRED"):
        DecisionRoute(P, "acc_" + "0" * 26, old.MODEL, "a" * 64, 0)
