"""P5 E12 settings writes: isolated margin and leverage, each confirmed by a symbolConfig read.

The order of one preparation (P5 E12; si-design E12 G15; P5 D6; readme :95):

1. the leverage is at most min(target, family cap, bracket cap);
2. H5-05 ``check_setting_change`` decides first (an injected port: the service composes the pure
   trader_domain check with the current risk inputs and limits); any code ends with NOT_SENT;
3. symbolConfig, the position mode and the asset mode are read; the position mode and the asset
   mode are NEVER written (one-way and single-asset are required, not set);
4. a write happens only while the symbol has no position and no working order of ours in BOTH
   stores (whether algo orders count for -4047 is UNVERIFIED, so both count). So the leverage of
   an open position is never lowered (or raised), and a margin type never changes under one;
5. the margin type is written only toward ISOLATED, then the leverage; each write is one
   ExecEngine.submit_system call with a SETTING envelope, and each is audited;
6. symbolConfig is read back before the entry: anything but ISOLATED at exactly the planned
   leverage makes the entry NOT_SENT. -4046 ("no need to change margin type") and -4059 ("no need
   to change position side") count as success only after that read-back.

Nothing here evaluates risk, opens a position or reaches the venue except through the engine.
"""

from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Final, Protocol

from trader.execution.system import SystemReport, SystemStatus, SystemWriter
from trader_domain.clock import NS_PER_MS, Clock
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import AlgoStatus, MarginType, OrderStatus
from trader_domain.exec_ids import DispatchKey, DispatchPurpose, Ownership
from trader_domain.guard_wire import GateEffect, GateEnvelope, MarginMode
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_codes import RiskCode
from trader_domain.venue_models import SettingRequest, VenueConfig, VenueScope
from trader_domain.venue_ports import VenueReads
from trader_domain.venue_write_binding import WriteOperation
from trader_domain.venues import InstrumentKey

NO_CHANGE_CODES: Final = frozenset({-4046, -4059})
"""Binance "no need to change": success only after the symbolConfig read-back agrees."""
_TERMINAL_ORDERS: Final = frozenset(
    {OrderStatus.FILLED, OrderStatus.CANCELED, OrderStatus.EXPIRED, OrderStatus.REJECTED}
)


class SettingsError(ValueError):
    """A composition or binding fault; never a venue outcome."""


class SettingCheck(Protocol):
    """H5-05: trader_domain.risk_evaluate.check_setting_change over the current inputs."""

    def check(
        self, key: InstrumentKey, *, leverage: int, margin_type: MarginType
    ) -> tuple[RiskCode, ...]: ...


@dataclass(frozen=True, slots=True)
class SettingAuditEntry:
    """One audited settings write: what was asked, the handoff status and the native code."""

    key: InstrumentKey
    operation: WriteOperation
    leverage: int | None
    margin_type: MarginType | None
    status: SystemStatus
    exchange_code: int | None


class SettingAudit(Protocol):
    def record(self, entry: SettingAuditEntry) -> None: ...


class SettingsVerdict(StrEnum):
    READY = "READY"
    NOT_SENT = "NOT_SENT"


@dataclass(frozen=True, slots=True, kw_only=True)
class SettingTarget:
    """The settings an entry needs: its instrument, the planned leverage and its caps, the
    entry's intent id (the setting rows share it) and the entry's envelope (origin, reference
    symbol, ceiling set)."""

    scope: VenueScope
    key: InstrumentKey
    family: ContractFamily
    leverage: int
    family_cap: int
    bracket_cap: int
    intent_id: str
    envelope: GateEnvelope

    def __post_init__(self) -> None:
        caps = (self.leverage, self.family_cap, self.bracket_cap)
        if any(type(value) is not int or value < 1 for value in caps):
            raise SettingsError("SETTINGS_TARGET_REFUSED")
        if (type(self.envelope), type(self.scope)) != (GateEnvelope, VenueScope) or not (
            self.family.is_known and self.scope.segment is self.key.segment
        ):
            raise SettingsError("SETTINGS_TARGET_REFUSED")
        DispatchKey(self.intent_id, DispatchPurpose.SETTING_LEVERAGE, 0, 0)

    @property
    def planned_leverage(self) -> int:
        return min(self.leverage, self.family_cap, self.bracket_cap)


@dataclass(frozen=True, slots=True)
class SettingsOutcome:
    """READY only after the read-back agrees; NOT_SENT means the entry must not be sent."""

    verdict: SettingsVerdict
    code: RiskCode | None
    leverage: int | None
    writes: tuple[WriteOperation, ...] = ()


class SettingsWriter:
    """Leverage and margin-type writes with read-back, through the ExecEngine only."""

    def __init__(
        self,
        *,
        clock: Clock,
        writer: SystemWriter,
        reads: VenueReads,
        check: SettingCheck,
        audit: SettingAudit,
        handoff_ms: int,
    ) -> None:
        if type(handoff_ms) is not int or handoff_ms <= 0:
            raise SettingsError("SETTINGS_COMPOSITION_REFUSED")
        self._clock = clock
        self._writer = writer
        self._reads = reads
        self._check = check
        self._audit = audit
        self._handoff_ns = handoff_ms * NS_PER_MS

    def _deadline(self) -> int:
        return self._clock.monotonic_ns() + self._handoff_ns

    async def prepare(self, target: SettingTarget) -> SettingsOutcome:  # noqa: PLR0911
        """Make the symbol ISOLATED at the planned leverage, or say why the entry is NOT_SENT."""
        if type(target) is not SettingTarget:
            raise SettingsError("SETTINGS_TARGET_REFUSED")
        _members = _require_native_paper_settings_writer(
            _NATIVE_PAPER_SETTINGS_WRITER_COMPLETION, verdict=True
        )
        if type(_members) is not tuple or len(_members) != len(("READY", "NOT_SENT")):
            raise SettingsError("PAPER_SETTINGS_ORIGINAL_VERDICT_REQUIRED")
        _ready, _not_sent = _members
        leverage = target.planned_leverage
        codes = self._check.check(target.key, leverage=leverage, margin_type=MarginType.ISOLATED)
        if codes:
            return SettingsOutcome(_not_sent, codes[0], None)
        modes = await self._modes_refused()
        if modes is not None:
            return SettingsOutcome(_not_sent, modes, None)
        config = await self._config(target.key)
        if config is None:
            return SettingsOutcome(_not_sent, RiskCode.STATE_NOT_RESTORED, None)
        margin_ok = config.margin_type is MarginType.ISOLATED
        if margin_ok and config.leverage == leverage:
            return SettingsOutcome(_ready, None, leverage)
        quiet = await self._quiet(target.key)
        if quiet is not True:
            # A position or a working order of ours (or facts we cannot read): never written.
            code = RiskCode.STATE_NOT_RESTORED if quiet is None else RiskCode.POSITION_CONFLICT
            return SettingsOutcome(_not_sent, code, None)
        writes: list[WriteOperation] = []
        if not margin_ok:
            writes.append(WriteOperation.MARGIN_TYPE)
            if not await self._write(target, WriteOperation.MARGIN_TYPE, leverage):
                return await self._read_back(target, leverage, tuple(writes))
        if config.leverage != leverage:
            writes.append(WriteOperation.LEVERAGE)
            await self._write(target, WriteOperation.LEVERAGE, leverage)
        return await self._read_back(target, leverage, tuple(writes))

    async def _modes_refused(self) -> RiskCode | None:
        """One-way position mode and single-asset mode are required, never written."""
        position = await self._reads.position_mode(deadline_ns=self._deadline())
        asset = await self._reads.asset_mode(deadline_ns=self._deadline())
        for result, field in ((position, "dual_side_position"), (asset, "multi_assets_margin")):
            snapshot = result.snapshot
            if not result.outcome.data_trustworthy or snapshot is None:
                return RiskCode.STATE_NOT_RESTORED
            if getattr(snapshot, field) is not False:
                return RiskCode.ACCOUNT_MODE_UNSUPPORTED
        return None

    async def _config(self, key: InstrumentKey) -> VenueConfig | None:
        result = await self._reads.symbol_config(key, deadline_ns=self._deadline())
        snapshot = result.snapshot
        if not result.outcome.data_trustworthy or type(snapshot) is not VenueConfig:
            return None
        if snapshot.key != key:
            return None
        return snapshot

    async def _quiet(self, key: InstrumentKey) -> bool | None:
        """Flat, with no working order of ours in either store; None when a read failed."""
        positions = await self._reads.positions(key, deadline_ns=self._deadline())
        orders = await self._reads.working_orders(key, deadline_ns=self._deadline())
        algos = await self._reads.working_algos(key, deadline_ns=self._deadline())
        if any(
            not result.outcome.data_trustworthy or result.snapshot is None
            for result in (positions, orders, algos)
        ):
            return None
        assert positions.snapshot is not None  # noqa: S101 - narrowed by the check above
        assert orders.snapshot is not None  # noqa: S101
        assert algos.snapshot is not None  # noqa: S101
        if any(row.key == key and row.signed_quantity != 0 for row in positions.snapshot):
            return False
        if any(
            row.ownership is Ownership.OWN and row.status not in _TERMINAL_ORDERS
            for row in orders.snapshot
        ):
            return False
        return not any(
            row.ownership is Ownership.OWN and row.status is AlgoStatus.NEW
            for row in algos.snapshot
        )

    async def _write(self, target: SettingTarget, operation: WriteOperation, leverage: int) -> bool:
        """One audited settings write; True when the venue accepted it (or said no change)."""
        margin = operation is WriteOperation.MARGIN_TYPE
        purpose = DispatchPurpose.SETTING_MARGIN if margin else DispatchPurpose.SETTING_LEVERAGE
        request = SettingRequest(
            scope=target.scope,
            key=target.key,
            dispatch_key=DispatchKey(target.intent_id, purpose, 0, 0),
            leverage=None if margin else leverage,
            margin_type=MarginType.ISOLATED if margin else None,
        )
        envelope = replace(
            target.envelope,
            effect=GateEffect.SETTING,
            target_leverage=None if margin else leverage,
            margin_type=MarginMode.ISOLATED if margin else None,
            declared_stop=None,
            worst_entry_price=None,
        )
        report = await self._writer.submit_system(
            request,
            family=target.family,
            envelope=envelope,
            origin=envelope.origin,
            trade_id=None,
            safety_exit=False,
            deadline_ns=self._deadline(),
        )
        code = _exchange_code(report)
        print("DIAG_SETTING_SYSTEM_REPORT", {
            "operation": operation.value, "system_status": report.status.value,
            "risk_code": None if report.code is None else report.code.value,
            "native_code": code,
            "outcome": None if report.result is None else report.result.outcome.outcome_class.value,
        }, flush=True)
        self._audit.record(
            SettingAuditEntry(
                target.key,
                operation,
                None if margin else leverage,
                MarginType.ISOLATED if margin else None,
                report.status,
                code,
            )
        )
        if report.status is not SystemStatus.RECORDED or report.result is None:
            return report.status is SystemStatus.DUPLICATE
        outcome = report.result.outcome
        return outcome.outcome_class is OutcomeClass.ACCEPTED or code in NO_CHANGE_CODES

    async def _read_back(
        self, target: SettingTarget, leverage: int, writes: tuple[WriteOperation, ...]
    ) -> SettingsOutcome:
        _members = _require_native_paper_settings_writer(
            _NATIVE_PAPER_SETTINGS_WRITER_COMPLETION, verdict=True
        )
        if type(_members) is not tuple or len(_members) != len(("READY", "NOT_SENT")):
            raise SettingsError("PAPER_SETTINGS_ORIGINAL_VERDICT_REQUIRED")
        _ready, _not_sent = _members
        config = await self._config(target.key)
        if config is None:
            return SettingsOutcome(_not_sent, RiskCode.STATE_NOT_RESTORED, None, writes)
        if config.margin_type is not MarginType.ISOLATED:
            return SettingsOutcome(
                _not_sent,
                RiskCode.ACCOUNT_MODE_UNSUPPORTED,
                config.leverage,
                writes,
            )
        if config.leverage != leverage:
            return SettingsOutcome(_not_sent, RiskCode.LIMIT_LEVERAGE, config.leverage, writes)
        return SettingsOutcome(_ready, None, leverage, writes)


def _exchange_code(report: SystemReport) -> int | None:
    result = report.result
    if result is None:
        return None
    code = result.outcome.exchange_code
    return code if type(code) is int else None


__all__ = (
    "NO_CHANGE_CODES",
    "SettingAudit",
    "SettingAuditEntry",
    "SettingCheck",
    "SettingTarget",
    "SettingsError",
    "SettingsOutcome",
    "SettingsVerdict",
    "SettingsWriter",
)


import copyreg as _setting_copyreg  # noqa: E402 - stdlib cache before census
from collections.abc import Callable as _SettingCallable  # noqa: E402 - defining EOF only
from types import FunctionType as _SettingFunctionType  # noqa: E402 - defining EOF only


# No settings algorithm changes: consumers obtain the originals from this completion.
def _complete_native_paper_settings_writer() -> _SettingCallable[..., object]:
    namespace = globals()
    kinds = (SettingsWriter, SettingTarget, SettingsOutcome, SettingAuditEntry)
    verdict_kind = SettingsVerdict
    verdict_meta = type(verdict_kind)
    verdict_meta_mro: tuple[type[object], ...] = type.__getattribute__(verdict_meta, "__mro__")
    verdict_meta_lookups = tuple(
        (base, name, vars(base).get(name))
        for base in verdict_meta_mro
        for name in ("__getattribute__", "__getattr__", "__eq__", "__hash__")
    )
    verdict_mro = verdict_kind.__mro__
    verdict_layout = tuple(vars(verdict_kind).items())
    verdict_lookups = tuple(
        (base, name, vars(base).get(name))
        for base in verdict_mro
        for name in ("__getattribute__", "__getattr__", "__dict__", "__eq__", "__hash__")
    )
    verdict_operations = tuple(
        (value, value.__code__, value.__globals__)
        for _base, _name, value in (*verdict_meta_lookups, *verdict_lookups)
        if type(value) is _SettingFunctionType
    )
    verdict_members = tuple(
        (name, member, tuple(object.__getattribute__(member, "__dict__").items()))
        for name, member in verdict_kind.__members__.items()
    )
    for kind in kinds:
        vars(_setting_copyreg)["_slotnames"](kind)
    classes = tuple(
        (kind.__name__, kind, kind.__mro__, tuple(vars(kind).items())) for kind in kinds
    )
    functions = tuple(
        (kind, name, value, operation, operation.__code__, operation.__globals__)
        for kind in kinds
        for name, value in vars(kind).items()
        if isinstance(value, (_SettingFunctionType, property, classmethod, staticmethod))
        for operation in (
            value.fget
            if isinstance(value, property)
            else value.__func__
            if isinstance(value, (classmethod, staticmethod))
            else value,
        )
        if isinstance(operation, _SettingFunctionType)
    )
    exchange_code = _exchange_code
    exchange_role = (exchange_code.__code__, exchange_code.__globals__)

    def definition(*, verdict: object = False) -> object:
        keywords = definition.__kwdefaults__
        if (
            type(verdict) is not bool
            or definition.__defaults__ is not definition_defaults
            or keywords is not definition_keywords
            or type(keywords) is not dict
            or len(keywords) != 1
            or any(type(key) is not str or key != "verdict" for key in keywords)
            or keywords.get("verdict") is not False
        ):
            raise SettingsError("PAPER_SETTINGS_ORIGINAL_VERDICT_REQUIRED")
        if (
            namespace.get("SettingsVerdict") is not verdict_kind
            or type(verdict_kind) is not verdict_meta
            or type.__getattribute__(verdict_meta, "__mro__") != verdict_meta_mro
            or any(vars(base).get(name) is not value for base, name, value in verdict_meta_lookups)
            or any(
                operation.__code__ is not code or operation.__globals__ is not original_globals
                for operation, code, original_globals in verdict_operations
            )
            or verdict_kind.__mro__ != verdict_mro
            or any(vars(verdict_kind).get(name) is not value for name, value in verdict_layout)
            or any(vars(base).get(name) is not value for base, name, value in verdict_lookups)
        ):
            raise SettingsError("PAPER_SETTINGS_ORIGINAL_VERDICT_REQUIRED")
        for name, member, fields in verdict_members:
            actual = object.__getattribute__(member, "__dict__")
            if vars(verdict_kind).get(name) is not member or any(
                actual.get(key) is not value for key, value in fields
            ):
                raise SettingsError("PAPER_SETTINGS_ORIGINAL_VERDICT_REQUIRED")
        if verdict:
            members = {name: member for name, member, _fields in verdict_members}
            return members["READY"], members["NOT_SENT"]
        if (
            any(
                namespace.get(name) is not kind
                or kind.__mro__ != mro
                or tuple(vars(kind)) != tuple(name for name, _value in layout)
                or any(vars(kind).get(name) is not value for name, value in layout)
                for name, kind, mro, layout in classes
            )
            or any(
                vars(kind).get(name) is not value
                or operation.__code__ is not code
                or operation.__globals__ is not original_globals
                for kind, name, value, operation, code, original_globals in functions
            )
            or namespace.get("_exchange_code") is not exchange_code
            or exchange_code.__code__ is not exchange_role[0]
            or exchange_code.__globals__ is not exchange_role[1]
        ):
            raise SettingsError("PAPER_SETTINGS_ORIGINAL_WRITER_REQUIRED")
        return kinds

    definition_defaults = definition.__defaults__
    definition_keywords = definition.__kwdefaults__
    return definition


_native_paper_settings_writer = _complete_native_paper_settings_writer()
_NATIVE_PAPER_SETTINGS_WRITER_ROLE = (
    _native_paper_settings_writer,
    _native_paper_settings_writer.__code__,
    _native_paper_settings_writer.__globals__,
    _native_paper_settings_writer.__closure__,
    tuple(cell.cell_contents for cell in _native_paper_settings_writer.__closure__ or ()),
)
del _complete_native_paper_settings_writer


from typing import cast as _setting_cast  # noqa: E402 - defining completion only


# One defining issuance. No supplied getter, tuple, type or callback creates it.
def _issue_native_paper_setting_writer_completion() -> tuple[object, _SettingCallable[..., object]]:
    namespace = globals()
    original = _setting_cast("_SettingFunctionType", _native_paper_settings_writer)
    declaration = _NATIVE_PAPER_SETTINGS_WRITER_ROLE
    code, original_globals = original.__code__, original.__globals__
    closure = original.__closure__
    contents = tuple(cell.cell_contents for cell in closure or ())
    issued = object()

    def require(candidate: object, *, verdict: object = False) -> object:
        keywords = require.__kwdefaults__
        if (
            type(verdict) is not bool
            or require.__defaults__ is not require_defaults
            or keywords is not require_keywords
            or type(keywords) is not dict
            or len(keywords) != 1
            or any(type(key) is not str or key != "verdict" for key in keywords)
            or keywords.get("verdict") is not False
        ):
            raise ValueError("PAPER_SETTINGS_DEFINING_COMPLETION_CHANGED")
        # Identity is checked BEFORE even a getter or a declaration field is read.
        if candidate is not issued:
            raise ValueError("PAPER_SETTINGS_UNISSUED_DEFINING_COMPLETION")
        if (
            namespace.get("_NATIVE_PAPER_SETTINGS_WRITER_COMPLETION") is not issued
            or namespace.get("_native_paper_settings_writer") is not original
            or namespace.get("_NATIVE_PAPER_SETTINGS_WRITER_ROLE") is not declaration
            or original.__code__ is not code
            or original.__globals__ is not original_globals
            or original.__closure__ is not closure
            or any(
                cell.cell_contents is not value
                for cell, value in zip(closure or (), contents, strict=True)
            )
        ):
            raise ValueError("PAPER_SETTINGS_DEFINING_COMPLETION_CHANGED")
        return original(verdict=verdict)

    require_defaults = require.__defaults__
    require_keywords = require.__kwdefaults__
    return issued, require


_NATIVE_PAPER_SETTINGS_WRITER_COMPLETION, _require_native_paper_settings_writer = (
    _issue_native_paper_setting_writer_completion()
)
del _issue_native_paper_setting_writer_completion
