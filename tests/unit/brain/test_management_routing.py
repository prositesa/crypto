"""Management routing reads the existing live Core owner; unit DATA only."""

import asyncio
from pathlib import Path
from typing import Protocol, cast

from tests.unit.brain.test_budget import P
from tests.unit.brain.test_management_runtime import management_runtime
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Existing owned native-file fixture.
)
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ensemble import RoleRouting


class RouteView(Protocol):
    provider_id: ProviderId
    account_id: str
    model_id: str
    activation_sha256: str
    context_generation: int


class ManagementRoutes(Protocol):
    def management_review_routes(self, *, routing: RoleRouting) -> tuple[RouteView, ...]: ...


def test_actual_ready_management_runtime_reads_explicit_final_chain_without_dispatch(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            # The original fixture has already completed owned STATUS, activation,
            # native-context publication and its paid PROBE through this runtime.
            tip = rig.journal.tip
            budget = rig.runtime.budget.view(P)
            assert budget.hour == 1
            assert rig.channel.sent.empty()
            routes = cast("ManagementRoutes", rig.runtime).management_review_routes(
                routing=RoleRouting({Role.FINAL: (P,)})
            )
            assert len(routes) == 1
            assert routes[0].provider_id is P
            assert routes[0].account_id == rig.connected.account
            assert routes[0].context_generation >= 1
            assert rig.journal.tip == tip
            assert rig.runtime.budget.view(P) == budget
            assert rig.channel.sent.empty()

    asyncio.run(run())


def test_explicit_final_policy_can_exclude_or_fall_back_without_new_calls(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            tip, budget = rig.journal.tip, rig.runtime.budget.view(P)
            for chain, expected in (
                ((), ()),
                ((ProviderId.CODEX_CLI,), ()),
                ((ProviderId.CODEX_CLI, P), (P,)),
                ((P, ProviderId.CODEX_CLI), (P,)),
            ):
                routes = rig.runtime.management_review_routes(
                    routing=RoleRouting({Role.FINAL: chain})
                )
                assert tuple(row.provider_id for row in routes) == expected
            assert rig.journal.tip == tip
            assert rig.runtime.budget.view(P) == budget
            assert rig.channel.sent.empty()
            await rig.runtime.close()
            assert rig.runtime.management_review_routes(routing=RoleRouting()) == ()

    asyncio.run(run())


def test_management_routing_requires_the_actual_explicit_policy_value(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            tip, budget = rig.journal.tip, rig.runtime.budget.view(P)
            try:
                rig.runtime.management_review_routes()  # type: ignore[call-arg]
            except TypeError:
                pass
            else:
                raise AssertionError("A missing policy must never choose a default provider")
            try:
                rig.runtime.management_review_routes(routing=cast("RoleRouting", {}))
            except ValueError as error:
                assert str(error) == "NATIVE_ROLE_ROUTING_REQUIRED"
            else:
                raise AssertionError("A mapping is not the native routing policy")
            assert rig.journal.tip == tip
            assert rig.runtime.budget.view(P) == budget
            assert rig.channel.sent.empty()

    asyncio.run(run())
