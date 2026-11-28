"""Original PAPER settings composition, separate from the PRIMARY entry lease.

The coordinator owns no financial policy or clock. Its completion only joins
the already constructed plan and journal owners; it is not a send permission.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.config.keys import (
    EXEC_GATE_READ_TIMEOUT_MS,
    EXEC_GATE_WRITE_TIMEOUT_MS,
    EXEC_REPORT_WAIT_MS,
)
from trader.execution.settings_writes import (
    SettingAuditEntry,
    SettingsVerdict,
    SettingsWriter,
    SettingTarget,
)
from trader.sys.service.paper_order_records import _owned as _actor_owner
from trader.sys.service.paper_order_records import _system_stage
from trader_domain.exec_plan import _envelope
from trader_domain.risk_evaluate import check_setting_change

if TYPE_CHECKING:
    from trader.execution.settings_writes import (
        SettingsOutcome,
    )
    from trader.sys.service.paper_financial_source import NativePaperFinancialSource
    from trader.sys.service.paper_order_records import NativePaperOrderRecords, _ActorOwner
    from trader.sys.service.paper_plans import NativePaperPlans, NativePaperSettingInputs
    from trader.sys.service.paper_plans import _Owners as _PlanOwners
    from trader.sys.service.paper_runtime import NativePaperRuntime
    from trader_domain.exchange_models import MarginType
    from trader_domain.risk_codes import RiskCode
    from trader_domain.risk_intent import TradeIntent
    from trader_domain.venues import InstrumentKey


class NativePaperSettingsUnavailableError(ValueError):
    """The original joined PAPER owners or defining operations are unavailable."""


@dataclass(frozen=True, slots=True, weakref_slot=True)
class _Owners:
    runtime: NativePaperRuntime
    records: NativePaperOrderRecords
    plans: NativePaperPlans
    actor: _ActorOwner
    planning: _PlanOwners
    loop: asyncio.AbstractEventLoop


@dataclass(frozen=True, slots=True)
class _SettingCheck:
    settings: NativePaperSettings
    inputs: NativePaperSettingInputs

    def check(
        self, key: InstrumentKey, *, leverage: int, margin_type: MarginType
    ) -> tuple[RiskCode, ...]:
        owners = _owned(self.settings)
        task = asyncio.current_task()
        if task is None:
            raise NativePaperSettingsUnavailableError("PAPER_SETTINGS_ORIGINAL_TASK_REQUIRED")
        _system_stage(owners.records, owners.actor, task)
        return check_setting_change(
            self.inputs.inputs.inputs,
            self.inputs.inputs.limits,
            key=key,
            leverage=leverage,
            margin_type=margin_type,
        )


@dataclass(slots=True)
class _SettingAudit:
    settings: NativePaperSettings
    entries: list[SettingAuditEntry]

    def record(self, entry: SettingAuditEntry) -> None:
        _owned(self.settings)
        if type(entry) is not SettingAuditEntry:
            raise NativePaperSettingsUnavailableError("PAPER_SETTINGS_ORIGINAL_AUDIT_REQUIRED")
        self.entries.append(entry)


def _planning_owner(plans: NativePaperPlans) -> _PlanOwners:
    return plans._owned()  # noqa: SLF001 -- Actual source/resource lifetime.


class NativePaperSettings:
    """One actual native settings association; metadata alone permits no write."""

    __slots__ = ("__weakref__", "_owners")

    def __init__(
        self,
        *,
        runtime: NativePaperRuntime,
        records: NativePaperOrderRecords,
        plans: NativePaperPlans,
    ) -> None:
        planning, actor = _planning_owner(plans), _actor_owner(records)
        loop = asyncio.get_running_loop()
        if (
            planning.runtime is not runtime
            or actor.runtime is not runtime
            or actor.repository is not planning.repository
            or actor.clock is not planning.source.clock
            or actor.state.plans is not plans
            or planning.loop is not loop
            or actor.state.engine is None
            or actor.state.engine() is None
        ):
            raise NativePaperSettingsUnavailableError(
                "PAPER_SETTINGS_SAME_ORIGINAL_OWNERS_REQUIRED"
            )
        owners = _Owners(runtime, records, plans, actor, planning, loop)
        self._owners: _Owners | None = owners

    async def prepare(self, intent: TradeIntent, *, deadline_ns: int) -> SettingsOutcome:
        """Original settings machine, with actual no-order SYSTEM and audited outcome."""
        owners = _owned(self)
        records, planning = owners.records, owners.planning
        inputs = await records.begin_settings(intent, deadline_ns=deadline_ns)
        try:
            _owned(self)
            held = inputs.held
            approval = None if held.answer is None else held.answer.approval
            if approval is None:
                raise NativePaperSettingsUnavailableError("PAPER_SETTINGS_ACTUAL_PARENT_REQUIRED")
            settings = owners.runtime._settings  # noqa: SLF001 -- Immutable runtime settings snapshot.
            handoff = min(
                settings.get(key)
                for key in (
                    EXEC_GATE_READ_TIMEOUT_MS,
                    EXEC_GATE_WRITE_TIMEOUT_MS,
                    EXEC_REPORT_WAIT_MS,
                )
            )
            from trader_domain.risk_inputs import best_bracket_table  # noqa: PLC0415 -- Original pure table selector; H5 validates the same actual inputs.
            from trader_domain.venue_write_binding import WriteOperation  # noqa: PLC0415

            table = best_bracket_table(
                inputs.inputs.inputs.book, inputs.inputs.inputs.bracket_tables(approval.key)
            )
            if table is None or not table.tiers:
                raise NativePaperSettingsUnavailableError("PAPER_SETTINGS_ACTUAL_BRACKET_REQUIRED")
            target = SettingTarget(
                scope=planning.scope,
                key=approval.key,
                family=inputs.spec.family,
                leverage=approval.target_leverage,
                family_cap=min(
                    inputs.inputs.limits.max_leverage,
                    inputs.inputs.limits.family_limits(inputs.spec.family).max_leverage,
                ),
                bracket_cap=table.tiers[0].max_leverage,
                intent_id=held.intent.intent_id,
                envelope=_envelope(approval),
            )
            audit = _SettingAudit(self, [])
            reference = owners.actor.state.engine
            engine = None if reference is None else reference()
            if engine is None:
                raise NativePaperSettingsUnavailableError("PAPER_SETTINGS_ORIGINAL_ENGINE_REQUIRED")
            writer = SettingsWriter(
                clock=owners.actor.clock,
                writer=engine,
                reads=planning.venue,
                check=_SettingCheck(self, inputs),
                audit=audit,
                handoff_ms=handoff,
            )
            source = _source(owners)
            async with source.settings_reads(planning.venue):
                outcome = await writer.prepare(target)
                _owned(self)
                if outcome.verdict is SettingsVerdict.READY and outcome.writes:
                    if outcome.writes != (WriteOperation.LEVERAGE,) or len(audit.entries) != 1:
                        raise NativePaperSettingsUnavailableError(
                            "PAPER_SETTINGS_EXACT_NATIVE_LEVERAGE_WRITE_REQUIRED"
                        )
                    await source.setting_symbol_config(
                        planning.venue, approval.key, deadline_ns=inputs.deadline_ns
                    )
                    proof = source.finish_setting(planning.venue, audit.entries[0])
                    await records.record_setting_outcome(proof)
                    source.retire_setting(proof)
                return outcome
        finally:
            records.end_settings()

    def check_current(self) -> None:
        _owned(self)

    def close(self) -> None:
        self._owners = None


def _require(settings: NativePaperSettings) -> _Owners:
    owners = settings._owners  # noqa: SLF001 -- Closed association has no remaining resource loans here.
    if owners is None:
        raise NativePaperSettingsUnavailableError("PAPER_SETTINGS_UNISSUED_OR_CLOSED")
    return owners


def _owned(settings: NativePaperSettings) -> _Owners:
    owners = _require(settings)
    planning, actor = _planning_owner(owners.plans), _actor_owner(owners.records)
    if (
        planning is not owners.planning
        or actor is not owners.actor
        or planning.runtime is not owners.runtime
        or actor.runtime is not owners.runtime
        or actor.repository is not planning.repository
        or actor.clock is not planning.source.clock
        or actor.state.plans is not owners.plans
        or asyncio.get_running_loop() is not owners.loop
        or planning.loop is not owners.loop
    ):
        raise NativePaperSettingsUnavailableError("PAPER_SETTINGS_ORIGINAL_OWNER_CHANGED")
    return owners


def _source(owners: _Owners) -> NativePaperFinancialSource:
    from trader.sys.service.paper_financial_source import NativePaperFinancialSource  # noqa: PLC0415 -- Source completes this coordinator through the existing import graph.

    source = owners.runtime._open_source  # noqa: SLF001 -- Actual runtime Source.
    if not isinstance(source, NativePaperFinancialSource):
        raise NativePaperSettingsUnavailableError("PAPER_SETTINGS_ORIGINAL_SOURCE_REQUIRED")
    return source
