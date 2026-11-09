"""Original PAPER settings composition, separate from the PRIMARY entry lease.

The coordinator owns no financial policy or clock. Its completion only joins
the already constructed plan and journal owners; it is not a send permission.
"""

from __future__ import annotations

import asyncio
import weakref
from dataclasses import dataclass
from types import FunctionType
from typing import TYPE_CHECKING, cast

from trader.config.keys import (
    EXEC_GATE_READ_TIMEOUT_MS,
    EXEC_GATE_WRITE_TIMEOUT_MS,
    EXEC_REPORT_WAIT_MS,
)
from trader.execution.settings_writes import (
    _NATIVE_PAPER_SETTINGS_WRITER_COMPLETION,
    _require_native_paper_settings_writer,
)
from trader.risk.native_paper import (
    _JOURNAL_ISSUER_CHECK,
    _JOURNAL_ISSUER_CLASS,
    _journal_issuer_definition,
)
from trader.risk.paper_prepared import _ENTRY_PLAN_METADATA_SURFACE, _surface
from trader.store.repos.paper import _NATIVE_FLAT_PORTS_CANONICAL, PaperRepository
from trader.sys.service.paper_order_records import _NATIVE_PAPER_JOURNAL_ISSUER
from trader.sys.service.paper_plans import _NATIVE_PAPER_ENTRY_STAGE_METADATA
from trader_domain.exec_plan import (
    _NATIVE_PAPER_SETTING_ENVELOPE_COMPLETION,
    _require_native_paper_setting_envelope,
)
from trader_domain.risk_evaluate import (
    _NATIVE_PAPER_SETTING_CHECK_COMPLETION,
    _require_native_paper_setting_check,
)

if TYPE_CHECKING:
    from trader.execution.settings_writes import (
        SettingAuditEntry,
        SettingsOutcome,
        SettingsWriter,
        SettingTarget,
    )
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
        _CHECK_SURFACE.check()
        owners = _owned(self.settings)
        _actor_operation("_system_stage")(owners.records, owners.actor, asyncio.current_task())
        function = _require_native_paper_setting_check(_NATIVE_PAPER_SETTING_CHECK_COMPLETION)
        if type(function) is not FunctionType:
            raise NativePaperSettingsUnavailableError("PAPER_SETTINGS_ORIGINAL_H5_REQUIRED")
        return cast(
            "tuple[RiskCode, ...]",
            function(
                self.inputs.inputs.inputs,
                self.inputs.inputs.limits,
                key=key,
                leverage=leverage,
                margin_type=margin_type,
            ),
        )


@dataclass(slots=True)
class _SettingAudit:
    settings: NativePaperSettings
    entries: list[SettingAuditEntry]

    def record(self, entry: SettingAuditEntry) -> None:
        _AUDIT_SURFACE.check()
        _owned(self.settings)
        kinds = _require_native_paper_settings_writer(_NATIVE_PAPER_SETTINGS_WRITER_COMPLETION)
        if type(kinds) is not tuple or type(entry) is not kinds[-1]:
            raise NativePaperSettingsUnavailableError("PAPER_SETTINGS_ORIGINAL_AUDIT_REQUIRED")
        self.entries.append(entry)


_CONSTRUCTED: weakref.WeakSet[NativePaperSettings] = weakref.WeakSet()
_ISSUED: weakref.WeakKeyDictionary[NativePaperSettings, weakref.ReferenceType[_Owners]] = (
    weakref.WeakKeyDictionary()
)


def _definitions() -> None:
    # These fixed defining checkers authenticate their opaque original issuance
    # before touching the mutable public getter/declaration. No tuple is origin.
    _require_native_paper_setting_envelope(_NATIVE_PAPER_SETTING_ENVELOPE_COMPLETION)
    _require_native_paper_setting_check(_NATIVE_PAPER_SETTING_CHECK_COMPLETION)
    _require_native_paper_settings_writer(_NATIVE_PAPER_SETTINGS_WRITER_COMPLETION)


def _planning_owner(plans: NativePaperPlans) -> _PlanOwners:
    # Reuse the issued defining plan capsule, rather than capturing a possibly
    # replaced public NativePaperPlans class or current method at first import.
    surface = _ENTRY_PLAN_METADATA_SURFACE
    check = dict(surface.slots).get("check")
    if type(check) is not FunctionType or not any(
        function is check and function.__code__ is code and function.__globals__ is namespace
        for function, code, namespace in surface.functions
    ):
        raise NativePaperSettingsUnavailableError("PAPER_SETTINGS_ORIGINAL_PLAN_REQUIRED")
    check(_NATIVE_PAPER_ENTRY_STAGE_METADATA)
    metadata = _NATIVE_PAPER_ENTRY_STAGE_METADATA
    if metadata is None:
        raise NativePaperSettingsUnavailableError("PAPER_SETTINGS_ORIGINAL_PLAN_REQUIRED")
    method = dict(metadata.surface.slots).get("_owned")
    if type(method) is not FunctionType:
        raise NativePaperSettingsUnavailableError("PAPER_SETTINGS_ORIGINAL_PLAN_REQUIRED")
    return cast("_PlanOwners", method(plans))


def _actor_owner(records: NativePaperOrderRecords) -> _ActorOwner:
    _journal_issuer_definition()
    issuer = _NATIVE_PAPER_JOURNAL_ISSUER
    if (
        type(issuer) is not _JOURNAL_ISSUER_CLASS
        or vars(_JOURNAL_ISSUER_CLASS).get("check") is not _JOURNAL_ISSUER_CHECK
    ):
        raise NativePaperSettingsUnavailableError("PAPER_SETTINGS_ORIGINAL_ACTOR_REQUIRED")
    _JOURNAL_ISSUER_CHECK(issuer)
    method = next(
        operation for name, operation, _code, _namespace in issuer.operations if name == "_owned"
    )
    return cast("_ActorOwner", method(records))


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
        for name, function, code, namespace in _COORDINATOR_FUNCTIONS:
            if (
                globals().get(name) is not function
                or function.__code__ is not code
                or function.__globals__ is not namespace
            ):
                raise NativePaperSettingsUnavailableError(
                    "PAPER_SETTINGS_ORIGINAL_FUNCTION_REQUIRED"
                )
        _SETTINGS_SURFACE.check()
        _OWNERS_SURFACE.check()
        if (
            type(self) is not NativePaperSettings
            or NativePaperSettings is not _SETTINGS_SURFACE.cls
            or self in _CONSTRUCTED
        ):
            raise NativePaperSettingsUnavailableError(
                "PAPER_SETTINGS_ORIGINAL_CONSTRUCTION_REQUIRED"
            )
        _definitions()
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
        _CONSTRUCTED.add(self)
        _ISSUED[self] = weakref.ref(owners)

    async def prepare(self, intent: TradeIntent, *, deadline_ns: int) -> SettingsOutcome:  # noqa: PLR0915 -- One original settings/physical outcome lifetime; defining verdict adds only a closed metadata read.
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
            envelope_function = _require_native_paper_setting_envelope(
                _NATIVE_PAPER_SETTING_ENVELOPE_COMPLETION
            )
            if type(envelope_function) is not FunctionType:
                raise NativePaperSettingsUnavailableError(
                    "PAPER_SETTINGS_ORIGINAL_ENVELOPE_REQUIRED"
                )
            kinds = _require_native_paper_settings_writer(_NATIVE_PAPER_SETTINGS_WRITER_COMPLETION)
            if type(kinds) is not tuple:
                raise NativePaperSettingsUnavailableError("PAPER_SETTINGS_ORIGINAL_WRITER_REQUIRED")
            writer_kind = cast("type[SettingsWriter]", kinds[0])
            target_kind = cast("type[SettingTarget]", kinds[1])
            settings = owners.actor.storage.get("_settings")
            handoff = min(
                owners.actor.metadata.get(settings, key)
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
            target = target_kind(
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
                envelope=envelope_function(approval),
            )
            _CHECK_SURFACE.check()
            _AUDIT_SURFACE.check()
            audit = _SettingAudit(self, [])
            reference = owners.actor.state.engine
            engine = None if reference is None else reference()
            if engine is None:
                raise NativePaperSettingsUnavailableError("PAPER_SETTINGS_ORIGINAL_ENGINE_REQUIRED")
            writer = writer_kind(
                clock=owners.actor.clock,
                writer=engine,
                reads=planning.venue,
                check=_SettingCheck(self, inputs),
                audit=audit,
                handoff_ms=handoff,
            )
            source, methods = _source_methods(owners)
            async with methods["settings_reads"](source, planning.venue):
                outcome = await writer_kind.prepare(writer, target)
                _owned(self)
                _definitions()
                verdicts = _require_native_paper_settings_writer(
                    _NATIVE_PAPER_SETTINGS_WRITER_COMPLETION, verdict=True
                )
                if type(verdicts) is not tuple:
                    raise NativePaperSettingsUnavailableError(
                        "PAPER_SETTINGS_ORIGINAL_VERDICT_REQUIRED"
                    )
                if outcome.verdict is verdicts[0] and outcome.writes:
                    if outcome.writes != (WriteOperation.LEVERAGE,) or len(audit.entries) != 1:
                        raise NativePaperSettingsUnavailableError(
                            "PAPER_SETTINGS_EXACT_NATIVE_LEVERAGE_WRITE_REQUIRED"
                        )
                    await methods["setting_symbol_config"](
                        source, planning.venue, approval.key, deadline_ns=inputs.deadline_ns
                    )
                    proof = methods["finish_setting"](source, planning.venue, audit.entries[0])
                    await records.record_setting_outcome(proof)
                    methods["retire_setting"](source, proof)
                return outcome
        finally:
            records.end_settings()

    def check_current(self) -> None:
        """Check the joined owners; this neither approves an entry nor sends a setting."""
        for name, function, code, namespace in _COORDINATOR_FUNCTIONS:
            if (
                globals().get(name) is not function
                or function.__code__ is not code
                or function.__globals__ is not namespace
            ):
                raise NativePaperSettingsUnavailableError(
                    "PAPER_SETTINGS_ORIGINAL_FUNCTION_REQUIRED"
                )
        _owned(self)

    def close(self) -> None:
        """Release this borrowed association without closing any original producer."""
        for name, function, code, namespace in _COORDINATOR_FUNCTIONS:
            if (
                globals().get(name) is not function
                or function.__code__ is not code
                or function.__globals__ is not namespace
            ):
                raise NativePaperSettingsUnavailableError(
                    "PAPER_SETTINGS_ORIGINAL_FUNCTION_REQUIRED"
                )
        _SETTINGS_SURFACE.check()
        _OWNERS_SURFACE.check()
        _require(self)
        self._owners = None
        _ISSUED.pop(self, None)


def _require(settings: NativePaperSettings) -> _Owners:
    _SETTINGS_SURFACE.check()
    _OWNERS_SURFACE.check()
    if (
        NativePaperSettings is not _SETTINGS_SURFACE.cls
        or _Owners is not _OWNERS_SURFACE.cls
        or type(settings) is not NativePaperSettings
    ):
        raise NativePaperSettingsUnavailableError("PAPER_SETTINGS_ORIGINAL_CONSTRUCTION_REQUIRED")
    issued = _ISSUED.get(settings)
    owners = _OWNERS_STORAGE.__get__(settings, NativePaperSettings)
    if issued is None or issued() is not owners or type(owners) is not _Owners:
        raise NativePaperSettingsUnavailableError("PAPER_SETTINGS_UNISSUED_OR_CLOSED")
    return owners


def _owned(settings: NativePaperSettings) -> _Owners:
    _definitions()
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


def _actor_operation(name: str) -> FunctionType:
    _journal_issuer_definition()
    issuer = _NATIVE_PAPER_JOURNAL_ISSUER
    if type(issuer) is not _JOURNAL_ISSUER_CLASS:
        raise NativePaperSettingsUnavailableError("PAPER_SETTINGS_ORIGINAL_ACTOR_REQUIRED")
    _JOURNAL_ISSUER_CHECK(issuer)
    operation = next(
        (fn for label, fn, _code, _globals in issuer.operations if label == name), None
    )
    if operation is None:
        raise NativePaperSettingsUnavailableError("PAPER_SETTINGS_ACTUAL_ACTOR_OPERATION_REQUIRED")
    return operation


def _source_methods(owners: _Owners) -> tuple[object, dict[str, FunctionType]]:
    paper = owners.planning.venue.store
    if type(paper) is not PaperRepository:
        raise NativePaperSettingsUnavailableError("PAPER_SETTINGS_ORIGINAL_PAPER_REQUIRED")
    ports = object.__getattribute__(paper, "__dict__").get("_native_flat_ports")
    _NATIVE_FLAT_PORTS_CANONICAL(ports)
    source = owners.planning.financial
    if type(source) is not tuple.__getitem__(ports, 0):
        raise NativePaperSettingsUnavailableError("PAPER_SETTINGS_ORIGINAL_SOURCE_REQUIRED")
    tuple.__getitem__(ports, 1)(source)
    return source, dict(tuple.__getitem__(ports, 3))


_SETTINGS_SURFACE = _surface(NativePaperSettings, ("__hash__", "__eq__"))
_OWNERS_SURFACE = _surface(_Owners, ("__hash__", "__eq__"))
_CHECK_SURFACE = _surface(_SettingCheck)
_AUDIT_SURFACE = _surface(_SettingAudit)
_OWNERS_STORAGE = vars(NativePaperSettings)["_owners"]
_COORDINATOR_FUNCTIONS = tuple(
    (name, operation, operation.__code__, operation.__globals__)
    for name in (
        "_definitions",
        "_planning_owner",
        "_actor_owner",
        "_require",
        "_owned",
        "_actor_operation",
        "_source_methods",
    )
    for operation in (cast("FunctionType", globals()[name]),)
)
