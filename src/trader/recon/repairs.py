"""P5 E13 repairs: reconciliation's proposals turned into system writes, protection first.

Owner documents: .cache/p5-design/PLAN.md 7 (title: "Recon judges and never submits; repairs
are system intents dispatched by ExecEngine"), 7.5 (D2, D3, D9, D14, N12), 7.6 S7/S8, section 6
(N11, N12, N13) and E13 ("Must not: submit anything (repairs go through ExecEngine)").

``recon_model`` proposes ``RepairAction`` rows; this executor is the one place that acts on them,
and only through the two existing doors: the E12 ``ProtectionDesk`` (place, verify or close a
trade's protection, every write of it the ExecEngine's ``submit_system``) and the ExecEngine's
``submit_system`` itself (a cancel by our own client id, an excess close with role xsc). It
never holds a venue write port, never evaluates risk and never touches a foreign order or
position (N11): a target whose client id is not ours, or a position without our trade, is
refused and reported, and the symbol stays frozen by the verdict that proposed it.

Order (S7 "PROTECT FIRST", checked on the request log): every PROTECT and EMERGENCY_CLOSE runs
before any other write; a cancel marked ``after_protection_verified`` (a duplicate stop) waits
until that instrument's protection is verified or the position is flat; entry cancels come last.
Every write has a deterministic dispatch key (EX-14), so a restart re-derives the same key and
the engine answers DUPLICATE instead of sending a second write.
"""

# ruff: noqa: SLF001 -- Capture fixed native Engine/desk identities, never caller authority.

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Final, Protocol

from trader.execution.engine import ExecEngine
from trader.execution.guard import EntryTarget, Guard, GuardJob, GuardJobKind
from trader.execution.protection import (
    CloseRole,
    ProtectionDesk,
    ProtectionError,
    ProtectionStatus,
    TradeBinding,
    book_letter,
    cancel_settled,
    system_envelope,
)
from trader.execution.system import SendClass, SystemReport, SystemWriter, send_class
from trader.recon.recon import ReconError, repair_intent_id
from trader_domain.clock import NS_PER_MS, Clock
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import OrderStatus, Side
from trader_domain.exec_ids import (
    ClientIdRole,
    DispatchKey,
    DispatchPurpose,
    Ownership,
    classify_client_id,
    client_id,
)
from trader_domain.guard_wire import GateOrigin
from trader_domain.recon_model import ReadSet, ReconVerdicts, RepairAction, RepairKind
from trader_domain.venue_models import (
    CancelRequest,
    OrderRequest,
    OrderStore,
    OrderType,
    RespType,
    StpMode,
    VenueAlgo,
    VenueFill,
    VenueOrder,
    VenuePosition,
    VenueScope,
)
from trader_domain.venues import InstrumentKey

_ENTRY_ROLES: Final = frozenset(
    {ClientIdRole.ENT, ClientIdRole.ADD, ClientIdRole.RPL, ClientIdRole.MAN}
)
_GUARD_ROLES: Final = frozenset({ClientIdRole.GPS, ClientIdRole.GFL, ClientIdRole.GFD})
_PROTECTIVE_FIRST: Final = frozenset({RepairKind.PROTECT, RepairKind.EMERGENCY_CLOSE})
_NOTES: Final = frozenset(
    {
        RepairKind.ADOPT_ORDER,
        RepairKind.ADOPT_TRADE,
        RepairKind.ADOPT_BALANCE,
        RepairKind.ADOPT_CONFIG,
        RepairKind.SETTING_CHECK,
        RepairKind.REVIEW,
        RepairKind.NOTIFY_AI,
    }
)
"""Adoption is the OMS's (``LocalStateSource.adopt``); a setting is re-set before the next entry
by the settings writer; a review or AI notice goes to the outbox. None of them writes here."""
MAX_ATTEMPT: Final = 99
_WORKING: Final = frozenset({OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED})


class RepairResult(StrEnum):
    DONE = "DONE"
    IN_FLIGHT = "IN_FLIGHT"
    HELD = "HELD"
    REFUSED = "REFUSED"
    NOTED = "NOTED"


@dataclass(frozen=True, slots=True)
class RepairOutcome:
    """What the executor did with one proposal (the recon report's instruction outcome)."""

    kind: RepairKind
    key: InstrumentKey | None
    target: str | None
    result: RepairResult
    detail: str


class TradeBindings(Protocol):
    """The journal's own trades: the desk's binding of the trade on an instrument (None for a
    position that is not ours), its fills, and the ti_ id of one own entry client id."""

    def binding(self, scope: VenueScope, key: InstrumentKey) -> TradeBinding | None: ...

    def fills(self, trade_id: str) -> tuple[VenueFill, ...]: ...

    def entry_intent(self, scope: VenueScope, key: InstrumentKey, client_id: str) -> str | None: ...


@dataclass(frozen=True, slots=True)
class WorkingEntry:
    """One own resting entry found on the exchange (S8 ENTRY_GATE_CANCEL)."""

    scope: VenueScope
    key: InstrumentKey
    family: ContractFamily
    client_id: str


def excess_request(
    binding: TradeBinding, quantity: Decimal, *, long: bool, attempt: int
) -> OrderRequest:
    """N12: a reduce-only MARKET close of exactly the excess, role xsc (RC-O11)."""
    trade = binding.trade
    key = DispatchKey(binding.intent_id, DispatchPurpose.EXCESS_CLOSE, attempt, 0)
    return OrderRequest(
        scope=trade.scope,
        key=trade.key,
        dispatch_key=key,
        envelope=system_envelope(binding.envelope),
        client_id=client_id(
            key, ClientIdRole.XSC, book_letter(trade.scope.book), trade.scope.segment, attempt
        ),
        side=Side.SELL if long else Side.BUY,
        stp=StpMode.EXPIRE_MAKER,
        resp_type=RespType.RESULT,
        order_type=OrderType.MARKET,
        quantity=quantity,
        price=None,
        tif=None,
        good_till_date_ms=None,
        reduce_only=True,
    )


def working_entries(read: ReadSet) -> tuple[WorkingEntry, ...]:
    """Our resting entry orders in a read (entry roles only; never a foreign or guard order)."""
    found: list[WorkingEntry] = []
    for packet in read.segments:
        orders = packet.orders
        if orders is None or not orders.complete or orders.result.snapshot is None:
            continue
        for row in orders.result.snapshot:
            cid = row.client_id
            if row.status not in _WORKING or cid is None:
                continue
            if classify_client_id(cid) is not Ownership.OWN:
                continue
            if ClientIdRole(cid[:3]) not in _ENTRY_ROLES or row.reduce_only:
                continue
            found.append(WorkingEntry(packet.scope, row.key, row.family, cid))
    return tuple(sorted(found, key=lambda e: (e.key.segment.value, e.key.symbol, e.client_id)))


class RepairExecutor:
    """Acts on one pass's proposals through the protection desk and the engine's write door."""

    def __init__(
        self,
        *,
        clock: Clock,
        writer: SystemWriter,
        desk: ProtectionDesk,
        bindings: TradeBindings,
        handoff_ms: int,
        guard: Guard | None = None,
        liq_reduce_fraction: Decimal = Decimal("0.5"),
    ) -> None:
        if type(desk) is not ProtectionDesk or type(handoff_ms) is not int or handoff_ms <= 0:
            raise ReconError("RECON_REPAIR_COMPOSITION_REFUSED")
        if guard is not None and type(guard) is not Guard:
            raise ReconError("RECON_REPAIR_COMPOSITION_REFUSED")
        self._clock = clock
        self._writer = writer
        self._desk = desk
        self._bindings = bindings
        self._handoff_ms = handoff_ms
        self._guard = guard
        self._fraction = liq_reduce_fraction
        self._attempts: dict[str, int] = {}
        self.log: list[str] = []
        """Every write decision in the order it was made: "PROTECT:<symbol>", "CLOSE:<symbol>",
        "LIQ_REDUCE:<symbol>", "EXCESS:<symbol>", "CANCEL:<client id>"."""
        self.incidents: list[str] = []
        self._scoped: (
            tuple[tuple[VenueScope, RepairExecutor, ExecEngine, ProtectionDesk], ...] | None
        ) = None
        self._scope_parent: RepairExecutor | None = None
        self._scope_runtime: object | None = None
        self._scope_orders: object | None = None
        self._scope_journal: object | None = None

    def bind_scopes(self, children: tuple["RepairExecutor", ...]) -> None:
        """Capture the real finite native scope owners once, before source start."""
        if (
            self._scoped is not None
            or self._scope_parent is not None
            or type(children) is not tuple
            or not children
            or not any(child is self for child in children)
        ):
            raise ReconError("RECON_REPAIR_SCOPE_BINDING_REFUSED")
        routes: list[tuple[VenueScope, RepairExecutor, ExecEngine, ProtectionDesk]] = []
        root: ExecEngine | None = None
        for child in children:
            if (
                type(child) is not RepairExecutor
                or child._scoped is not None
                or child._scope_parent is not None
            ):
                raise ReconError("RECON_REPAIR_ACTUAL_CHILD_REQUIRED")
            engine, desk = child._writer, child._desk
            if (
                type(engine) is not ExecEngine
                or type(desk) is not ProtectionDesk
                or desk._writer is not engine
                or engine._clock is not self._clock
                or child._clock is not self._clock
                or desk._clock is not self._clock
                or engine._machine_port is None
                or engine._machine_port is not engine._orders
                or engine._settlement is None
            ):
                raise ReconError("RECON_REPAIR_NATIVE_CHILD_BINDING_REFUSED")
            if root is None:
                root = engine
            if (
                engine._journal is not root._journal
                or engine._orders is not root._orders
                or engine._settlement is not root._settlement
            ):
                raise ReconError("RECON_REPAIR_SHARED_NATIVE_ROOT_REQUIRED")
            scope, root_scope = engine._writes.scope, root._writes.scope
            if (
                type(scope) is not VenueScope
                or (scope.book, scope.venue_id) != (root_scope.book, root_scope.venue_id)
                or any(scope == row[0] for row in routes)
            ):
                raise ReconError("RECON_REPAIR_UNIQUE_VENUE_SCOPE_REQUIRED")
            routes.append((scope, child, engine, desk))
        if root is None:
            raise ReconError("RECON_REPAIR_NATIVE_ROOT_REQUIRED")
        self._scope_runtime, self._scope_orders, self._scope_journal = (
            root._settlement,
            root._orders,
            root._journal,
        )
        self._scoped = tuple(routes)
        for _scope, child, _engine, _desk in routes:
            child._scope_parent = self

    @property
    def desks(self) -> tuple[ProtectionDesk, ...]:
        return (self._desk,) if self._scoped is None else tuple(row[3] for row in self._scoped)

    def _scoped_child(self, scope: VenueScope) -> "RepairExecutor | None":
        if self._scoped is None:
            parent = self._scope_parent
            if parent is None:
                return self  # Original singleton/memory behavior.
            return self if parent._scoped_child(scope) is self else None
        found = None
        for captured_scope, child, engine, desk in self._scoped:
            if (
                child._scope_parent is not self
                or child._writer is not engine
                or child._desk is not desk
                or child._clock is not self._clock
                or engine._clock is not self._clock
                or desk._writer is not engine
                or desk._clock is not self._clock
                or engine._writes.scope != captured_scope
                or engine._settlement is not self._scope_runtime
                or engine._orders is not self._scope_orders
                or engine._journal is not self._scope_journal
                or engine._machine_port is not engine._orders
            ):
                raise ReconError("RECON_REPAIR_SCOPED_CHILD_CHANGED")
            if captured_scope == scope:
                found = child
        return found

    @property
    def desk(self) -> ProtectionDesk:
        if self._scoped is not None and len(self._scoped) != 1:
            raise ReconError("RECON_REPAIR_EXPLICIT_SCOPED_DESK_REQUIRED")
        return self._desk

    def _deadline(self) -> int:
        return self._clock.monotonic_ns() + self._handoff_ms * NS_PER_MS

    # --- the whole pass ---------------------------------------------------------------------

    async def execute(
        self, verdicts: ReconVerdicts, read: ReadSet, *, trigger: str
    ) -> tuple[RepairOutcome, ...]:
        """Protection first, then reductions, then cancels by our own id, then notes."""
        first = await self.protect_first(verdicts, read)
        rest = await self.others(verdicts, read, trigger=trigger)
        return (*first, *rest)

    async def protect_first(
        self, verdicts: ReconVerdicts, read: ReadSet
    ) -> tuple[RepairOutcome, ...]:
        """S7: place, verify or emergency-close before any other dispatch (the read is the
        packet the verdicts came from; protection reads its own join through the desk)."""
        del read
        return tuple(
            [
                (
                    await child._protective(action)
                    if (child := self._scoped_child(action.scope)) is not None
                    else RepairOutcome(
                        action.kind,
                        action.key,
                        action.target_id,
                        RepairResult.HELD,
                        "UNREGISTERED_SCOPE",
                    )
                )
                for action in verdicts.actions
                if action.kind in _PROTECTIVE_FIRST
            ]
        )

    async def others(
        self, verdicts: ReconVerdicts, read: ReadSet, *, trigger: str
    ) -> tuple[RepairOutcome, ...]:
        outcomes: list[RepairOutcome] = []
        ordered = sorted(
            (a for a in verdicts.actions if a.kind not in _PROTECTIVE_FIRST),
            key=lambda a: (
                {RepairKind.LIQ_REDUCE: 0, RepairKind.REDUCE_EXCESS: 1}.get(a.kind, 2),
                a.kind is RepairKind.CANCEL_BY_ID and a.after_protection_verified,
            ),
        )
        for action in ordered:
            child = self._scoped_child(action.scope)
            if child is None:
                outcomes.append(
                    RepairOutcome(
                        action.kind,
                        action.key,
                        action.target_id,
                        RepairResult.HELD,
                        "UNREGISTERED_SCOPE",
                    )
                )
                continue
            if action.kind in _NOTES:
                outcomes.append(
                    RepairOutcome(
                        action.kind, action.key, action.target_id, RepairResult.NOTED, trigger
                    )
                )
            elif action.kind is RepairKind.LIQ_REDUCE:
                outcomes.append(await child._liq_reduce(action))
            elif action.kind is RepairKind.REDUCE_EXCESS:
                outcomes.append(await child._excess(action, read))
            elif action.kind is RepairKind.CANCEL_BY_ID:
                outcomes.append(await child._cancel(action, read))
        return tuple(outcomes)

    # --- protection ---------------------------------------------------------------------------

    def _binding(self, action: RepairAction) -> TradeBinding | None:
        if action.key is None:
            return None
        binding = self._bindings.binding(action.scope, action.key)
        if binding is None:
            # N11: a position that is not ours is never protected, closed or reduced.
            self.incidents.append(f"RECON_REPAIR_NOT_OURS:{action.kind.value}:{action.key.symbol}")
        return binding

    async def _cover(self, binding: TradeBinding) -> ProtectionStatus:
        trade_id = binding.trade.trade_id
        try:
            self._desk.cover(trade_id)
        except ProtectionError:
            return await self._desk.protect(binding, self._bindings.fills(trade_id))
        return await self._desk.verify(trade_id)

    async def _protective(self, action: RepairAction) -> RepairOutcome:
        binding = self._binding(action)
        key = action.key
        if binding is None or key is None:
            return RepairOutcome(action.kind, key, None, RepairResult.REFUSED, "NOT_OURS")
        if action.kind is RepairKind.PROTECT:
            self.log.append(f"PROTECT:{key.symbol}")
            status = await self._cover(binding)
            result = (
                RepairResult.DONE
                if status in {ProtectionStatus.VERIFIED, ProtectionStatus.FLAT}
                else RepairResult.IN_FLIGHT
            )
            return RepairOutcome(action.kind, key, binding.trade.trade_id, result, status.value)
        self.log.append(f"CLOSE:{key.symbol}")
        await self._cover(binding)
        status = await self._desk.emergency(binding.trade.trade_id, CloseRole.EMERGENCY)
        result = RepairResult.DONE if status is ProtectionStatus.FLAT else RepairResult.IN_FLIGHT
        return RepairOutcome(action.kind, key, binding.trade.trade_id, result, status.value)

    async def _liq_reduce(self, action: RepairAction) -> RepairOutcome:
        binding = self._binding(action)
        key = action.key
        if binding is None or key is None:
            return RepairOutcome(action.kind, key, None, RepairResult.REFUSED, "NOT_OURS")
        self.log.append(f"LIQ_REDUCE:{key.symbol}")
        await self._cover(binding)
        trade_id = binding.trade.trade_id
        if self._guard is not None:
            self._guard.enqueue(
                GuardJob(
                    kind=GuardJobKind.LIQ_REDUCE,
                    due_mono_ns=self._clock.monotonic_ns(),
                    trade_id=trade_id,
                )
            )
            results = await self._guard.run_due()
            status = next(
                (r.status for r in results if r.job.trade_id == trade_id and r.status), None
            )
        else:
            status = await self._desk.emergency(
                trade_id, CloseRole.LIQ_REDUCE, fraction=self._fraction
            )
        detail = "NONE" if status is None else status.value
        return RepairOutcome(action.kind, key, trade_id, RepairResult.IN_FLIGHT, detail)

    async def _excess(self, action: RepairAction, read: ReadSet) -> RepairOutcome:
        binding = self._binding(action)
        key = action.key
        quantity = action.quantity
        if binding is None or key is None or quantity is None:
            return RepairOutcome(action.kind, key, None, RepairResult.REFUSED, "NOT_OURS")
        position = _position(read, action.scope, key)
        if position is None or position.signed_quantity == 0:
            return RepairOutcome(action.kind, key, None, RepairResult.HELD, "POSITION_UNKNOWN")
        long = position.signed_quantity > 0
        slot = f"xsc:{binding.intent_id}"
        report: SystemReport | None = None
        for _ in range(2):
            attempt = self._attempts.get(slot, 0)
            if attempt > MAX_ATTEMPT:
                break
            request = excess_request(binding, quantity, long=long, attempt=attempt)
            self.log.append(f"EXCESS:{key.symbol}")
            report = await self._writer.submit_system(
                request,
                family=binding.trade.family,
                envelope=request.envelope,
                origin=GateOrigin.SYSTEM,
                trade_id=binding.trade.trade_id,
                safety_exit=True,
                deadline_ns=self._deadline(),
            )
            kind = send_class(report)
            if kind in {SendClass.ACCEPTED, SendClass.IN_FLIGHT}:
                return RepairOutcome(
                    action.kind, key, request.client_id, RepairResult.IN_FLIGHT, kind.value
                )
            if kind is SendClass.REFUSED:
                self.incidents.append("RECON_EXCESS_REFUSED")
                return RepairOutcome(
                    action.kind, key, request.client_id, RepairResult.REFUSED, kind.value
                )
            self._attempts[slot] = attempt + 1
        detail = "NONE" if report is None else send_class(report).value
        return RepairOutcome(action.kind, key, None, RepairResult.HELD, detail)

    # --- cancels by our own id -----------------------------------------------------------------

    def _protection_verified(self, read: ReadSet, scope: VenueScope, key: InstrumentKey) -> bool:
        position = _position(read, scope, key)
        if position is not None and position.signed_quantity == 0:
            return True
        return any(
            cover.trade.key == key
            and cover.trade.scope == scope
            and cover.status is ProtectionStatus.VERIFIED
            for cover in self._desk.covers()
        )

    async def _cancel(self, action: RepairAction, read: ReadSet) -> RepairOutcome:
        key = action.key
        target = action.target_id
        if key is None or target is None:
            return RepairOutcome(action.kind, key, target, RepairResult.REFUSED, "NO_TARGET")
        row = _row(read, action.scope, key, target)
        if row is None:
            self.incidents.append(f"RECON_CANCEL_TARGET_UNREAD:{target}")
            return RepairOutcome(action.kind, key, target, RepairResult.HELD, "TARGET_NOT_IN_READ")
        cid = row.client_id
        if cid is None or classify_client_id(cid) is not Ownership.OWN:
            # N11: zero requests carry a foreign id.
            self.incidents.append(f"RECON_CANCEL_FOREIGN_REFUSED:{key.symbol}")
            return RepairOutcome(action.kind, key, target, RepairResult.REFUSED, "FOREIGN")
        role = ClientIdRole(cid[:3])
        if role in _GUARD_ROLES:
            self.incidents.append(f"RECON_CANCEL_GUARD_ORDER_REFUSED:{cid}")
            return RepairOutcome(action.kind, key, cid, RepairResult.REFUSED, "GUARD_ORDER")
        if action.after_protection_verified and not self._protection_verified(
            read, action.scope, key
        ):
            return RepairOutcome(action.kind, key, cid, RepairResult.HELD, "PROTECTION_UNVERIFIED")
        store = OrderStore.ALGO if isinstance(row, VenueAlgo) else OrderStore.ORDER
        return await self.cancel_by_client_id(
            action.scope, key, row.family, cid, store, entry=role in _ENTRY_ROLES
        )

    async def cancel_by_client_id(  # noqa: PLR0911 -- Preserve original cancel algorithm and explicit scoped refusals.
        self,
        scope: VenueScope,
        key: InstrumentKey,
        family: ContractFamily,
        cid: str,
        store: OrderStore,
        *,
        entry: bool,
    ) -> RepairOutcome:
        """One cancel by our own client id, never in bulk; a cancel that never left goes again
        under its NEXT attempt (once now), one that may be in flight is never sent again."""
        child = self._scoped_child(scope)
        if child is None:
            return RepairOutcome(
                RepairKind.CANCEL_BY_ID, key, cid, RepairResult.HELD, "UNREGISTERED_SCOPE"
            )
        if child is not self:
            return await child.cancel_by_client_id(scope, key, family, cid, store, entry=entry)
        if classify_client_id(cid) is not Ownership.OWN:
            self.incidents.append(f"RECON_CANCEL_FOREIGN_REFUSED:{key.symbol}")
            return RepairOutcome(
                RepairKind.CANCEL_BY_ID, key, None, RepairResult.REFUSED, "FOREIGN"
            )
        if entry and self._guard is not None:
            return await self._guard_cancel(scope, key, family, cid)
        binding = self._bindings.binding(scope, key)
        intent = (
            self._bindings.entry_intent(scope, key, cid)
            if entry
            else None
            if binding is None
            else binding.intent_id
        )
        if intent is None:
            intent = repair_intent_id(
                f"recon-cancel:{scope.book.value}:{scope.segment.value}:{cid}"
            )
        purpose = DispatchPurpose.CANCEL_ENTRY if entry else DispatchPurpose.CLEANUP
        slot = f"cancel:{cid}"
        report: SystemReport | None = None
        for _ in range(2):
            attempt = self._attempts.get(slot, 0)
            if attempt > MAX_ATTEMPT:
                break
            request = CancelRequest(
                scope=scope,
                key=key,
                dispatch_key=DispatchKey(intent, purpose, attempt, _slice(cid)),
                client_id=cid,
                venue_order_id=None,
                store=store,
            )
            self.log.append(f"CANCEL:{cid}")
            report = await self._writer.submit_system(
                request,
                family=family,
                envelope=None,
                origin=GateOrigin.SYSTEM,
                trade_id=None if binding is None else binding.trade.trade_id,
                safety_exit=False,
                deadline_ns=self._deadline(),
            )
            settled = cancel_settled(report)
            if settled is True:
                return RepairOutcome(RepairKind.CANCEL_BY_ID, key, cid, RepairResult.DONE, "SENT")
            if settled is None:
                return RepairOutcome(
                    RepairKind.CANCEL_BY_ID, key, cid, RepairResult.REFUSED, "CATEGORICAL"
                )
            self._attempts[slot] = attempt + 1
        detail = "NONE" if report is None else send_class(report).value
        return RepairOutcome(RepairKind.CANCEL_BY_ID, key, cid, RepairResult.HELD, detail)

    async def _guard_cancel(
        self, scope: VenueScope, key: InstrumentKey, family: ContractFamily, cid: str
    ) -> RepairOutcome:
        guard = self._guard
        if guard is None:
            raise ReconError("RECON_REPAIR_GUARD_MISSING")
        intent = self._bindings.entry_intent(scope, key, cid) or repair_intent_id(
            f"recon-cancel:{scope.book.value}:{scope.segment.value}:{cid}"
        )
        target = EntryTarget(intent_id=intent, scope=scope, key=key, family=family, client_id=cid)
        guard.enqueue(
            GuardJob(
                kind=GuardJobKind.ENTRY_GATE_CANCEL,
                due_mono_ns=self._clock.monotonic_ns(),
                entry=target,
            )
        )
        self.log.append(f"CANCEL:{cid}")
        results = await guard.run_due()
        report = next(
            (r.report for r in results if r.job.entry == target and r.report is not None), None
        )
        if report is None:
            return RepairOutcome(RepairKind.CANCEL_BY_ID, key, cid, RepairResult.HELD, "NONE")
        settled = cancel_settled(report)
        result = (
            RepairResult.DONE
            if settled is True
            else RepairResult.REFUSED
            if settled is None
            else RepairResult.HELD
        )
        return RepairOutcome(RepairKind.CANCEL_BY_ID, key, cid, result, send_class(report).value)

    async def adopt_and_verify(self, scope: VenueScope, key: InstrumentKey) -> RepairOutcome:
        """Q04 (RC-FT30): a late order of a quarantined entry is adopted by its client id and
        its trade's protection is placed or verified at once (never a second entry)."""
        child = self._scoped_child(scope)
        if child is None:
            return RepairOutcome(
                RepairKind.PROTECT, key, None, RepairResult.HELD, "UNREGISTERED_SCOPE"
            )
        if child is not self:
            return await child.adopt_and_verify(scope, key)
        binding = self._bindings.binding(scope, key)
        if binding is None:
            self.incidents.append(f"RECON_LATE_ORDER_WITHOUT_TRADE:{key.symbol}")
            return RepairOutcome(RepairKind.PROTECT, key, None, RepairResult.HELD, "NO_TRADE")
        self.log.append(f"PROTECT:{key.symbol}")
        status = await self._cover(binding)
        result = (
            RepairResult.DONE
            if status in {ProtectionStatus.VERIFIED, ProtectionStatus.FLAT}
            else RepairResult.IN_FLIGHT
        )
        return RepairOutcome(RepairKind.PROTECT, key, binding.trade.trade_id, result, status.value)

    async def cancel_entries(self, entries: tuple[WorkingEntry, ...]) -> tuple[RepairOutcome, ...]:
        """S8 ENTRY_GATE_CANCEL: each own resting entry, by its own client id, after protection."""
        return tuple(
            [
                await self.cancel_by_client_id(
                    entry.scope,
                    entry.key,
                    entry.family,
                    entry.client_id,
                    OrderStore.ORDER,
                    entry=True,
                )
                for entry in entries
            ]
        )


def _slice(cid: str) -> int:
    """A distinct key slice per target client id under one intent (two leftovers of one trade
    are two cancels, never one key)."""
    return int(cid[-6:].encode("ascii").hex(), 16) % 1_000_000


def _position(read: ReadSet, scope: VenueScope, key: InstrumentKey) -> VenuePosition | None:
    packet = read.segment(scope)
    if packet is None or packet.positions is None or not packet.positions.complete:
        return None
    rows = packet.positions.result.snapshot
    if rows is None:
        return None
    return next((row for row in rows if row.key == key), None)


def _row(
    read: ReadSet, scope: VenueScope, key: InstrumentKey, target: str
) -> VenueOrder | VenueAlgo | None:
    """The read row a proposal names, by native id or by client id."""
    packet = read.segment(scope)
    if packet is None:
        return None
    candidates: list[VenueOrder | VenueAlgo] = []
    for captured in (packet.orders, packet.algos):
        if captured is None or captured.result.snapshot is None:
            continue
        candidates.extend(captured.result.snapshot)
    for row in candidates:
        native = row.order_id if isinstance(row, VenueOrder) else row.algo_id
        if row.key == key and target in {native, row.client_id}:
            return row
    return None


def entries_by_key(entries: tuple[WorkingEntry, ...]) -> Mapping[InstrumentKey, tuple[str, ...]]:
    grouped: dict[InstrumentKey, list[str]] = {}
    for entry in entries:
        grouped.setdefault(entry.key, []).append(entry.client_id)
    return {key: tuple(ids) for key, ids in grouped.items()}


__all__ = (
    "RepairExecutor",
    "RepairOutcome",
    "RepairResult",
    "TradeBindings",
    "WorkingEntry",
    "entries_by_key",
    "excess_request",
    "working_entries",
)
