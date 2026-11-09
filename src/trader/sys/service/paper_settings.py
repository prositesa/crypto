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

from trader.execution.settings_writes import (
    _NATIVE_PAPER_SETTINGS_WRITER_ROLE,
    _native_paper_settings_writer,
)
from trader.risk.native_paper import (
    _JOURNAL_ISSUER_CHECK,
    _JOURNAL_ISSUER_CLASS,
    _journal_issuer_definition,
)
from trader.risk.paper_prepared import _ENTRY_PLAN_METADATA_SURFACE, _surface
from trader.sys.service.paper_order_records import _NATIVE_PAPER_JOURNAL_ISSUER
from trader.sys.service.paper_plans import _NATIVE_PAPER_ENTRY_STAGE_METADATA
from trader_domain.exec_plan import (
    _NATIVE_PAPER_SETTING_ENVELOPE_ROLE,
    _native_paper_setting_envelope,
)
from trader_domain.risk_evaluate import (
    _NATIVE_PAPER_SETTING_CHECK_ROLE,
    _native_paper_setting_check,
)

if TYPE_CHECKING:
    from types import CellType, CodeType

    from trader.sys.service.paper_order_records import NativePaperOrderRecords, _ActorOwner
    from trader.sys.service.paper_plans import NativePaperPlans
    from trader.sys.service.paper_plans import _Owners as _PlanOwners
    from trader.sys.service.paper_runtime import NativePaperRuntime

    type _DefinitionRole = tuple[
        FunctionType, CodeType, dict[str, object], tuple[CellType, ...] | None, tuple[object, ...]
    ]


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


_DEFINITION_ROLE_SIZE = 5

_CONSTRUCTED: weakref.WeakSet[NativePaperSettings] = weakref.WeakSet()
_ISSUED: weakref.WeakKeyDictionary[NativePaperSettings, weakref.ReferenceType[_Owners]] = (
    weakref.WeakKeyDictionary()
)


def _definition(name: str, operation: FunctionType, role: tuple[object, ...]) -> object:
    if (
        type(role) is not tuple
        or len(role) != _DEFINITION_ROLE_SIZE
        or type(role[0]) is not FunctionType
    ):
        raise NativePaperSettingsUnavailableError("PAPER_SETTINGS_DEFINING_ORIGINAL_REQUIRED")
    original, code, namespace, closure, contents = cast("_DefinitionRole", role)
    if (
        operation is not original
        or original.__code__ is not code
        or original.__globals__ is not namespace
        or namespace.get(name) is not original
        or original.__closure__ is not closure
        or len(closure or ()) != len(contents)
        or any(
            cell.cell_contents is not value
            for cell, value in zip(closure or (), contents, strict=True)
        )
    ):
        raise NativePaperSettingsUnavailableError("PAPER_SETTINGS_DEFINING_ORIGINAL_REQUIRED")
    return original()


def _definitions() -> None:
    # A replacement made before this consumer's import cannot define an original.
    for name, operation, role in (
        (
            "_native_paper_setting_envelope",
            _native_paper_setting_envelope,
            _NATIVE_PAPER_SETTING_ENVELOPE_ROLE,
        ),
        (
            "_native_paper_setting_check",
            _native_paper_setting_check,
            _NATIVE_PAPER_SETTING_CHECK_ROLE,
        ),
        (
            "_native_paper_settings_writer",
            _native_paper_settings_writer,
            _NATIVE_PAPER_SETTINGS_WRITER_ROLE,
        ),
    ):
        _definition(name, cast("FunctionType", operation), cast("_DefinitionRole", role))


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


_SETTINGS_SURFACE = _surface(NativePaperSettings, ("__hash__", "__eq__"))
_OWNERS_SURFACE = _surface(_Owners, ("__hash__", "__eq__"))
_OWNERS_STORAGE = vars(NativePaperSettings)["_owners"]
_COORDINATOR_FUNCTIONS = tuple(
    (name, operation, operation.__code__, operation.__globals__)
    for name in (
        "_definition",
        "_definitions",
        "_planning_owner",
        "_actor_owner",
        "_require",
        "_owned",
    )
    for operation in (cast("FunctionType", globals()[name]),)
)
